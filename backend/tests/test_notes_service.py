import pytest

from app.services.notes_service import NotesService
from app.utils.json_store import JsonStore


@pytest.fixture
def notes(tmp_path):
    return NotesService(JsonStore(tmp_path / "notes.json", list))


def test_create_update_and_delete(notes):
    note = notes.create("  Comprar café  ")
    assert note["text"] == "Comprar café"

    notes.update(note["id"], text="Comprar café e pão")
    assert notes.list_all()[0]["text"] == "Comprar café e pão"

    notes.delete(note["id"])
    assert notes.list_all() == []


def test_pinned_notes_come_first(notes):
    first = notes.create("primeira")
    notes.create("segunda")

    notes.update(first["id"], pinned=True)

    assert [n["text"] for n in notes.list_all()] == ["primeira", "segunda"]


def test_rejects_empty_and_unknown_notes(notes):
    with pytest.raises(ValueError):
        notes.create("   ")
    with pytest.raises(ValueError):
        notes.update("nao-existe", text="x")
    with pytest.raises(ValueError):
        notes.delete("nao-existe")
