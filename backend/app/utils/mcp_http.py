"""Servidor MCP mínimo (transporte HTTP "streamable", respostas JSON) para o Claude Code.

O Claude Code do usuário conecta aqui para usar as ferramentas da KIRA (controlar o PC,
navegador, lembretes...). Proteções:
- escuta só em 127.0.0.1, numa porta aleatória;
- exige um token secreto (gerado a cada abertura do app) no cabeçalho Authorization;
- recusa requisições com Host/Origin de fora (proteção contra DNS rebinding).

Implementa só o necessário do protocolo: initialize, ping, tools/list e tools/call.
"""

import hmac
import json
import logging
import secrets
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
MAX_BODY_BYTES = 2 * 1024 * 1024
LOCAL_HOSTS = ("127.0.0.1", "localhost")

ListTools = Callable[[], list[dict[str, Any]]]
CallTool = Callable[[str, dict[str, Any]], dict[str, Any]]


class McpHttpServer:
    def __init__(self, name: str, version: str, list_tools: ListTools, call_tool: CallTool, instructions: str = "") -> None:
        self._name = name
        self._version = version
        self._list_tools = list_tools
        self._call_tool = call_tool
        self._instructions = instructions
        self.token = secrets.token_urlsafe(32)
        self._server: ThreadingHTTPServer | None = None

    @property
    def url(self) -> str:
        if not self._server:
            raise RuntimeError("Servidor MCP não iniciado.")
        return f"http://127.0.0.1:{self._server.server_address[1]}/mcp"

    def start(self) -> None:
        self._server = _QuietServer(("127.0.0.1", 0), _build_handler(self))
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def is_authorized(self, header: str | None) -> bool:
        expected = f"Bearer {self.token}"
        return bool(header) and hmac.compare_digest(header.encode(), expected.encode())

    # ---- JSON-RPC ------------------------------------------------------------------------

    def handle_message(self, message: Any) -> dict[str, Any] | None:
        """Responde a uma mensagem JSON-RPC. Notificações (sem id) não têm resposta."""
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _error(None, -32600, "Requisição inválida.")
        if "id" not in message:
            return None
        request_id = message["id"]
        method = message.get("method")
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        try:
            if method == "initialize":
                requested = params.get("protocolVersion")
                version = requested if requested in SUPPORTED_VERSIONS else SUPPORTED_VERSIONS[0]
                result: dict[str, Any] = {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": self._name, "version": self._version},
                }
                if self._instructions:
                    result["instructions"] = self._instructions
                return _result(request_id, result)
            if method == "ping":
                return _result(request_id, {})
            if method == "tools/list":
                return _result(request_id, {"tools": self._list_tools()})
            if method == "tools/call":
                name = params.get("name")
                arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
                if not isinstance(name, str):
                    return _error(request_id, -32602, "Nome da ferramenta ausente.")
                return _result(request_id, self._call_tool(name, arguments))
            return _error(request_id, -32601, f"Método não suportado: {method}")
        except Exception:  # noqa: BLE001 - o Claude sempre recebe uma resposta
            logger.exception("Erro no servidor MCP")
            return _error(request_id, -32603, "Erro interno da KIRA.")


class _QuietServer(ThreadingHTTPServer):
    """Não registra como erro o cliente fechar a conexão (normal ao fim de cada resposta)."""

    def handle_error(self, request: Any, client_address: Any) -> None:
        import sys

        if isinstance(sys.exc_info()[1], (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _is_local(value: str | None, with_scheme: bool) -> bool:
    if not value:
        return with_scheme  # Host é obrigatório; Origin pode faltar (só navegadores o enviam)
    host = urlparse(value).hostname if with_scheme else value.rsplit(":", 1)[0].strip("[]")
    return host in LOCAL_HOSTS


def _build_handler(server: McpHttpServer) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_POST(self) -> None:  # noqa: N802
            if not self._allowed():
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY_BYTES:
                self._send(400, {"error": "corpo inválido"})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send(400, _error(None, -32700, "JSON inválido."))
                return
            if isinstance(payload, list):
                responses = [r for r in (server.handle_message(m) for m in payload) if r is not None]
                self._send(200, responses) if responses else self._send_empty(202)
                return
            response = server.handle_message(payload)
            self._send(200, response) if response is not None else self._send_empty(202)

        def do_GET(self) -> None:  # noqa: N802 - sem stream de eventos do servidor
            if self._allowed():
                self._send_empty(405)

        def do_DELETE(self) -> None:  # noqa: N802 - sessões não são usadas
            if self._allowed():
                self._send_empty(200)

        def _allowed(self) -> bool:
            status = 0
            if urlparse(self.path).path != "/mcp":
                status = 404
            elif not _is_local(self.headers.get("Host"), with_scheme=False) or not _is_local(
                self.headers.get("Origin"), with_scheme=True
            ):
                status = 403
            elif not server.is_authorized(self.headers.get("Authorization")):
                status = 401
            if not status:
                return True
            # Descarta o corpo e fecha a conexão (o corpo não lido não pode virar a "próxima" requisição).
            length = int(self.headers.get("Content-Length") or 0)
            if 0 < length <= MAX_BODY_BYTES:
                self.rfile.read(length)
            self.close_connection = True
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()
            return False

        def _send(self, status: int, body: Any) -> None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _send_empty(self, status: int) -> None:
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            logger.debug("MCP: " + format, *args)

    return Handler
