import pytest

from app.services.files_service import FilesService, QuickFolder


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "Projetos").mkdir()
    (tmp_path / "Projetos" / "relatorio-final.pdf").write_bytes(b"x" * 10)
    (tmp_path / "anotacoes.txt").write_text("oi", encoding="utf-8")
    (tmp_path / ".oculto").write_text("x", encoding="utf-8")
    return tmp_path


@pytest.fixture
def files(tree):
    return FilesService([QuickFolder("home", "Pessoal", str(tree)), QuickFolder("x", "Inexistente", str(tree / "nada"))])


def test_lists_folders_first_and_hides_hidden_files(files, tree):
    listing = files.list_directory(str(tree))

    assert [e["name"] for e in listing["entries"]] == ["Projetos", "anotacoes.txt"]
    assert listing["entries"][1]["extension"] == "txt"
    assert listing["parent"] is not None


def test_search_is_recursive_and_case_insensitive(files, tree):
    result = files.search(str(tree), "RELATORIO")

    assert [e["name"] for e in result["entries"]] == ["relatorio-final.pdf"]
    assert result["truncated"] is False


def test_search_requires_two_characters(files, tree):
    with pytest.raises(ValueError):
        files.search(str(tree), "a")


def test_quick_folders_skip_missing_paths(files):
    assert [f["id"] for f in files.quick_folders()] == ["home"]


def test_missing_directory_raises_friendly_error(files, tree):
    with pytest.raises(ValueError, match="Pasta não encontrada"):
        files.list_directory(str(tree / "nao-existe"))
