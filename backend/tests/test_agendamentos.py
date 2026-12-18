"""Agendamentos: lembretes que se repetem, rotinas no horário, execuções perdidas, heartbeat e rodadas da KIRA.

Relógio simulado e pastas temporárias do projeto; o Claude é sempre um processo falso.
"""

import json
import threading
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app.services.chat_service import AutoTurn, is_nothing_reply
from app.services.memory_service import MemoryService, normalize_agenda
from app.services.reminder_service import ReminderService, describe_repeat, next_occurrence, normalize_repeat
from app.services.scheduler_service import (
    SchedulerService,
    build_day_context,
    in_clock_window,
    last_occurrence,
)
from app.services.scheduler_service import next_occurrence as next_routine_run
from app.services.settings_service import SettingsService
from app.services.tools.productivity_tools import repeat_from_args
from app.utils.json_store import JsonStore

from tests.test_chat_service import FakeProcess, Harness, stream

BRT = timezone(timedelta(hours=-3))


def at(text: str) -> datetime:
    """'2026-12-18 08:00' (sexta-feira) no fuso de Brasília."""
    return datetime.fromisoformat(text).replace(tzinfo=BRT)


class Clock:
    def __init__(self, start: str) -> None:
        self.now = at(start)

    def __call__(self) -> datetime:
        return self.now

    def go(self, text: str) -> None:
        self.now = at(text)


# ---- repetição dos lembretes ---------------------------------------------------------------


def test_daily_goes_to_the_next_day_same_time():
    assert next_occurrence(at("2026-12-18 09:00"), {"every": "day"}, after=at("2026-12-18 09:00")) == at("2026-12-19 09:00")


def test_weekdays_skip_the_weekend():
    friday = at("2026-12-18 09:00")
    assert next_occurrence(friday, {"every": "week", "days": [1, 2, 3, 4, 5]}, after=friday) == at("2026-12-21 09:00")


def test_monthly_on_day_31_uses_the_last_day_of_short_months():
    jan31 = at("2027-01-31 10:00")

    feb = next_occurrence(jan31, {"every": "month"}, after=jan31, anchor_day=31)
    march = next_occurrence(feb, {"every": "month"}, after=feb, anchor_day=31)

    assert feb == at("2027-02-28 10:00")
    assert march == at("2027-03-31 10:00")  # volta ao dia 31, não fica preso no 28


def test_after_days_off_the_next_one_is_in_the_future():
    due = at("2026-12-10 09:00")
    assert next_occurrence(due, {"every": "day"}, after=at("2026-12-18 12:00")) == at("2026-12-19 09:00")


@pytest.mark.parametrize("repeat", [{"every": "year"}, {"every": "week", "days": []}, {"every": "week", "days": [9]}, "todo dia"])
def test_invalid_repeat_is_refused(repeat):
    with pytest.raises(ValueError):
        normalize_repeat(repeat)


def test_repeat_labels():
    assert describe_repeat({"every": "week", "days": [1, 2, 3, 4, 5]}) == "dias úteis"
    assert describe_repeat({"every": "week", "days": [1, 3]}) == "seg, qua"
    assert describe_repeat({"every": "day"}) == "todo dia"
    assert describe_repeat(None) == ""


@pytest.fixture
def reminders(tmp_path):
    clock = Clock("2026-12-18 08:00")  # sexta
    return ReminderService(JsonStore(tmp_path / "lembretes.json", list), clock=clock), clock


def test_recurring_reminder_fires_and_schedules_the_next(reminders):
    service, clock = reminders
    service.create("Beber água", when=at("2026-12-18 09:00"), repeat={"every": "week", "days": [1, 2, 3, 4, 5]})

    clock.go("2026-12-18 09:00:30")
    fired = service.check_due()

    assert [r["text"] for r in fired] == ["Beber água"]
    assert "repeat" not in fired[0]  # adiar o aviso não duplica a série
    pending = [r for r in service.list_all() if r["status"] == "pending"]
    assert len(pending) == 1
    assert pending[0]["due"].startswith("2026-12-21T09:00")  # segunda
    assert pending[0]["repeat_label"] == "dias úteis"


def test_weekly_reminder_created_on_another_day_starts_on_the_right_day(reminders):
    service, _ = reminders

    reminder = service.create("Reunião", when=at("2026-12-18 15:00"), repeat={"every": "week", "days": [1]})

    assert reminder["due"].startswith("2026-12-21T15:00")


def test_pc_off_for_days_fires_once_without_piling_up(reminders):
    service, clock = reminders
    service.create("Remédio", when=at("2026-12-18 09:00"), repeat={"every": "day"})

    clock.go("2026-12-25 10:00")  # uma semana depois
    fired = service.check_due()

    assert len(fired) == 1 and fired[0]["late"] is True
    pending = [r for r in service.list_all() if r["status"] == "pending"]
    assert [r["due"][:16] for r in pending] == ["2026-12-26T09:00"]
    assert service.check_due() == []


def test_cancelling_the_pending_one_stops_the_series(reminders):
    service, clock = reminders
    reminder = service.create("Treino", when=at("2026-12-18 19:00"), repeat={"every": "day"})

    service.cancel(reminder["id"])
    clock.go("2026-12-20 20:00")

    assert service.check_due() == []


def test_snooze_accepts_custom_minutes_with_a_limit(reminders):
    service, clock = reminders
    reminder = service.create("Ligar", when=at("2026-12-18 08:30"))

    snoozed = service.snooze(reminder["id"], 15)
    assert snoozed["due"].startswith("2026-12-18T08:15")
    assert service.snooze(reminder["id"], 10**6)["due"].startswith("2026-12-19T08:00")  # no máximo 1 dia


def test_tool_repeat_argument():
    friday = at("2026-12-18 09:00")
    assert repeat_from_args({"repetir": "dias_uteis"}, friday) == {"every": "week", "days": [1, 2, 3, 4, 5]}
    assert repeat_from_args({"repetir": "semanal"}, friday) == {"every": "week", "days": [5]}
    assert repeat_from_args({"repetir": "semanal", "dias_semana": [2, 4]}, friday) == {"every": "week", "days": [2, 4]}
    assert repeat_from_args({"repetir": "mensal"}, friday) == {"every": "month"}
    assert repeat_from_args({}, friday) is None
    with pytest.raises(ValueError):
        repeat_from_args({"repetir": "anual"}, friday)


def test_broken_repeat_in_the_file_fires_once(tmp_path):
    store = JsonStore(tmp_path / "lembretes.json", list)
    store.write([{"id": "x1", "text": "Velho", "kind": "lembrete", "due": "2026-12-18T07:00:00-03:00",
                  "created_at": "2026-12-17T07:00:00-03:00", "status": "pending", "repeat": {"every": "ano"}}])
    service = ReminderService(store, clock=Clock("2026-12-18 08:00"))

    assert [r["id"] for r in service.check_due()] == ["x1"]
    assert [r for r in service.list_all() if r["status"] == "pending"] == []


# ---- horário das rotinas -------------------------------------------------------------------


def test_agenda_validation():
    assert normalize_agenda({"hora": "08:00"}) == {"hora": "08:00", "dias": [1, 2, 3, 4, 5, 6, 7], "ativa": True}
    assert normalize_agenda({"hora": "8:00"}) is None
    assert normalize_agenda({"hora": "08:00", "dias": []}) is None
    assert normalize_agenda({"hora": "22:30", "dias": [7, 1, 1], "ativa": False}) == {"hora": "22:30", "dias": [1, 7], "ativa": False}
    assert normalize_agenda(None) is None


def test_last_and_next_occurrence():
    weekdays = {"hora": "08:00", "dias": [1, 2, 3, 4, 5], "ativa": True}
    saturday = at("2026-12-19 10:00")

    assert last_occurrence(weekdays, saturday) == at("2026-12-18 08:00")
    assert next_routine_run(weekdays, saturday) == at("2026-12-21 08:00")


def test_clock_window_crosses_midnight():
    assert in_clock_window("23:00", "07:00", at("2026-12-18 02:00"))
    assert not in_clock_window("23:00", "07:00", at("2026-12-18 12:00"))
    assert in_clock_window("13:00", "14:00", at("2026-12-18 13:30"))


def test_day_context_lists_todays_conversations_and_actions():
    text = build_day_context(
        [{"title": "Viagem para Lisboa", "updated_at": "2026-12-18T10:00:00-03:00"},
         {"title": "Ontem", "updated_at": "2026-12-17T10:00:00-03:00"}],
        [{"at": "2026-12-18T11:00:00-03:00", "status": "done", "label": "Abrindo Spotify"},
         {"at": "2026-12-18T11:05:00-03:00", "status": "done", "label": "Abrindo Spotify"},
         {"at": "2026-12-18T11:06:00-03:00", "status": "denied", "label": "Desligando o PC"}],
        "2026-12-18",
    )

    assert "Conversas de hoje (1): Viagem para Lisboa" in text
    assert "Ações da KIRA no PC hoje (2): Abrindo Spotify" in text
    assert "Desligando" not in text and "Ontem" not in text
    assert build_day_context([], [], "2026-12-18") == ""


# ---- o agendador ---------------------------------------------------------------------------


class Env:
    def __init__(self, tmp_path, start="2026-12-18 07:00"):
        self.clock = Clock(start)
        self.memory = MemoryService(tmp_path / "memoria")
        self.memory.ensure_initialized()
        self.settings = SettingsService(JsonStore(tmp_path / "settings.json", dict), default_music_folder="")
        self.store = JsonStore(tmp_path / "agendamentos.json", dict)
        self.turns: list[tuple[AutoTurn, bool]] = []
        self.accept = True
        self.scheduler = self._new()

    def _new(self):
        return SchedulerService(self.memory, self.settings, self.store, run=self._run, day_context=lambda: "- Conversas de hoje (1): Teste",
                                clock=self.clock)

    def _run(self, turn, wait):
        self.turns.append((turn, wait))
        return self.accept

    def reopen(self):
        """Fecha e abre a KIRA (agendador novo, mesmo arquivo de estado)."""
        self.scheduler = self._new()

    def schedule(self, name, hour, days=None, active=True):
        agenda = {"hora": hour, "ativa": active, **({"dias": days} if days else {})}
        self.memory.set_routine_schedule(name, agenda)


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


def test_night_summary_runs_at_22h_once(env):
    env.scheduler.tick()  # 07:00: vê o horário pela primeira vez
    env.clock.go("2026-12-18 21:59")
    assert env.scheduler.tick() == []

    env.clock.go("2026-12-18 22:00:10")
    assert env.scheduler.tick() == ["Resumo da noite"]
    env.clock.go("2026-12-18 22:05")
    assert env.scheduler.tick() == []

    turn, wait = env.turns[0]
    assert turn.label == "Rotina: Resumo da noite" and turn.origin == "schedule" and not turn.quiet and wait
    assert "Resumo da noite" in turn.prompt and "Contexto de hoje" in turn.prompt


def test_a_new_schedule_does_not_run_what_already_passed(env):
    env.clock.go("2026-12-18 10:00")
    env.schedule("Bom dia", "08:00")

    assert env.scheduler.tick() == []
    env.clock.go("2026-12-19 08:00:05")
    assert env.scheduler.tick() == ["Bom dia"]


def test_changing_the_time_restarts_the_count(env):
    env.schedule("Bom dia", "08:00")
    env.scheduler.tick()
    env.clock.go("2026-12-18 10:00")
    env.schedule("Bom dia", "09:00")  # já passou das 9h: não roda agora

    assert env.scheduler.tick() == []


def test_missed_while_off_runs_once_within_the_window(env):
    env.schedule("Bom dia", "08:00")
    env.scheduler.tick()  # 07:00

    env.clock.go("2026-12-18 09:30")  # PC desligado às 8h; abriu 1h30 depois (janela padrão: 2h)
    env.reopen()

    assert env.scheduler.tick() == ["Bom dia"]
    assert "o PC estava desligado" in env.turns[0][0].prompt
    assert env.scheduler.tick() == []


def test_missed_beyond_the_window_does_not_run(env):
    env.schedule("Bom dia", "08:00")
    env.scheduler.tick()

    env.clock.go("2026-12-18 11:00")  # 3h depois
    env.reopen()

    assert env.scheduler.tick() == []
    env.clock.go("2026-12-19 08:00:20")
    assert env.scheduler.tick() == ["Bom dia"]  # no dia seguinte, normal


def test_days_off_run_only_the_latest_once(env):
    env.schedule("Bom dia", "08:00")
    env.scheduler.tick()
    env.settings.update({"schedule": {"catchup_hours": 24}})

    env.clock.go("2026-12-25 09:00")  # uma semana desligado
    env.reopen()

    started = env.scheduler.tick()
    assert sorted(started) == ["Bom dia", "Resumo da noite"]  # o das 22h de ontem também está na janela de 24h
    assert [turn.label for turn, _ in env.turns].count("Rotina: Bom dia") == 1  # uma vez só, não 7


def test_weekday_only_schedule_skips_the_weekend(env):
    env.schedule("Bom dia", "08:00", days=[1, 2, 3, 4, 5])
    env.scheduler.tick()

    env.clock.go("2026-12-19 08:00:10")  # sábado
    assert env.scheduler.tick() == []
    env.clock.go("2026-12-21 08:00:10")  # segunda
    assert env.scheduler.tick() == ["Bom dia"]


def test_inactive_routines_master_switch_and_memory_off(env):
    env.schedule("Bom dia", "08:00", active=False)
    env.scheduler.tick()
    env.clock.go("2026-12-18 08:00:10")
    assert env.scheduler.tick() == []

    env.schedule("Bom dia", "08:00", active=True)
    env.settings.update({"schedule": {"enabled": False}})
    env.scheduler.tick()
    env.clock.go("2026-12-19 08:00:10")
    assert env.scheduler.tick() == []

    env.settings.update({"schedule": {"enabled": True}, "ai": {"memory_enabled": False}})
    env.clock.go("2026-12-20 08:00:10")
    assert env.scheduler.tick() == []


def test_without_claude_the_time_is_still_marked_as_handled(env):
    env.schedule("Bom dia", "08:00")
    env.scheduler.tick()
    env.accept = False

    env.clock.go("2026-12-18 08:00:10")
    assert env.scheduler.tick() == []
    env.accept = True
    env.clock.go("2026-12-18 08:01")
    assert env.scheduler.tick() == []  # não tenta de novo a cada volta


def test_heartbeat_is_off_by_default(env):
    env.clock.go("2026-12-18 15:00")
    env.scheduler.tick()
    env.clock.go("2026-12-18 18:00")

    assert "heartbeat" not in env.scheduler.tick()


def test_heartbeat_runs_quietly_every_interval(env):
    env.settings.update({"schedule": {"heartbeat_enabled": True, "heartbeat_minutes": 30}})
    env.clock.go("2026-12-18 10:00")
    assert env.scheduler.tick() == []  # primeira: depois de um intervalo

    env.clock.go("2026-12-18 10:29")
    assert env.scheduler.tick() == []
    env.clock.go("2026-12-18 10:30")
    assert env.scheduler.tick() == ["heartbeat"]

    turn, wait = env.turns[-1]
    assert turn.quiet and turn.origin == "heartbeat" and not wait
    assert "dados/heartbeat.md" in turn.prompt and "NADA" in turn.prompt


def test_heartbeat_retries_when_kira_is_busy(env):
    env.settings.update({"schedule": {"heartbeat_enabled": True, "heartbeat_minutes": 15}})
    env.clock.go("2026-12-18 10:00")
    env.scheduler.tick()
    env.accept = False
    env.clock.go("2026-12-18 10:15")
    assert env.scheduler.tick() == []

    env.accept = True
    env.clock.go("2026-12-18 10:15:20")
    assert env.scheduler.tick() == ["heartbeat"]


def test_heartbeat_sleeps_in_the_sleep_schedule(env):
    env.settings.update({"schedule": {"heartbeat_enabled": True, "heartbeat_minutes": 15},
                         "sleep": {"schedule_enabled": True, "start": "23:00", "end": "07:00"}})
    env.clock.go("2026-12-18 23:30")
    env.scheduler.tick()
    env.clock.go("2026-12-19 01:00")

    assert env.scheduler.tick() == []


def test_heartbeat_checklist_exists():
    from app.services.memory_service import TEMPLATES

    assert "dados/heartbeat.md" in TEMPLATES


def test_default_routine_is_added_once_for_old_users(env):
    env.memory.write("dados/rotinas.json", json.dumps({"rotinas": [{"nome": "Minha", "passos": []}]}))

    env.scheduler.add_default_routines()
    assert [r["nome"] for r in env.memory.routines()] == ["Minha", "Resumo da noite", "Organizar memória"]

    env.memory.write("dados/rotinas.json", json.dumps({"rotinas": [{"nome": "Minha", "passos": []}]}))  # apagou
    env.reopen()
    env.scheduler.add_default_routines()
    assert [r["nome"] for r in env.memory.routines()] == ["Minha"]  # não volta


def test_next_runs_for_the_screen(env):
    env.schedule("Bom dia", "08:00", days=[1, 2, 3, 4, 5])
    env.clock.go("2026-12-18 09:00")

    runs = env.scheduler.next_runs()

    assert runs["Bom dia"] == "2026-12-21T08:00-03:00"
    assert runs["Resumo da noite"] == "2026-12-18T22:00-03:00"


def test_set_routine_schedule_keeps_the_rest_of_the_file(env):
    env.schedule("Modo foco", "14:00", days=[1, 3])

    data = json.loads(env.memory.read("dados/rotinas.json")["content"])
    focus = next(r for r in data["rotinas"] if r["nome"] == "Modo foco")
    assert focus["agenda"] == {"hora": "14:00", "dias": [1, 3], "ativa": True}
    assert len(focus["passos"]) == 3 and focus["gatilhos"]

    env.memory.set_routine_schedule("Modo foco", None)
    assert next(r for r in env.memory.routines() if r["nome"] == "Modo foco")["agenda"] is None
    with pytest.raises(ValueError):
        env.memory.set_routine_schedule("Não existe", {"hora": "08:00"})
    with pytest.raises(ValueError):
        env.memory.set_routine_schedule("Modo foco", {"hora": "25:00"})


# ---- rodadas iniciadas pela KIRA -----------------------------------------------------------


def _harness(tmp_path, processes):
    harness = Harness(tmp_path, processes)
    harness.done_count = 0
    original = harness._on_event

    def on_event(event):
        if event["type"] == "done":
            harness.done_count += 1
        original(event)

    harness.service.set_listener(on_event)
    return harness


def test_scheduled_routine_appears_in_the_conversation(tmp_path):
    harness = _harness(tmp_path, [FakeProcess(stream(["Bom dia! Hoje é sexta."]))])

    assert harness.service.run_automatic(AutoTurn(prompt="[Rotina agendada...]", label="Rotina: Bom dia"))
    assert harness.done.wait(5)

    messages = harness.service.state()["messages"]
    assert [(m["role"], m["content"]) for m in messages] == [("user", "Rotina: Bom dia"), ("assistant", "Bom dia! Hoje é sexta.")]
    assert messages[0]["origin"] == "schedule" and messages[1]["origin"] == "schedule"
    start = next(e for e in harness.events if e["type"] == "turn_start")
    assert start["user"]["content"] == "Rotina: Bom dia"
    assert harness.calls[0]["arguments"]  # rodou o Claude com o prompt da rotina


def test_routine_waits_in_line_while_kira_is_replying(tmp_path):
    gate = threading.Event()

    class SlowProcess(FakeProcess):
        def __init__(self):
            super().__init__(stream(["resposta do usuário"]))
            lines = self.stdout

            def slow():
                gate.wait(5)
                yield from lines

            self.stdout = slow()

    harness = _harness(tmp_path, [SlowProcess(), FakeProcess(stream(["rotina feita"]))])
    harness.service.send("pergunta do usuário")

    assert harness.service.run_automatic(AutoTurn(prompt="p", label="Rotina: Bom dia"))
    assert not harness.service.run_automatic(AutoTurn(prompt="p", label="Rotina: Bom dia"))  # já está na fila
    assert harness.service._queue[0].label == "Rotina: Bom dia"
    gate.set()

    for _ in range(100):
        if harness.done_count >= 2:
            break
        threading.Event().wait(0.05)
    contents = [m["content"] for m in harness.service.state()["messages"]]
    assert contents == ["pergunta do usuário", "resposta do usuário", "Rotina: Bom dia", "rotina feita"]


def test_heartbeat_with_nothing_to_say_leaves_no_trace(tmp_path):
    harness = _harness(tmp_path, [FakeProcess(stream(["<p>NADA</p>"]))])

    harness.service.run_automatic(AutoTurn(prompt="p", label="Verificação periódica", origin="heartbeat", quiet=True), wait=False)
    assert harness.done.wait(5)

    assert harness.service.state()["messages"] == []
    assert not [e for e in harness.events if e["type"] in ("delta", "turn_start")]
    assert harness.events[-1]["type"] == "done" and harness.events[-1]["discarded"] is True


def test_heartbeat_with_news_shows_up_with_its_label(tmp_path):
    harness = _harness(tmp_path, [FakeProcess(stream(["Reunião em 30 minutos!"]))])

    harness.service.run_automatic(AutoTurn(prompt="p", label="Verificação periódica", origin="heartbeat", quiet=True), wait=False)
    assert harness.done.wait(5)

    messages = harness.service.state()["messages"]
    assert [m["content"] for m in messages] == ["Verificação periódica", "Reunião em 30 minutos!"]
    done = harness.events[-1]
    assert done["user"]["origin"] == "heartbeat" and "discarded" not in done


def test_quiet_turn_is_refused_when_busy(tmp_path):
    harness = _harness(tmp_path, [])
    harness.service._live = {"content": ""}  # respondendo

    assert not harness.service.run_automatic(AutoTurn(prompt="p", label="x", quiet=True), wait=False)


def test_stop_clears_the_queue(tmp_path):
    harness = _harness(tmp_path, [])
    harness.service._live = {"content": ""}
    harness.service.run_automatic(AutoTurn(prompt="p", label="Rotina: A"))

    harness.service.stop()

    assert harness.service._queue == []


def test_automatic_turn_without_claude_code(tmp_path):
    harness = _harness(tmp_path, [])
    harness.service._find_executable = lambda: None

    assert harness.service.run_automatic(AutoTurn(prompt="p", label="x")) is False


@pytest.mark.parametrize("text,expected", [("NADA", True), ("<p>Nada.</p>", True), (" nada ", True), ("Nada de novo, mas...", False), ("", False)])
def test_nothing_reply(text, expected):
    assert is_nothing_reply(text) is expected


# ---- pela API --------------------------------------------------------------------------------


def test_api_routines_include_schedule_and_next_run(env):
    from app.api import Api

    assistant = MagicMock()
    assistant.scheduler = env.scheduler
    assistant.memory = env.memory
    services = {name: MagicMock() for name in ("island", "notes", "music", "now_playing", "files", "storage", "system", "startup")}
    api = Api(settings=env.settings, assistant=assistant, **services)
    api._memory = env.memory

    response = api.routine_schedule("Bom dia", {"hora": "08:00", "dias": [1, 2, 3, 4, 5]})

    assert response["ok"]
    good_morning = next(r for r in response["data"] if r["nome"] == "Bom dia")
    assert good_morning["agenda"]["hora"] == "08:00" and good_morning["proxima"].startswith("2026-12-18T08:00")
    assert not api.routine_schedule("Bom dia", {"hora": "99:00"})["ok"]
