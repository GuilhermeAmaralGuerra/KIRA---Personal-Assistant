"""Modo dormir: configurações, tamanho da pílula, ferramenta e comando rápido. Nada mexe no PC de verdade."""

import pytest

from app.services.quick_commands import parse
from app.services.settings_service import SettingsService
from app.services.tools import build_tools
from app.services.tools.base import FREE, ToolContext
from app.utils.json_store import JsonStore
from app.utils.win32 import Monitor, Rect
from app.window import island as island_module
from app.window.island import Island, IslandMode, island_sizes


@pytest.fixture
def settings(tmp_path):
    return SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="C:/Musicas")


# ---- configurações -------------------------------------------------------------------------


def test_sleep_defaults(settings):
    sleep = settings.get()["sleep"]

    assert sleep == {
        "idle_enabled": True, "idle_minutes": 15, "schedule_enabled": False,
        "start": "23:00", "end": "07:00", "wake_on_hover": True,
    }


def test_sleep_settings_are_saved(settings, tmp_path):
    settings.update({"sleep": {"idle_minutes": 30, "schedule_enabled": True, "start": "22:30", "end": "06:45", "wake_on_hover": False}})

    reopened = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="C:/Musicas").get()["sleep"]
    assert reopened["idle_minutes"] == 30
    assert (reopened["start"], reopened["end"]) == ("22:30", "06:45")
    assert reopened["schedule_enabled"] is True and reopened["wake_on_hover"] is False


@pytest.mark.parametrize(("minutes", "expected"), [(0, 1), (-5, 1), (999, 120), (45, 45)])
def test_idle_minutes_are_limited(settings, minutes, expected):
    assert settings.update({"sleep": {"idle_minutes": minutes}})["sleep"]["idle_minutes"] == expected


@pytest.mark.parametrize("value", ["24:00", "7:00", "23h", "", "12:60", 2300])
def test_invalid_times_fall_back_to_defaults(settings, value):
    sleep = settings.update({"sleep": {"start": value, "end": value}})["sleep"]

    assert (sleep["start"], sleep["end"]) == ("23:00", "07:00")


# ---- janela -------------------------------------------------------------------------------------


def test_sleep_pill_is_smaller_than_the_collapsed_pill():
    sizes = island_sizes()

    assert sizes["sleep"][0] < sizes["collapsed"][0]
    assert sizes["sleep"][1] < sizes["collapsed"][1]


def test_sleep_pill_is_centered_at_the_top(monkeypatch):
    screen = Monitor(r"\\.\DISPLAY1", Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1040), primary=True)
    monkeypatch.setattr(island_module.win32, "list_monitors", lambda: [screen])
    monkeypatch.setattr(island_module.win32, "get_dpi_scale", lambda hwnd: 1.0)
    island = Island("KIRA", "index.html", "#000", always_on_top=True)

    width, height = island_sizes()["sleep"]
    assert island._target_rect(IslandMode("sleep")) == Rect((1920 - width) // 2, 10, (1920 - width) // 2 + width, 10 + height)


# ---- ferramenta e comando rápido -----------------------------------------------------------------


def test_sleep_tool_tells_the_interface_and_runs_without_asking():
    events = []
    ctx = ToolContext(services={}, emit_ui=lambda channel, payload: events.append((channel, payload)))
    tool = {t.name: t for t in build_tools(lambda: ctx)}["kira_dormir"]

    result = tool.handler({}, ctx)

    assert events == [("command", {"action": "sleep"})]
    assert tool.risk_for({}) == FREE
    assert "dormir" in result.text


@pytest.mark.parametrize("text", ["dormir", "Kira, vai dormir", "modo dormir", "pode dormir!", "hora de dormir", "a mimir"])
def test_quick_command_puts_kira_to_sleep(text):
    command = parse(text)

    assert command is not None and command.tool == "kira_dormir"


@pytest.mark.parametrize("text", ["dormir o pc", "suspender o pc", "quero dormir cedo hoje"])
def test_sleeping_the_pc_is_not_the_sleep_mode(text):
    command = parse(text)

    assert command is None or command.tool != "kira_dormir"
