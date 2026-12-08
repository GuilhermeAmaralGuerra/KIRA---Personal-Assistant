"""Escolha da tela da ilha. Tudo com telas simuladas: nenhuma janela real é movida."""

from unittest.mock import MagicMock

import pytest

from app.api import Api
from app.services.settings_service import SettingsService
from app.utils.json_store import JsonStore
from app.utils.win32 import Monitor, Rect
from app.window import island as island_module
from app.window.island import Island, IslandMode, display_options, pick_monitor

PRIMARY = Monitor(r"\\.\DISPLAY1", Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1040), primary=True)
SECOND = Monitor(r"\\.\DISPLAY2", Rect(1920, -200, 4480, 1240), Rect(1920, -200, 4480, 1240), primary=False)
MONITORS = [PRIMARY, SECOND]


@pytest.fixture
def settings(tmp_path):
    return SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="C:/Musicas")


# ---- configuração salva ----------------------------------------------------------------


def test_display_defaults_to_primary(settings):
    assert settings.get()["assistant"]["display"] == ""


def test_display_choice_is_saved(settings, tmp_path):
    settings.update({"assistant": {"display": r"\\.\DISPLAY2"}})

    reopened = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="C:/Musicas")
    assert reopened.get()["assistant"]["display"] == r"\\.\DISPLAY2"


@pytest.mark.parametrize("value", ["DISPLAY2", r"C:\Windows", r"\\.\DISPLAY", "x" * 200, 2])
def test_invalid_display_falls_back_to_primary(settings, value):
    assert settings.update({"assistant": {"display": value}})["assistant"]["display"] == ""


# ---- qual tela usar ---------------------------------------------------------------------


def test_pick_monitor_uses_the_chosen_display():
    assert pick_monitor(MONITORS, r"\\.\DISPLAY2") == SECOND


def test_pick_monitor_falls_back_to_primary_when_missing_or_empty():
    assert pick_monitor(MONITORS, r"\\.\DISPLAY9") == PRIMARY
    assert pick_monitor(MONITORS, "") == PRIMARY
    assert pick_monitor([], "") is None


def test_display_options_lists_screens_and_flags_disconnected_choice():
    options = display_options(MONITORS, r"\\.\DISPLAY9")

    assert [d["label"] for d in options["displays"]] == ["Tela 1 (principal)", "Tela 2"]
    assert options["displays"][1]["width"] == 2560
    assert options["current"] == PRIMARY.device
    assert options["saved_missing"] is True
    assert display_options(MONITORS, SECOND.device)["saved_missing"] is False


# ---- a janela vai para a tela certa -------------------------------------------------------


@pytest.fixture
def fake_screens(monkeypatch):
    monkeypatch.setattr(island_module.win32, "list_monitors", lambda: MONITORS)
    monkeypatch.setattr(island_module.win32, "get_dpi_scale", lambda hwnd: 1.0)


def test_island_is_centered_at_the_top_of_the_chosen_screen(fake_screens):
    island = Island("KIRA", "index.html", "#000", always_on_top=True, display=SECOND.device)

    rect = island._target_rect(IslandMode.COLLAPSED)
    assert rect == Rect(1920 + (2560 - 360) // 2, -200 + 10, 1920 + (2560 - 360) // 2 + 360, -200 + 10 + 48)
    assert island._target_rect(IslandMode.FULLSCREEN) == SECOND.work_area


def test_set_display_moves_the_island_when_running(fake_screens):
    island = Island("KIRA", "index.html", "#000", always_on_top=True)
    island._animate_to = MagicMock()
    island._running = True

    island.set_display(SECOND.device)

    target = island._animate_to.call_args.args[0]
    assert SECOND.work_area.contains(target.left, target.top)


def test_set_display_before_start_only_remembers(fake_screens):
    island = Island("KIRA", "index.html", "#000", always_on_top=True)
    island._animate_to = MagicMock()

    island.set_display(SECOND.device)

    island._animate_to.assert_not_called()
    assert island._target_rect(IslandMode.COLLAPSED).left > 1920


# ---- pela API (o que o menu de configurações chama) ----------------------------------------


def make_api(settings):
    startup = MagicMock(is_supported=False)
    startup.is_enabled.return_value = False
    island = MagicMock()
    services = {name: MagicMock() for name in ("notes", "music", "now_playing", "files", "storage", "system", "assistant")}
    return Api(island=island, settings=settings, startup=startup, **services), island


def test_changing_display_in_settings_moves_the_island(settings):
    api, island = make_api(settings)

    response = api.update_settings({"assistant": {"display": SECOND.device}})

    assert response["ok"]
    island.set_display.assert_called_once_with(SECOND.device)


def test_other_settings_do_not_move_the_island(settings):
    api, island = make_api(settings)

    api.update_settings({"user": {"name": "Gui"}})

    island.set_display.assert_not_called()


def test_get_displays_reports_current_screen(settings, monkeypatch):
    monkeypatch.setattr("app.api.win32.list_monitors", lambda: MONITORS)
    api, _ = make_api(settings)
    settings.update({"assistant": {"display": SECOND.device}})

    data = api.get_displays()["data"]

    assert data["current"] == SECOND.device
    assert len(data["displays"]) == 2


def test_set_display_sends_new_fullscreen_size_before_moving(fake_screens):
    """Bug: indo de uma tela grande para uma menor em tela cheia, o painel ficava com o tamanho antigo."""
    island = Island("KIRA", "index.html", "#000", always_on_top=True, display=SECOND.device)
    calls = []
    island.emit = lambda channel, payload: calls.append(("emit", channel, payload))
    island._animate_to = lambda rect: calls.append(("move", rect))
    island._running = True
    island._mode = IslandMode.FULLSCREEN

    island.set_display(PRIMARY.device)

    assert calls[0] == ("emit", "island", {"fullscreen_size": [1920, 1040]})
    assert calls[1] == ("move", PRIMARY.work_area)


def test_fullscreen_size_is_in_css_pixels(monkeypatch):
    monkeypatch.setattr(island_module.win32, "list_monitors", lambda: MONITORS)
    monkeypatch.setattr(island_module.win32, "get_dpi_scale", lambda hwnd: 1.25)
    island = Island("KIRA", "index.html", "#000", always_on_top=True, display=SECOND.device)

    assert island.fullscreen_size() == [2048, 1152]  # 2560x1440 físicos a 125%
