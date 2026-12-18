"""Lembretes e timers, salvos em data/lembretes.json.

Uma thread confere a cada segundo o que venceu e avisa a interface (a pílula da KIRA
"brota" com o lembrete). Lembretes que venceram com o app fechado disparam ao abrir.
"""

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

    def create(self, text: str, when: datetime | None = None, in_minutes: float | None = None, kind: str = "lembrete") -> dict[str, Any]:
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
        reminder = {
            "id": uuid.uuid4().hex[:10],
            "text": text,
            "kind": kind if kind in ("lembrete", "timer") else "lembrete",
            "due": due.isoformat(timespec="seconds"),
            "created_at": now.isoformat(timespec="seconds"),
            "status": "pending",
        }
        with self._lock:
            items = self._read()
            items.append(reminder)
            self._write(items)
        return reminder

    def list_all(self, include_finished: bool = False) -> list[dict[str, Any]]:
        items = self._read()
        if not include_finished:
            items = [r for r in items if r["status"] in ("pending", "fired")]
        return sorted(items, key=lambda r: r["due"])

    def cancel(self, reminder_id: str) -> dict[str, Any]:
        return self._set_status(reminder_id, "cancelled")

    def dismiss(self, reminder_id: str) -> dict[str, Any]:
        return self._set_status(reminder_id, "done")

    def snooze(self, reminder_id: str, minutes: int = 5) -> dict[str, Any]:
        with self._lock:
            items = self._read()
            reminder = _find(items, reminder_id)
            reminder["due"] = (self._clock() + timedelta(minutes=max(1, minutes))).isoformat(timespec="seconds")
            reminder["status"] = "pending"
            self._write(items)
            return reminder

    def check_due(self) -> list[dict[str, Any]]:
        """Marca como disparados os lembretes vencidos e devolve-os (chamado pela thread)."""
        now = self._clock()
        fired = []
        with self._lock:
            items = self._read()
            for reminder in items:
                if reminder["status"] == "pending" and datetime.fromisoformat(reminder["due"]) <= now:
                    reminder["status"] = "fired"
                    reminder["late"] = (now - datetime.fromisoformat(reminder["due"])) > timedelta(minutes=2)
                    fired.append(reminder)
            if fired:
                self._write(items)
        return fired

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


def parse_when(value: str) -> datetime:
    """Aceita 'AAAA-MM-DD HH:MM', 'AAAA-MM-DDTHH:MM' (hora local) ou ISO com fuso."""
    try:
        return datetime.fromisoformat(value.strip().replace(" ", "T"))
    except ValueError:
        raise ValueError("Use data e hora no formato AAAA-MM-DD HH:MM.") from None
