"""Lembretes e timers, salvos em data/lembretes.json.

Uma thread confere a cada segundo o que venceu e avisa a interface (a pílula da KIRA
"brota" com o lembrete). Lembretes que venceram com o app fechado disparam ao abrir.
"""

import calendar
import logging
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from app.utils.json_store import JsonStore

logger = logging.getLogger(__name__)

MAX_TEXT = 300
MAX_AHEAD = timedelta(days=366)
KEEP_FINISHED = 50
CHECK_SECONDS = 1.0
MAX_SNOOZE_MINUTES = 24 * 60

Notify = Callable[[dict[str, Any]], None]


class ReminderService:
    def __init__(self, store: JsonStore, clock: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self._store = store
        self._clock = clock
        self._lock = threading.Lock()
        self._notify: Notify | None = None
        self._stop = threading.Event()

    def set_notifier(self, notify: Notify) -> None:
        self._notify = notify

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    # ---- operações -----------------------------------------------------------------------

    def create(
        self,
        text: str,
        when: datetime | None = None,
        in_minutes: float | None = None,
        kind: str = "lembrete",
        repeat: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        repeat = normalize_repeat(repeat)
        text = (text or "").strip()[:MAX_TEXT]
        if not text:
            raise ValueError("Diga do que devo lembrar.")
        now = self._clock()
        if in_minutes is not None:
            if in_minutes <= 0:
                raise ValueError("O tempo precisa ser maior que zero.")
            due = now + timedelta(minutes=in_minutes)
        elif when is not None:
            due = when if when.tzinfo else when.replace(tzinfo=now.tzinfo)
        else:
            raise ValueError("Diga quando (data e hora) ou daqui a quantos minutos.")
        if due <= now - timedelta(seconds=5):
            raise ValueError("Esse horário já passou.")
        if due - now > MAX_AHEAD:
            raise ValueError("Só consigo agendar até 1 ano para frente.")
        if repeat and repeat["every"] == "week" and due.isoweekday() not in repeat["days"]:
            # "toda segunda" criado numa quarta: a primeira vez é a próxima segunda nesse horário.
            due = next_occurrence(due - timedelta(days=1), repeat, after=max(now, due - timedelta(days=1)))
        reminder = {
            "id": uuid.uuid4().hex[:10],
            "text": text,
            "kind": kind if kind in ("lembrete", "timer") else "lembrete",
            "due": due.isoformat(timespec="seconds"),
            "created_at": now.isoformat(timespec="seconds"),
            "status": "pending",
        }
        if repeat:
            reminder["repeat"] = repeat
            reminder["anchor_day"] = due.day  # "todo dia 31": nos meses curtos, o último dia
        with self._lock:
            items = self._read()
            items.append(reminder)
            self._write(items)
        return reminder

    def list_all(self, include_finished: bool = False) -> list[dict[str, Any]]:
        items = self._read()
        if not include_finished:
            items = [r for r in items if r["status"] in ("pending", "fired")]
        for item in items:
            try:
                item["repeat_label"] = describe_repeat(normalize_repeat(item.get("repeat")))
            except ValueError:
                item["repeat_label"] = ""
        return sorted(items, key=lambda r: r["due"])

    def cancel(self, reminder_id: str) -> dict[str, Any]:
        return self._set_status(reminder_id, "cancelled")

    def dismiss(self, reminder_id: str) -> dict[str, Any]:
        return self._set_status(reminder_id, "done")

    def snooze(self, reminder_id: str, minutes: int = 5) -> dict[str, Any]:
        with self._lock:
            items = self._read()
            reminder = _find(items, reminder_id)
            minutes = max(1, min(int(minutes), MAX_SNOOZE_MINUTES))
            reminder["due"] = (self._clock() + timedelta(minutes=minutes)).isoformat(timespec="seconds")
            reminder["status"] = "pending"
            self._write(items)
            return reminder

    def check_due(self) -> list[dict[str, Any]]:
        """Marca como disparados os lembretes vencidos e devolve-os (chamado pela thread).

        Lembrete que se repete: o que disparou vira um aviso comum (sem repetição) e a próxima vez
        entra como um lembrete novo. Com o PC desligado por dias, dispara uma vez só e a próxima
        vez já é depois de agora (não acumula).
        """
        now = self._clock()
        fired = []
        with self._lock:
            items = self._read()
            upcoming = []
            for reminder in items:
                if reminder["status"] == "pending" and datetime.fromisoformat(reminder["due"]) <= now:
                    reminder["status"] = "fired"
                    reminder["late"] = (now - datetime.fromisoformat(reminder["due"])) > timedelta(minutes=2)
                    try:
                        repeat = normalize_repeat(reminder.pop("repeat", None))
                    except ValueError:
                        repeat = None  # repetição estragada no arquivo: dispara uma vez e pronto
                    anchor_day = reminder.pop("anchor_day", None)
                    if repeat:
                        reminder["repeated"] = True
                        upcoming.append(self._next_of(reminder, repeat, anchor_day, now))
                    fired.append(reminder)
            if fired:
                self._write(items + upcoming)
        return fired

    def _next_of(self, reminder: dict[str, Any], repeat: dict[str, Any], anchor_day: Any, now: datetime) -> dict[str, Any]:
        due = datetime.fromisoformat(reminder["due"])
        next_due = next_occurrence(due, repeat, after=now, anchor_day=anchor_day if isinstance(anchor_day, int) else None)
        return {
            "id": uuid.uuid4().hex[:10],
            "text": reminder["text"],
            "kind": reminder["kind"],
            "due": next_due.isoformat(timespec="seconds"),
            "created_at": now.isoformat(timespec="seconds"),
            "status": "pending",
            "repeat": repeat,
            "anchor_day": anchor_day if isinstance(anchor_day, int) else due.day,
        }

    # ---- internos ------------------------------------------------------------------------

    def _loop(self) -> None:
        while not self._stop.wait(CHECK_SECONDS):
            try:
                for reminder in self.check_due():
                    if self._notify:
                        self._notify(reminder)
            except Exception:  # noqa: BLE001 - a thread nunca deve morrer
                logger.exception("Falha ao conferir os lembretes")

    def _set_status(self, reminder_id: str, status: str) -> dict[str, Any]:
        with self._lock:
            items = self._read()
            reminder = _find(items, reminder_id)
            reminder["status"] = status
            self._write(items)
            return reminder

    def _read(self) -> list[dict[str, Any]]:
        data = self._store.read()
        items = data if isinstance(data, list) else []
        valid = []
        for item in items:
            try:
                if isinstance(item, dict) and item.get("id") and item.get("text"):
                    datetime.fromisoformat(item["due"])
                    valid.append(item)
            except (KeyError, TypeError, ValueError):
                continue
        return valid

    def _write(self, items: list[dict[str, Any]]) -> None:
        active = [r for r in items if r["status"] in ("pending", "fired")]
        finished = [r for r in items if r["status"] not in ("pending", "fired")][-KEEP_FINISHED:]
        self._store.write(active + finished)


def _find(items: list[dict[str, Any]], reminder_id: str) -> dict[str, Any]:
    for item in items:
        if item["id"] == reminder_id:
            return item
    raise ValueError("Lembrete não encontrado.")


# ---- repetição ----------------------------------------------------------------------------------
#
# {"every": "day"}                      todo dia no mesmo horário
# {"every": "week", "days": [1, 3, 5]}  nesses dias da semana (1 = segunda ... 7 = domingo)
# {"every": "month"}                    todo mês no mesmo dia (dia 31 → último dia nos meses curtos)

REPEAT_KINDS = ("day", "week", "month")
WEEKDAYS = (1, 2, 3, 4, 5)
_WEEKDAY_NAMES = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def normalize_repeat(repeat: Any) -> dict[str, Any] | None:
    """Valida a repetição; None/"" = não repete."""
    if not repeat:
        return None
    if not isinstance(repeat, dict) or repeat.get("every") not in REPEAT_KINDS:
        raise ValueError("Repetição inválida: use todo dia, dias da semana ou todo mês.")
    if repeat["every"] != "week":
        return {"every": repeat["every"]}
    days = repeat.get("days")
    if not isinstance(days, list) or not days:
        raise ValueError("Escolha os dias da semana em que o lembrete se repete.")
    valid = sorted({int(day) for day in days if isinstance(day, (int, float)) and not isinstance(day, bool) and 1 <= int(day) <= 7})
    if not valid:
        raise ValueError("Dias da semana vão de 1 (segunda) a 7 (domingo).")
    return {"every": "week", "days": valid}


def describe_repeat(repeat: dict[str, Any] | None) -> str:
    """"todo dia", "dias úteis", "seg, qua", "todo mês"."""
    if not repeat:
        return ""
    if repeat["every"] == "day":
        return "todo dia"
    if repeat["every"] == "month":
        return "todo mês"
    days = repeat["days"]
    if days == list(WEEKDAYS):
        return "dias úteis"
    if days == list(range(1, 8)):
        return "todo dia"
    return ", ".join(_WEEKDAY_NAMES[day - 1] for day in days)


def next_occurrence(due: datetime, repeat: dict[str, Any], after: datetime, anchor_day: int | None = None) -> datetime:
    """A próxima vez (estritamente depois de `due` e de `after`), no mesmo horário de `due`."""
    limit = max(due, after)
    if repeat["every"] == "month":
        day = anchor_day or due.day
        year, month = due.year, due.month
        for _ in range(12 * 50):
            month += 1
            if month > 12:
                year, month = year + 1, 1
            candidate = due.replace(year=year, month=month, day=min(day, calendar.monthrange(year, month)[1]))
            if candidate > limit:
                return candidate
        raise ValueError("Não achei a próxima data.")
    days = range(1, 8) if repeat["every"] == "day" else repeat["days"]
    # Começa no dia seguinte a `due` (ou no dia de `after`, se for depois) e anda dia a dia.
    start = max(due.date() + timedelta(days=1), limit.date())
    for offset in range(0, 8):
        date = start + timedelta(days=offset)
        candidate = due.replace(year=date.year, month=date.month, day=date.day)
        if candidate > limit and date.isoweekday() in days:
            return candidate
    raise ValueError("Não achei a próxima data.")


def parse_when(value: str) -> datetime:
    """Aceita 'AAAA-MM-DD HH:MM', 'AAAA-MM-DDTHH:MM' (hora local) ou ISO com fuso."""
    try:
        return datetime.fromisoformat(value.strip().replace(" ", "T"))
    except ValueError:
        raise ValueError("Use data e hora no formato AAAA-MM-DD HH:MM.") from None
