import json

import pytest

from app.services.memory_service import INDEX_FILE, MemoryService


@pytest.fixture
def memory(tmp_path):
    service = MemoryService(tmp_path / "memoria")
    service.ensure_initialized()
    return service


def test_initializes_templates_without_overwriting(memory):
    (memory.root / "perfil.md").write_text("# Perfil\n\nGosta de café", encoding="utf-8")
    memory.ensure_initialized()
    assert (memory.root / "perfil.md").read_text(encoding="utf-8").endswith("Gosta de café")
    paths = [f["path"] for f in memory.summary()["files"]]
    assert paths[0] == INDEX_FILE
    assert {"perfil.md", "dados/rotinas.json"} <= set(paths)


def test_templates_json_are_valid(memory):
    data = json.loads((memory.root / "dados/rotinas.json").read_text(encoding="utf-8"))
    assert [r["nome"] for r in data["rotinas"]] == ["Bom dia", "Modo foco", "Resumo da noite", "Organizar memória"]
    assert [r["nome"] for r in memory.routines()] == ["Bom dia", "Modo foco", "Resumo da noite", "Organizar memória"]


def test_write_and_read_markdown(memory):
    memory.write("projetos/viagem.md", "# Viagem\n\nIr para Lisboa em 2027-03")
    data = memory.read("projetos/viagem.md")
    assert data["content"].startswith("# Viagem")
    assert data["kind"] == "md"
    assert "Lisboa" in data["preview"]


def test_rejects_invalid_json(memory):
    with pytest.raises(ValueError, match="JSON inválido"):
        memory.write("dados/rotinas.json", "{ quebrado")


@pytest.mark.parametrize(
    "path",
    ["../fora.md", "..\\fora.md", "C:/Windows/x.md", "/etc/x.md", "sub/../../x.md", "script.py", "", "a//b.md"],
)
def test_blocks_paths_outside_memory(memory, path):
    with pytest.raises(ValueError):
        memory.write(path, "x")


def test_marks_invalid_json_written_by_someone_else(memory):
    (memory.root / "dados" / "rotinas.json").write_text("{oops", encoding="utf-8")
    assert memory.routines() == []
    entry = next(f for f in memory.summary()["files"] if f["path"] == "dados/rotinas.json")
    assert entry["valid"] is False


def test_delete_template_recreates_it_empty(memory):
    memory.write("perfil.md", "# Perfil\n\nAlgo")
    memory.delete("perfil.md")
    assert memory.read("perfil.md")["content"] == "# Perfil\n\n(nada ainda)\n"


def test_create_refuses_existing(memory):
    memory.create("projetos/novo.md")
    with pytest.raises(ValueError, match="Já existe"):
        memory.create("projetos/novo.md")


def test_clear_restores_templates(memory):
    memory.write("projetos/a.md", "# A")
    memory.clear()
    paths = [f["path"] for f in memory.summary()["files"]]
    assert "projetos/a.md" not in paths
    assert INDEX_FILE in paths


def test_index_for_prompt_is_truncated(memory):
    memory.write(INDEX_FILE, "# Memória\n" + "x" * 10000)
    text = memory.index_for_prompt()
    assert len(text) < 6200
    assert "cortado" in text


def test_upgrades_untouched_legacy_templates_only(tmp_path):
    from app.services.memory_service import LEGACY_INDEX_LINE, LEGACY_TEMPLATES

    root = tmp_path / "memoria"
    (root / "dados").mkdir(parents=True)
    (root / "dados" / "rotinas.json").write_text(LEGACY_TEMPLATES["dados/rotinas.json"], encoding="utf-8")
    (root / "dados" / "lembretes.json").write_text('{"lembretes": ["comprar pão"]}', encoding="utf-8")  # alterado: fica
    (root / INDEX_FILE).write_text("# Memória\n" + LEGACY_INDEX_LINE + "- outra linha\n", encoding="utf-8")

    service = MemoryService(root)
    service.ensure_initialized()

    assert [r["nome"] for r in service.routines()] == ["Bom dia", "Modo foco", "Resumo da noite", "Organizar memória"]  # modelo antigo intocado: atualizado
    assert "comprar pão" in (root / "dados" / "lembretes.json").read_text(encoding="utf-8")
    index = (root / INDEX_FILE).read_text(encoding="utf-8")
    assert "lembretes.json" not in index and "- outra linha" in index
