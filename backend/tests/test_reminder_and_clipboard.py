from datetime import datetime, timedelta, timezone

import pytest

from app.services.clipboard_service import ClipboardService, looks_like_secret
from app.services.reminder_service import ReminderService, parse_when
from app.utils.json_store import JsonStore

TZ = timezone(timedelta(hours=-3))


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 2, 10, 0, tzinfo=TZ)

    def __call__(self):
        return self.now


@pytest.fixture
def reminders(tmp_path):
    clock = Clock()
    return ReminderService(JsonStore(tmp_path / "lembretes.json", list), clock=clock), clock


def test_timer_fires_when_due(reminders):
    service, clock = reminders
    created = service.create("café", in_minutes=10, kind="timer")
    assert service.check_due() == []
    clock.now += timedelta(minutes=10, seconds=1)
    fired = service.check_due()
    assert [r["id"] for r in fired] == [created["id"]] and fired[0]["late"] is False
    assert service.check_due() == []  # não dispara duas vezes


def test_snooze_dismiss_cancel(reminders):
    service, clock = reminders
    reminder = service.create("reunião", when=datetime(2026, 12, 2, 11, 0))
    clock.now = datetime(2026, 12, 2, 11, 0, 5, tzinfo=TZ)
    service.check_due()
    service.snooze(reminder["id"], 5)
    assert service.list_all()[0]["status"] == "pending"
    clock.now += timedelta(minutes=5, seconds=1)
    assert service.check_due()
    service.dismiss(reminder["id"])
    assert service.list_all() == []
    other = service.create("x", in_minutes=1)
    service.cancel(other["id"])
    assert service.list_all() == []


def test_rejects_past_and_empty(reminders):
    service, _ = reminders
    with pytest.raises(ValueError, match="já passou"):
        service.create("x", when=datetime(2026, 12, 1, 9, 0))
    with pytest.raises(ValueError):
        service.create("  ", in_minutes=5)
    with pytest.raises(ValueError):
        service.create("x")


def test_late_reminders_are_marked(reminders):
    service, clock = reminders
    service.create("antigo", in_minutes=1)
    clock.now += timedelta(hours=3)  # app ficou fechado
    assert service.check_due()[0]["late"] is True


def test_parse_when():
    assert parse_when("2026-12-03 09:30") == datetime(2026, 12, 3, 9, 30)
    with pytest.raises(ValueError):
        parse_when("amanhã cedo")


# ---- área de transferência (simulada: nunca toca na do PC) ----------------------------------


class FakeClipboard:
    def __init__(self):
        self.text, self.sequence, self.written = None, 0, None

    def copy(self, text):
        self.text, self.sequence = text, self.sequence + 1


def make_clipboard(enabled=True):
    fake = FakeClipboard()
    service = ClipboardService(lambda: fake.text, lambda t: setattr(fake, "written", t), lambda: fake.sequence, lambda: enabled)
    return service, fake


def test_history_keeps_recent_texts_and_skips_secrets():
    service, fake = make_clipboard()
    for text in ["primeiro", "primeiro", "S3nh@Forte!2026", "segundo"]:
        fake.copy(text)
        service.poll_once()
    assert [item["text"] for item in service.history()] == ["segundo", "primeiro"]
    assert service.current() == "segundo"


def test_history_disabled_and_write():
    service, fake = make_clipboard(enabled=False)
    fake.copy("algo")
    service.poll_once()
    assert service.history() == []
    service.write("resultado")
    assert fake.written == "resultado"


def test_secret_heuristic():
    assert looks_like_secret("Abc123!@#xyz")
    assert not looks_like_secret("uma frase normal com espaços")
    assert not looks_like_secret("https://example.com/a")
