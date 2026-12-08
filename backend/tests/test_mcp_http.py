import http.client
import json

import pytest

from app.utils.mcp_http import McpHttpServer


@pytest.fixture
def server():
    calls = []
    srv = McpHttpServer(
        "kira", "1.0",
        list_tools=lambda: [{"name": "eco", "description": "", "inputSchema": {"type": "object"}}],
        call_tool=lambda name, args: calls.append((name, args)) or {"content": [{"type": "text", "text": "ok"}], "isError": False},
    )
    srv.start()
    srv.calls = calls
    yield srv
    srv.stop()


def post(server, body, token=True, host=None, origin=None):
    port = int(server.url.rsplit(":", 1)[1].split("/")[0])
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {server.token}"
    if host:
        headers["Host"] = host
    if origin:
        headers["Origin"] = origin
    connection.request("POST", "/mcp", body=json.dumps(body), headers=headers)
    response = connection.getresponse()
    data = response.read()
    connection.close()
    return response.status, (json.loads(data) if data else None)


def test_initialize_list_and_call(server):
    status, body = post(server, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    assert status == 200 and body["result"]["protocolVersion"] == "2025-06-18"
    assert body["result"]["capabilities"] == {"tools": {"listChanged": False}}

    status, body = post(server, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert body["result"]["tools"][0]["name"] == "eco"

    status, body = post(server, {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "eco", "arguments": {"a": 1}}})
    assert body["result"]["content"][0]["text"] == "ok"
    assert server.calls == [("eco", {"a": 1})]


def test_notifications_get_202_and_unknown_methods_error(server):
    status, body = post(server, {"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert status == 202 and body is None
    status, body = post(server, {"jsonrpc": "2.0", "id": 9, "method": "server/discover"})
    assert body["error"]["code"] == -32601


def test_rejects_missing_token(server):
    status, _ = post(server, {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, token=False)
    assert status == 401


def test_rejects_foreign_host_and_origin(server):
    port = server.url.rsplit(":", 1)[1].split("/")[0]
    assert post(server, {"jsonrpc": "2.0", "id": 1, "method": "ping"}, host=f"evil.com:{port}")[0] == 403
    assert post(server, {"jsonrpc": "2.0", "id": 1, "method": "ping"}, origin="https://evil.com")[0] == 403
    assert post(server, {"jsonrpc": "2.0", "id": 1, "method": "ping"}, origin="http://localhost:5173")[0] == 200


def test_unknown_version_falls_back(server):
    _, body = post(server, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}})
    assert body["result"]["protocolVersion"] == "2025-06-18"
