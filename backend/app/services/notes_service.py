"""Notas rápidas, salvas em data/notes.json."""

import uuid
from datetime import datetime, timezone
from typing import Any

from app.utils.json_store import JsonStore

MAX_NOTE_LENGTH = 2000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class NotesService:
    def __init__(self, store: JsonStore) -> None:
        self._store = store

    def list_all(self) -> list[dict[str, Any]]:
        notes = [note for note in self._read() if isinstance(note, dict) and "id" in note]
        # Fixadas primeiro; dentro de cada grupo, as alteradas mais recentemente.
        return sorted(notes, key=lambda n: (n.get("pinned", False), n.get("updated_at", "")), reverse=True)

    def create(self, text: str) -> dict[str, Any]:
        note = {
            "id": uuid.uuid4().hex,
            "text": _validate_text(text),
            "pinned": False,
            "created_at": _now(),
            "updated_at": _now(),
        }
        self._store.write([note, *self._read()])
        return note

    def update(self, note_id: str, text: str | None = None, pinned: bool | None = None) -> dict[str, Any]:
        notes = self._read()
        note = _find(notes, note_id)
        if text is not None:
            note["text"] = _validate_text(text)
        if pinned is not None:
            note["pinned"] = bool(pinned)
        note["updated_at"] = _now()
        self._store.write(notes)
        return note

    def delete(self, note_id: str) -> None:
        notes = self._read()
        _find(notes, note_id)
        self._store.write([note for note in notes if note.get("id") != note_id])

    def _read(self) -> list[dict[str, Any]]:
        data = self._store.read()
        return data if isinstance(data, list) else []


def _find(notes: list[dict[str, Any]], note_id: str) -> dict[str, Any]:
    for note in notes:
        if note.get("id") == note_id:
            return note
    raise ValueError("Nota não encontrada.")


def _validate_text(text: str) -> str:
    text = (text or "").strip()
    if not text:
        raise ValueError("A nota não pode ficar vazia.")
    if len(text) > MAX_NOTE_LENGTH:
        raise ValueError(f"A nota pode ter no máximo {MAX_NOTE_LENGTH} caracteres.")
    return text
