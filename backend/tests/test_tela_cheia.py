"""Tela cheia travando: a janela ficava no tamanho antigo (ex.: da expandida) com o conteúdo já em tela cheia.

Causa: o "sempre visível" era trocado pelo pywebview a partir de outra thread, ao mesmo tempo que a
animação movia a janela esperando a thread dela, e a janela congelava. Agora as duas coisas vão
direto no Windows sem esperar (SWP_ASYNCWINDOWPOS), e pedidos de modo fora de ordem são descartados.
"""

from unittest.mock import MagicMock

import pytest

from app.utils import win32
from app.window import island as island_module
from app.window.island import Island, IslandMode


@pytest.fixture
def island(monkeypatch):
    calls = []
    monkeypatch.setattr(island_module.win32, "set_topmost", lambda hwnd, on_top: calls.append(("topmost", on_top)))
    monkeypatch.setattr(island_module.win32, "set_rounded_corners", lambda hwnd, rounded: None)
    window = Island("KIRA", "index.html", "#000", always_on_top=True)
    window._hwnd = 123
    window._window = MagicMock()
    window._animate_to = lambda rect: calls.append(("animate", rect))
    window._target_rect = lambda mode: mode.value
    return window, calls


def test_fullscreen_turns_off_always_on_top_through_windows_not_pywebview(island):
    window, calls = island

    window.set_mode("fullscreen", 1)

    assert ("topmost", False) in calls
    assert calls[-1] == ("animate", "fullscreen")
    # nunca mexe no on_top do pywebview (era ele que travava a janela)
    assert "on_top" not in [c[0] for c in window._window.mock_calls if c[0]]


def test_leaving_fullscreen_turns_always_on_top_back_on(island):
    window, calls = island
    window.set_mode("fullscreen", 1)
    calls.clear()

    window.set_mode("panel", 2)

    assert calls == [("topmost", True), ("animate", "panel")]


def test_on_top_is_only_sent_when_it_changes(island):
    window, calls = island

    window.set_mode("peek", 1)
    window.set_mode("panel", 2)

    assert [c for c in calls if c[0] == "topmost"] == []


def test_late_mode_requests_are_ignored(island):
    """peek (1) chegando depois de fullscreen (2) não pode encolher a janela."""
    window, calls = island

    window.set_mode("fullscreen", 2)
    window.set_mode("peek", 1)

    assert window._mode == IslandMode.FULLSCREEN
    assert [c for c in calls if c[0] == "animate"] == [("animate", "fullscreen")]


def test_requests_without_sequence_still_work(island):
    window, calls = island

    window.set_mode("panel")
    window.set_mode("collapsed")

    assert window._mode == IslandMode.COLLAPSED


def test_always_on_top_setting_also_goes_through_windows(island):
    window, calls = island

    window.set_always_on_top(False)

    assert calls == [("topmost", False)]


def test_window_moves_never_wait_for_the_window_thread(monkeypatch):
    sent = []
    monkeypatch.setattr(win32.user32, "SetWindowPos", lambda *args: sent.append(args) or 1)

    win32.set_window_bounds(1, win32.Rect(0, 0, 100, 50))
    win32.set_topmost(1, True)
    win32.set_topmost(1, False)

    assert all(args[-1] & win32.SWP_ASYNCWINDOWPOS for args in sent)
    assert [args[1] for args in sent[1:]] == [win32.HWND_TOPMOST, win32.HWND_NOTOPMOST]


def test_api_passes_the_sequence(monkeypatch):
    from app.api import Api

    island = MagicMock()
    services = {name: MagicMock() for name in ("settings", "notes", "music", "now_playing", "files", "storage", "system", "startup", "assistant")}
    api = Api(island=island, **services)

    api.set_mode("fullscreen", 7)
    api.set_mode("peek", "x")  # lixo vira "sem número"

    assert island.set_mode.call_args_list[0].args == ("fullscreen", 7)
    assert island.set_mode.call_args_list[1].args == ("peek", None)
