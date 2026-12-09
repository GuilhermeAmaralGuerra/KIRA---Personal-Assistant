"""Pasta de dados em %LOCALAPPDATA%\\KIRA e migração da pasta antiga. Só pastas temporárias do projeto."""

import shutil
from pathlib import Path

import pytest

from app import config
from app.utils import data_migration
from app.utils.data_migration import MARKER_NAME, choose_data_dir

# ---- onde ficam os dados -------------------------------------------------------------------


def test_default_is_kira_inside_localappdata(tmp_path):
    environ = {"LOCALAPPDATA": str(tmp_path / "Local")}

    assert config.resolve_data_dir(environ, home=tmp_path) == tmp_path / "Local" / "KIRA"


def test_without_localappdata_uses_the_user_profile(tmp_path):
    assert config.resolve_data_dir({}, home=tmp_path) == tmp_path / "AppData" / "Local" / "KIRA"


def test_kira_data_dir_overrides_everything(tmp_path):
    environ = {"KIRA_DATA_DIR": str(tmp_path / "teste"), "LOCALAPPDATA": str(tmp_path / "Local")}

    assert config.resolve_data_dir(environ, home=tmp_path) == (tmp_path / "teste").resolve()


def test_set_data_dir_moves_every_path(tmp_path):
    original = config.DATA_DIR
    try:
        config.set_data_dir(tmp_path / "dados")
        for path in (config.SETTINGS_FILE, config.NOTES_FILE, config.CONVERSATIONS_DIR, config.REMINDERS_FILE,
                     config.ACTIONS_LOG_FILE, config.MEMORY_DIR, config.ATTACHMENTS_DIR, config.BROWSER_PROFILE_DIR):
            assert path.is_relative_to(tmp_path / "dados")
    finally:
        config.set_data_dir(original)


# ---- migração da pasta antiga ----------------------------------------------------------------


@pytest.fixture
def legacy(tmp_path):
    folder = tmp_path / "app" / "data"
    (folder / "memoria").mkdir(parents=True)
    (folder / "settings.json").write_text('{"user": {"name": "Gui"}}', encoding="utf-8")
    (folder / "memoria" / "perfil.md").write_text("# Perfil", encoding="utf-8")
    return folder


@pytest.fixture
def target(tmp_path):
    return tmp_path / "Local" / "KIRA"


def test_first_run_copies_old_data_and_keeps_the_original(legacy, target):
    assert choose_data_dir(legacy, target) == target

    assert (target / "settings.json").read_text(encoding="utf-8") == '{"user": {"name": "Gui"}}'
    assert (target / "memoria" / "perfil.md").exists()
    assert (legacy / "settings.json").exists()  # nada é apagado
    assert str(target) in (legacy / MARKER_NAME).read_text(encoding="utf-8")
    assert not (target / MARKER_NAME).exists()


def test_runs_only_once(legacy, target):
    choose_data_dir(legacy, target)
    (target / "settings.json").write_text("{}", encoding="utf-8")  # usuário mudou algo na pasta nova

    assert choose_data_dir(legacy, target) == target
    assert (target / "settings.json").read_text(encoding="utf-8") == "{}"


def test_never_mixes_with_data_already_in_the_new_folder(legacy, target):
    target.mkdir(parents=True)
    (target / "notes.json").write_text("[]", encoding="utf-8")

    assert choose_data_dir(legacy, target) == target
    assert not (target / "settings.json").exists()
    assert not (legacy / MARKER_NAME).exists()


def test_empty_new_folder_still_receives_the_old_data(legacy, target):
    target.mkdir(parents=True)

    choose_data_dir(legacy, target)

    assert (target / "settings.json").exists()


def test_without_old_folder_nothing_happens(tmp_path, target):
    assert choose_data_dir(tmp_path / "nao-existe", target) == target
    assert not target.exists()  # a KIRA cria o que precisar depois


def test_same_folder_is_not_copied(legacy):
    assert choose_data_dir(legacy, legacy) == legacy
    assert not (legacy / MARKER_NAME).exists()


def test_browser_caches_are_not_copied(legacy, target):
    profile = legacy / ".kira" / "navegador"
    (profile / "Default" / "Cache").mkdir(parents=True)
    (profile / "Default" / "Cache" / "data_0").write_bytes(b"x" * 100)
    (profile / "Default" / "Cookies").write_bytes(b"cookies")

    choose_data_dir(legacy, target)

    assert (target / ".kira" / "navegador" / "Default" / "Cookies").exists()
    assert not (target / ".kira" / "navegador" / "Default" / "Cache").exists()


def test_failed_copy_keeps_using_the_old_folder_and_retries_later(legacy, target, monkeypatch):
    def broken_copy(*args, **kwargs):
        raise OSError("disco cheio")

    monkeypatch.setattr(data_migration.shutil, "copytree", broken_copy)
    assert choose_data_dir(legacy, target) == legacy
    assert not target.exists()
    assert not target.with_name("KIRA.copiando").exists()
    assert not (legacy / MARKER_NAME).exists()

    monkeypatch.undo()
    assert choose_data_dir(legacy, target) == target  # na próxima abertura dá certo
    assert (target / "settings.json").exists()


def copy_then_fail(monkeypatch, failing_file: str):
    """Copia de verdade e, no fim, relata um arquivo que falhou (como o shutil faz)."""
    real_copytree = shutil.copytree
    depth = {"value": 0}

    def fake(source, destination, *args, **kwargs):
        depth["value"] += 1
        try:
            result = real_copytree(source, destination, *args, **kwargs)
        finally:
            depth["value"] -= 1
        if depth["value"] == 0:  # só a chamada de fora (o copytree chama a si mesmo nas subpastas)
            raise shutil.Error([(str(Path(source) / failing_file), "destino", "arquivo em uso")])
        return result

    monkeypatch.setattr(data_migration.shutil, "copytree", fake)


def test_locked_browser_files_do_not_block_the_migration(legacy, target, monkeypatch):
    copy_then_fail(monkeypatch, ".kira/navegador/lockfile")

    assert choose_data_dir(legacy, target) == target
    assert (target / "settings.json").exists()


def test_other_copy_errors_abort_the_migration(legacy, target, monkeypatch):
    copy_then_fail(monkeypatch, "memoria/perfil.md")

    assert choose_data_dir(legacy, target) == legacy
    assert not target.exists()
