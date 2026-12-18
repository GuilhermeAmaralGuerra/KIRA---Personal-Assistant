"""Ícone na bandeja e notificações do Windows. Tudo simulado: nenhum ícone ou notificação de verdade."""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app.services.notification_service import NotificationService, plain_text
from app.services.reminder_service import ReminderService
from app.services.settings_service import SettingsService
from app.services.tray_service import TrayService
from app.utils import win32
from app.utils.json_store import JsonStore
from app.utils.toast import build_toast_xml

BRT = timezone(timedelta(hours=-3))


class FakeToaster:
    def __init__(self):
        self.shown, self.hidden = [], []

    def show(self, title, body, buttons, tag="", reminder=False):
        self.shown.append({"title": title, "body": body, "buttons": buttons, "tag": tag, "reminder": reminder})

    def hide(self, tag):
        self.hidden.append(tag)


class Env:
    def __init__(self, tmp_path):
        self.settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="")
        self.clock = lambda: datetime(2026, 12, 18, 9, 0, tzinfo=BRT)
        self.reminders = ReminderService(JsonStore(tmp_path / "lembretes.json", list), clock=self.clock)
        self.events = []
        self.front = MagicMock()
        self.state = win32.QUNS_ACCEPTS_NOTIFICATIONS
        self.hidden = False
        self.toaster = FakeToaster()
        self.service = NotificationService(
            self.settings, self.reminders, emit_ui=lambda channel, payload: self.events.append((channel, payload)),
            bring_to_front=self.front, island_hidden=lambda: self.hidden, user_state=lambda: self.state,
        )
        self.service.set_toaster(self.toaster)

    def fired(self, text="Reunião"):
        reminder = self.reminders.create(text, when=datetime(2026, 12, 18, 9, 0, 3, tzinfo=BRT))
        reminder["late"] = False
        return reminder


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


# ---- quando usar a notificação do Windows --------------------------------------------------


def test_auto_mode_stays_quiet_when_the_pill_is_visible(env):
    assert env.service.reminder(env.fired()) is False
    assert env.toaster.shown == []


@pytest.mark.parametrize("state", [win32.QUNS_BUSY, win32.QUNS_RUNNING_D3D_FULL_SCREEN, win32.QUNS_PRESENTATION_MODE])
def test_auto_mode_notifies_during_fullscreen_apps_and_games(env, state):
    env.state = state

    assert env.service.reminder(env.fired("Tomar remédio")) is True
    toast = env.toaster.shown[0]
    assert toast["body"] == "Tomar remédio" and toast["reminder"] is True
    assert [label for label, _ in toast["buttons"]] == ["Adiar 5 min", "Concluir", "Abrir"]


def test_auto_mode_notifies_when_the_island_is_hidden(env):
    env.hidden = True

    assert env.service.reminder(env.fired()) is True


def test_always_and_never_modes(env):
    env.settings.update({"notifications": {"windows": "always"}})
    assert env.service.reminder(env.fired()) is True

    env.settings.update({"notifications": {"windows": "never"}})
    env.state = win32.QUNS_RUNNING_D3D_FULL_SCREEN
    assert env.service.reminder(env.fired()) is False


def test_invalid_mode_falls_back_to_auto(env):
    assert env.settings.update({"notifications": {"windows": "às vezes"}})["notifications"]["windows"] == "auto"


def test_without_windows_notifications_nothing_breaks(env):
    env.service.set_toaster(None)
    env.state = win32.QUNS_BUSY

    assert env.service.reminder(env.fired()) is False
    assert env.service.available is False
    with pytest.raises(ValueError):
        env.service.test()


def test_a_failing_toast_does_not_break_the_reminder(env):
    env.toaster.show = MagicMock(side_effect=OSError("WinRT"))
    env.state = win32.QUNS_BUSY

    assert env.service.reminder(env.fired()) is True  # a pílula já avisou; só registra o erro


def test_late_and_timer_titles(env):
    env.settings.update({"notifications": {"windows": "always"}})
    reminder = env.fired()
    reminder.update(kind="timer", late=True)

    env.service.reminder(reminder)

    assert env.toaster.shown[0]["title"] == "KIRA · Timer (atrasado)"


# ---- botões da notificação -----------------------------------------------------------------


def test_snooze_button_snoozes_and_tells_the_island(env):
    reminder = env.fired()

    env.service.on_activate(f"snooze:{reminder['id']}")

    saved = next(r for r in env.reminders.list_all() if r["id"] == reminder["id"])
    assert saved["due"].startswith("2026-12-18T09:05")
    assert ("notify", {"kind": "reminder_resolved", "id": reminder["id"], "action": "snooze"}) in env.events


def test_done_button_finishes_the_reminder(env):
    reminder = env.fired()

    env.service.on_activate(f"done:{reminder['id']}")

    assert reminder["id"] not in [r["id"] for r in env.reminders.list_all()]
    assert ("notify", {"kind": "reminder_resolved", "id": reminder["id"], "action": "done"}) in env.events


def test_open_button_brings_the_island_and_can_open_a_menu(env):
    env.service.on_activate("open")
    env.service.on_activate("open:chat")

    assert env.front.call_count == 2
    assert ("command", {"action": "open", "menu": None}) in env.events
    assert ("command", {"action": "open", "menu": "chat"}) in env.events


def test_resolving_in_the_island_removes_the_toast(env):
    env.service.resolved("abc123")

    assert env.toaster.hidden == ["abc123"]


# ---- respostas que a KIRA começou sozinha ---------------------------------------------------


def test_routine_reply_becomes_plain_text(env):
    env.state = win32.QUNS_BUSY

    env.service.kira_said({"content": "<div class='kira-callout'><p><strong>Boleto</strong> vence hoje &amp; amanhã</p></div>"}, "Rotina: Resumo")

    toast = env.toaster.shown[0]
    assert toast["title"] == "KIRA · Rotina: Resumo"
    assert toast["body"] == "Boleto vence hoje & amanhã"
    assert toast["buttons"] == [("Abrir", "open:chat")]


def test_plain_text_is_short():
    assert len(plain_text("<p>" + "a" * 1000 + "</p>")) == 240
    assert plain_text("<ul><li>um</li><li>dois</li></ul>") == "um dois"


def test_test_button_shows_even_in_auto_mode(env):
    env.service.test()

    assert env.toaster.shown[0]["title"] == "KIRA"


# ---- XML da notificação --------------------------------------------------------------------


def test_toast_xml_escapes_text_from_the_user_and_claude():
    text = build_toast_xml('Lembrete <b>"x"</b>', "pão & café <script>", [("Adiar 5 min", 'snooze:a"b')], reminder=True)

    assert "<script>" not in text and "&lt;script&gt;" in text
    assert "pão &amp; café" in text
    import xml.dom.minidom

    action = xml.dom.minidom.parseString(text).getElementsByTagName("action")[0]
    assert action.getAttribute("arguments") == 'snooze:a"b'  # aspas não quebram o XML
    assert 'scenario="reminder"' in text


def test_toast_xml_is_valid():
    import xml.dom.minidom

    xml.dom.minidom.parseString(build_toast_xml("t", "b", [("A", "open"), ("B", "done:1")]))
    xml.dom.minidom.parseString(build_toast_xml("t", "b", []))


# ---- bandeja -------------------------------------------------------------------------------


class FakeIcon:
    def __init__(self, name, image, title, menu):
        self.name, self.title, self.menu = name, title, menu
        self.running = True  # roda numa thread; o falso só marca

    def run(self):
        self.ran_in_daemon = __import__("threading").current_thread().daemon

    def stop(self):
        self.running = False


class FakeMenuItem:
    def __init__(self, text, action, default=False):
        self.text, self.action, self.default = text, action, default


class FakeMenu:
    SEPARATOR = "---"

    def __init__(self, *items):
        self.items = items


class FakePystray:
    Icon = FakeIcon
    MenuItem = FakeMenuItem
    Menu = FakeMenu


@pytest.fixture
def tray():
    from app import config

    calls = []
    actions = {name: (lambda name=name: calls.append(name)) for name in ("open", "sleep", "wake", "settings", "quit")}
    service = TrayService(config.ICON_FILE, "KIRA", actions, factory=FakePystray)
    return service, calls


def test_tray_menu_has_the_actions(tray):
    service, calls = tray
    assert service.start() and service.running
    for _ in range(50):
        if hasattr(service._icon, "ran_in_daemon"):
            break
        __import__("time").sleep(0.01)
    assert service._icon.ran_in_daemon is True  # nunca segura o processo aberto

    items = [item for item in service._icon.menu.items if item != FakeMenu.SEPARATOR]
    assert [item.text for item in items] == ["Abrir a KIRA", "Dormir", "Acordar", "Configurações", "Sair"]
    assert items[0].default is True  # clique no ícone abre a KIRA
    for item in items:
        item.action(None, item)
    assert calls == ["open", "sleep", "wake", "settings", "quit"]


def test_tray_can_be_turned_off_and_on(tray):
    service, _ = tray
    service.start()

    assert service.set_enabled(False) is False and not service.running
    assert service.set_enabled(True) is True and service.running
    service.stop()


def test_tray_failure_does_not_stop_the_app(tray, tmp_path):
    service = TrayService(tmp_path / "nao-existe.ico", "KIRA", {}, factory=FakePystray)

    assert service.start() is False and not service.running


def test_error_in_a_tray_action_is_contained(tray):
    from app import config

    service = TrayService(config.ICON_FILE, "KIRA", {"open": MagicMock(side_effect=RuntimeError("x"))}, factory=FakePystray)

    service._wrap("open")()  # não levanta


# ---- pela API ------------------------------------------------------------------------------


def test_api_turning_off_the_tray_in_settings(env):
    from app.api import Api

    assistant = MagicMock()
    services = {name: MagicMock() for name in ("island", "notes", "music", "now_playing", "files", "storage", "system")}
    startup = MagicMock(is_supported=False)
    startup.is_enabled.return_value = False
    api = Api(settings=env.settings, startup=startup, assistant=assistant, **services)

    assert api.update_settings({"notifications": {"tray": False}})["ok"]
    assistant.tray.set_enabled.assert_called_once_with(False)


def test_api_resolving_a_reminder_clears_its_toast(env):
    from app.api import Api

    assistant = MagicMock()
    assistant.reminders = env.reminders
    services = {name: MagicMock() for name in ("island", "notes", "music", "now_playing", "files", "storage", "system", "startup")}
    api = Api(settings=env.settings, assistant=assistant, **services)
    reminder = env.fired()

    assert api.reminder_snooze(reminder["id"], 15)["ok"]
    assistant.notifications.resolved.assert_called_once_with(reminder["id"])


def test_real_window_helpers_answer_without_errors():
    assert isinstance(win32.user_notification_state(), int)
    assert win32.is_window_hidden(0) is True
