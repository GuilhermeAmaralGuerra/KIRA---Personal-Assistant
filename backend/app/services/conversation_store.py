"""Histórico de conversas: uma conversa por arquivo em data/conversas/<id>.json.

Tem a mesma interface do JsonStore (read/write) para a conversa ATUAL, e mais:
listar, abrir, apagar. Migra o arquivo antigo (data/conversa.json) na primeira vez.
"""

import json
import re
import threading
from pathlib import Path
from typing import Any

from app.utils.json_store import JsonStore

_SAFE_ID = re.compile(r"^[0-9a-f]{8,64}$")
MAX_LISTED = 100
TITLE_LENGTH = 60


class ConversationStore:
    def __init__(self, folder: Path, legacy_file: Path | None = None) -> None:
        self._folder = folder
        self._current_file = JsonStore(folder / "atual.json", dict)
        self._lock = threading.RLock()
        if legacy_file is not None:
            self._migrate(legacy_file)

    # ---- conversa atual (interface do JsonStore) ------------------------------------------

    def read(self) -> dict[str, Any]:
        with self._lock:
            current = self._current_id()
            if not current:
                return {}
            data = self._file(current).read()
            return data if isinstance(data, dict) else {}

    def write(self, data: dict[str, Any]) -> None:
        with self._lock:
            conversation_id = data.get("conversation_id")
            if not isinstance(conversation_id, str) or not _SAFE_ID.match(conversation_id):
                raise ValueError("Conversa sem identificador válido.")
            self._file(conversation_id).write(data)
            self._current_file.write({"id": conversation_id})

    # ---- histórico ------------------------------------------------------------------------

    def list_all(self) -> list[dict[str, Any]]:
        conversations = []
        for path in sorted(self._folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            if path.name == "atual.json":
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            messages = [m for m in data.get("messages", []) if isinstance(m, dict)]
            if not messages:
                continue
            first = next((m.get("content", "") for m in messages if m.get("role") == "user"), "")
            title = " ".join(str(first).split())
            conversations.append({
                "id": data.get("conversation_id", path.stem),
                "title": (title[: TITLE_LENGTH - 1] + "…") if len(title) > TITLE_LENGTH else (title or "Conversa"),
                "updated_at": messages[-1].get("created_at", ""),
                "messages": len(messages),
            })
            if len(conversations) >= MAX_LISTED:
                break
        return conversations

    def current_id(self) -> str | None:
        return self._current_id()

    def open(self, conversation_id: str) -> None:
        with self._lock:
            self._check(conversation_id)
            if not self._path(conversation_id).exists():
                raise ValueError("Conversa não encontrada.")
            self._current_file.write({"id": conversation_id})

    def delete(self, conversation_id: str) -> None:
        with self._lock:
            self._check(conversation_id)
            self._path(conversation_id).unlink(missing_ok=True)
            if self._current_id() == conversation_id:
                self._current_file.write({})

    # ---- internos -------------------------------------------------------------------------

    def _current_id(self) -> str | None:
        data = self._current_file.read()
        value = data.get("id") if isinstance(data, dict) else None
        return value if isinstance(value, str) and _SAFE_ID.match(value) else None

    def _check(self, conversation_id: str) -> None:
        if not isinstance(conversation_id, str) or not _SAFE_ID.match(conversation_id):
            raise ValueError("Conversa inválida.")

    def _path(self, conversation_id: str) -> Path:
        return self._folder / f"{conversation_id}.json"

    def _file(self, conversation_id: str) -> JsonStore:
        return JsonStore(self._path(conversation_id), dict)

    def _migrate(self, legacy_file: Path) -> None:
        if not legacy_file.exists() or self._current_id():
            return
        try:
            data = json.loads(legacy_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if isinstance(data, dict) and isinstance(data.get("conversation_id"), str) and _SAFE_ID.match(data["conversation_id"]):
            self.write(data)
            legacy_file.replace(legacy_file.with_suffix(".migrada.json"))
