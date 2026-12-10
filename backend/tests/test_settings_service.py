import json

import pytest

from app.services.settings_service import SettingsService
from app.utils.json_store import JsonStore


@pytest.fixture
def store(tmp_path):
    return JsonStore(tmp_path / "settings.json", dict)


@pytest.fixture
def service(store):
    return SettingsService(store, default_music_folder="C:/Musicas")


def test_returns_defaults_when_file_does_not_exist(service):
    settings = service.get()

    assert settings["assistant"]["auto_collapse"] is True
    assert settings["music"]["folder"] == "C:/Musicas"


def test_update_merges_partial_changes_and_persists(service, store):
    service.update({"user": {"name": "  Gui  "}})
    service.update({"user": {"theme": "light"}})

    on_disk = json.loads(store.path.read_text(encoding="utf-8"))
    assert on_disk["user"]["name"] == "Gui"
    assert on_disk["user"]["theme"] == "light"
    assert on_disk["user"]["accent"] == "#7c5cff"  # campos não enviados continuam


def test_invalid_values_fall_back_to_defaults_or_limits(service):
    settings = service.update(
        {
            "user": {"accent": "vermelho", "theme": "neon", "collapsed_display": "x"},
            "assistant": {"collapse_delay_ms": 99999, "auto_collapse": "sim"},
            "music": {"volume": 7, "repeat": "sempre"},
        }
    )

    assert settings["user"]["accent"] == "#7c5cff"
    assert settings["user"]["theme"] == "dark"
    assert settings["user"]["collapsed_display"] == "clock"
    assert settings["assistant"]["collapse_delay_ms"] == 5000
    assert settings["assistant"]["auto_collapse"] is True  # tipo errado → padrão
    assert settings["music"]["volume"] == 1.0
    assert settings["music"]["repeat"] == "off"


def test_unknown_keys_are_dropped_and_new_keys_are_filled(service, store):
    # Arquivo de uma versão anterior (com avatar em emoji e nome do assistente).
    store.write({"user": {"name": "Ana", "avatar": "🙂"}, "assistant": {"name": "Ilha"}, "obsolete": True})

    settings = service.get()

    assert settings["user"]["name"] == "Ana"
    assert "avatar" not in settings["user"]
    assert "name" not in settings["assistant"]
    assert "obsolete" not in settings
    assert settings["assistant"]["always_on_top"] is True


def test_corrupted_file_is_backed_up_and_defaults_are_used(service, store):
    store.path.write_text("{ isto não é json", encoding="utf-8")

    assert service.get()["user"]["theme"] == "dark"
    assert store.path.with_suffix(".corrupt.json").exists()


def test_reset_restores_defaults(service):
    service.update({"user": {"name": "Gui"}})

    assert service.reset()["user"]["name"] == ""


def test_rejects_non_dict_patch(service):
    with pytest.raises(ValueError):
        service.update(["não", "é", "dict"])  # type: ignore[arg-type]


def test_ai_settings_default_and_validation(service):
    ai = service.get()["ai"]
    assert ai == {
        "model": "default",
        "effort": "default",
        "memory_enabled": True,
        "privacy_acknowledged": False,
        "always_allow": [],
        "browser_visible": True,
        "browser_account_sites": [],
        "browser_allowed_sites": [],
        "clipboard_history": True,
        "extra_mcp_servers": "{}",
    }

    ai = service.update({"ai": {"model": "opus", "effort": "high"}})["ai"]
    assert (ai["model"], ai["effort"]) == ("opus", "high")

    ai = service.update({"ai": {"model": "gpt-5", "effort": "turbo"}})["ai"]
    assert (ai["model"], ai["effort"]) == ("default", "default")


def test_always_allow_keeps_only_valid_tool_names(service):
    ai = service.update({"ai": {"always_allow": ["tela_capturar", "tela_capturar", "../hack", 7, "X"]}})["ai"]
    assert ai["always_allow"] == ["tela_capturar"]
