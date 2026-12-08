import base64
import json

import pytest

from app.services.conversation_store import ConversationStore
from app.services.integrations import parse_extra_servers
from app.utils.attachments import save_attachment


def conversation(conversation_id, text):
    return {"conversation_id": conversation_id, "messages": [
        {"role": "user", "content": text, "created_at": "2026-12-02T10:00:00"},
        {"role": "assistant", "content": "ok", "created_at": "2026-12-02T10:00:05"},
    ]}


def test_store_lists_opens_and_deletes(tmp_path):
    store = ConversationStore(tmp_path / "conversas")
    store.write(conversation("a" * 32, "Primeira conversa sobre PCs"))
    store.write(conversation("b" * 32, "Segunda"))
    store.write({"conversation_id": "c" * 32, "messages": []})  # vazia não aparece
    assert [c["title"] for c in store.list_all()] == ["Segunda", "Primeira conversa sobre PCs"]
    assert store.read()["conversation_id"] == "c" * 32
    store.open("a" * 32)
    assert store.read()["messages"][0]["content"].startswith("Primeira")
    store.delete("a" * 32)
    assert store.read() == {}
    with pytest.raises(ValueError):
        store.open("../../etc")


def test_store_migrates_legacy_file(tmp_path):
    legacy = tmp_path / "conversa.json"
    legacy.write_text(json.dumps(conversation("d" * 32, "antiga")), encoding="utf-8")
    store = ConversationStore(tmp_path / "conversas", legacy_file=legacy)
    assert store.read()["conversation_id"] == "d" * 32
    assert not legacy.exists() and (tmp_path / "conversa.migrada.json").exists()


def test_extra_mcp_servers_validation():
    servers = parse_extra_servers(json.dumps({"mcpServers": {
        "agenda": {"command": "npx", "args": ["-y", "pacote"], "env": {"A": "1"}},
        "email": {"url": "https://mcp.exemplo.com/mcp", "headers": {"Authorization": "x"}},
    }}))
    assert servers["agenda"]["type"] == "stdio" and servers["email"]["type"] == "http"
    for bad in ['{"kira": {"command": "x"}}', '{"a b": {"command": "x"}}', '{"x": {"url": "ftp://a"}}', '{"x": {}}', "[1]", "{oops"]:
        with pytest.raises(ValueError):
            parse_extra_servers(bad)
    assert parse_extra_servers("") == {}


def test_save_attachment(tmp_path):
    path = save_attachment(tmp_path / "anexos", "../print da tela.png", base64.b64encode(b"PNGDATA").decode())
    assert path.endswith("print da tela.png") and (tmp_path / "anexos") in __import__("pathlib").Path(path).parents
    with pytest.raises(ValueError):
        save_attachment(tmp_path / "anexos", "x", "não é base64!")
