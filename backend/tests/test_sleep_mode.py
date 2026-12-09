"""Modo dormir: configurações, tamanho da pílula, ferramenta e comando rápido. Nada mexe no PC de verdade."""

from contextlib import nullcontext

import pytest

from app.services.quick_commands import parse
from app.services.settings_service import SettingsService
from app.services.tools import build_tools
from app.services.tools.base import FREE, ToolContext
from app.utils.json_store import JsonStore
from app.utils.win32 import Monitor, Rect
from app.window import island as island_module
from app.window.island import Island, IslandMode, island_sizes, keep_inside, monitor_at


@pytest.fixture
def settings(tmp_path):
    return SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="C:/Musicas")


# ---- configurações -------------------------------------------------------------------------


def test_sleep_defaults(settings):
    sleep = settings.get()["sleep"]

    assert sleep == {
        "idle_enabled": True, "idle_minutes": 15, "schedule_enabled": False,
        "start": "23:00", "end": "07:00", "wake_on_hover": False,  # padrão: acorda só com clique (e dá para arrastar)
    }


def test_sleep_settings_are_saved(settings, tmp_path):
    settings.update({"sleep": {"idle_minutes": 30, "schedule_enabled": True, "start": "22:30", "end": "06:45", "wake_on_hover": True}})

    reopened = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="C:/Musicas").get()["sleep"]
    assert reopened["idle_minutes"] == 30
    assert (reopened["start"], reopened["end"]) == ("22:30", "06:45")
    assert reopened["schedule_enabled"] is True and reopened["wake_on_hover"] is True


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


# ---- arrastar dormindo e acordar na tela para onde foi levada --------------------------------------

PRIMARY = Monitor(r"\\.\DISPLAY1", Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1040), primary=True)
SECOND = Monitor(r"\\.\DISPLAY2", Rect(2400, 0, 4800, 1350), Rect(2400, 0, 4800, 1290), primary=False)


@pytest.fixture
def screens(monkeypatch):
    """Duas telas simuladas; nenhuma janela de verdade é movida e o mouse real não é usado."""
    state = {"rect": Rect(928, 10, 992, 40), "moves": [], "cursor": [], "buttons": []}
    monkeypatch.setattr(island_module.win32, "list_monitors", lambda: [PRIMARY, SECOND])
    monkeypatch.setattr(island_module.win32, "get_dpi_scale", lambda hwnd: 1.0)
    monkeypatch.setattr(island_module.win32, "get_window_rect", lambda hwnd: state["rect"])
    monkeypatch.setattr(island_module.win32, "set_window_bounds", lambda hwnd, rect: state["moves"].append(rect))
    monkeypatch.setattr(island_module.win32, "set_rounded_corners", lambda hwnd, rounded: None)
    monkeypatch.setattr(island_module.win32, "high_resolution_timer", nullcontext)
    monkeypatch.setattr(island_module.win32, "get_cursor_position", lambda: state["cursor"].pop(0))
    monkeypatch.setattr(island_module.win32, "is_primary_button_down", lambda: state["buttons"].pop(0))
    monkeypatch.setattr(island_module.time, "sleep", lambda seconds: None)
    return state


@pytest.fixture
def sleeping(screens):
    island = Island("KIRA", "index.html", "#000", always_on_top=True)
    island._hwnd, island._mode, island._running = 1, IslandMode.SLEEP, True
    island.events = []
    island.emit = lambda channel, payload: island.events.append((channel, payload))
    return island


def drag(island, start=(960, 20)):
    """Aperta o botão em `start` com a pílula no topo da tela 1; o mouse segue screens["cursor"]."""
    island._run_drag(island._animation_id, start, Rect(928, 10, 992, 40))


def test_monitor_at_finds_the_screen_or_the_nearest_one():
    assert monitor_at([PRIMARY, SECOND], 3000, 500) == SECOND
    assert monitor_at([PRIMARY, SECOND], 2100, 500) == PRIMARY  # no vão entre as telas: a mais perto
    assert monitor_at([], 0, 0) is None


def test_keep_inside_pushes_the_pill_back_into_the_screen():
    assert keep_inside(Rect(4790, -20, 4854, 10), SECOND.bounds) == Rect(4736, 0, 4800, 30)


def test_dragging_moves_the_pill_with_the_mouse_to_another_screen(sleeping, screens):
    screens["buttons"] = [True, True, True, False]
    screens["cursor"] = [(1500, 200), (2600, 400), (3000, 500)]

    drag(sleeping)

    assert screens["moves"][-1] == Rect(928 + 2040, 10 + 480, 992 + 2040, 40 + 480)  # mesmo deslocamento do mouse
    assert sleeping.events == [("island", {"drag_end": {"moved": True}})]


def test_a_click_without_moving_is_not_a_drag(sleeping, screens):
    screens["buttons"] = [True, True, False]
    screens["cursor"] = [(961, 21), (962, 20)]  # tremida de 2 px

    drag(sleeping)

    assert screens["moves"] == []
    assert sleeping.events == [("island", {"drag_end": {"moved": False}})]


def test_the_pill_never_leaves_the_screen(sleeping, screens):
    screens["buttons"] = [True, False]
    screens["cursor"] = [(4900, -100)]  # mouse além do canto da tela 2

    drag(sleeping)

    assert SECOND.bounds.contains(screens["moves"][-1].left, screens["moves"][-1].top)
    assert screens["moves"][-1].right <= SECOND.bounds.right


def test_waking_up_mid_drag_stops_the_drag(sleeping, screens):
    screens["buttons"] = [True, True, True, False]
    screens["cursor"] = [(1500, 200), (1600, 200), (1700, 200)]
    sleeping._animation_id += 1  # uma animação nova (ex.: lembrete acordou a KIRA) assumiu a janela

    sleeping._run_drag(sleeping._animation_id - 1, (960, 20), Rect(928, 10, 992, 40))

    assert screens["moves"] == [] and sleeping.events == []


def test_drag_only_starts_while_sleeping(sleeping, screens):
    sleeping._mode = IslandMode.COLLAPSED
    before = sleeping._animation_id

    sleeping.start_drag()

    assert sleeping._animation_id == before


def test_waking_on_another_screen_moves_the_island_there_and_remembers_it(sleeping, screens):
    remembered = []
    sleeping.set_display_listener(remembered.append)
    sleeping._animate_to = lambda rect: screens["moves"].append(("animar", rect))
    screens["rect"] = Rect(3000, 500, 3064, 530)  # a pílula foi arrastada para a tela 2

    sleeping.set_mode("collapsed")

    assert remembered == [SECOND.device]
    assert ("island", {"fullscreen_size": [2400, 1290]}) in sleeping.events
    _, target = screens["moves"][-1]
    assert target.top == 10 and (target.left + target.right) // 2 == (2400 + 4800) // 2  # topo e centro da tela 2


def test_waking_on_the_same_screen_changes_nothing(sleeping, screens):
    remembered = []
    sleeping.set_display_listener(remembered.append)
    sleeping._animate_to = lambda rect: None

    sleeping.set_mode("peek")

    assert remembered == [] and sleeping.events == []


def test_pressing_while_still_shrinking_drags_the_final_pill(sleeping, screens, monkeypatch):
    started = []
    monkeypatch.setattr(island_module.threading, "Thread", lambda target, args, daemon: type("T", (), {"start": lambda self: started.append(args)})())
    screens["rect"] = Rect(700, 10, 1300, 200)  # meio da animação: ainda maior que a pílula
    screens["cursor"] = [(960, 20)]

    sleeping.start_drag()

    _, _, start_rect = started[0]
    assert (start_rect.width, start_rect.height) == tuple(island_sizes()["sleep"])
