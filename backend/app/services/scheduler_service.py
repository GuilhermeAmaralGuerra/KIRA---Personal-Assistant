"""Agendamentos: rotinas no horário, execuções perdidas e heartbeat (a base da proatividade da KIRA).

Uma thread confere a cada 20 segundos:

- rotinas de dados/rotinas.json com "agenda" ({hora, dias, ativa}): na hora, a KIRA começa uma
  rodada sozinha ("Rotina: Bom dia" na conversa). Com o PC desligado no horário, ao abrir ela roda
  UMA vez se passou no máximo `catchup_hours` (configurável); nunca acumula várias;
- heartbeat (desligado por padrão): a cada N minutos a KIRA confere dados/heartbeat.md e só
  aparece se tiver algo a dizer (resposta "NADA" = silêncio). Não roda no horário de dormir.

O que já rodou fica em agendamentos.json (pasta de dados), para não repetir ao reabrir o app.
"""

import hashlib
import json
import logging
import threading
from collections.abc import Callable
from datetime import datetime, time, timedelta
from typing import Any

from app.services.chat_service import AutoTurn
from app.services.memory_service import HEARTBEAT_FILE, NIGHT_SUMMARY_ROUTINE, ORGANIZE_ROUTINE, MemoryService
from app.services.settings_service import SettingsService
from app.utils.json_store import JsonStore

logger = logging.getLogger(__name__)

CHECK_SECONDS = 20.0
# Mesmo com "só na hora" (0 h), aceita um pequeno atraso (a thread confere a cada 20 s, o PC pode travar).
ON_TIME_WINDOW = timedelta(minutes=5)
LOOKBACK_DAYS = 8
MAX_HISTORY = 40

Runner = Callable[[AutoTurn, bool], bool]  # (rodada, esperar na fila) -> vai rodar?
DayContext = Callable[[], str]
Reviewer = Callable[[int], bool]  # (minutos parada) -> começou a revisão da memória?

# Rotinas padrão que chegam também para quem já tinha o arquivo (uma vez cada; se apagar, não voltam).
DEFAULT_ROUTINES = (("resumo_noite", NIGHT_SUMMARY_ROUTINE), ("organizar_memoria", ORGANIZE_ROUTINE))


class SchedulerService:
    def __init__(
        self,
        memory: MemoryService,
        settings: SettingsService,
        store: JsonStore,
        run: Runner,
        day_context: DayContext = lambda: "",
        clock: Callable[[], datetime] = lambda: datetime.now().astimezone(),
        review: Reviewer | None = None,
    ) -> None:
        self._review = review
        self._memory = memory
        self._settings = settings
        self._store = store
        self._run = run
        self._day_context = day_context
        self._clock = clock
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def start(self) -> None:
        self.add_default_routines()
        threading.Thread(target=self._loop, name="agendamentos", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    # ---- rotinas padrão novas ----------------------------------------------------------------

    def add_default_routines(self) -> None:
        """Quem já usava a KIRA ganha as rotinas padrão novas uma vez (se apagar, elas não voltam)."""
        with self._lock:
            state = self._state()
            changed = False
            for flag, routine in DEFAULT_ROUTINES:
                if state["defaults"].get(flag):
                    continue
                try:
                    if self._memory.add_routine_if_missing(routine):
                        logger.info("Rotina padrão adicionada: %s", routine["nome"])
                except OSError:
                    logger.exception("Não consegui adicionar a rotina padrão")
                    continue
                state["defaults"][flag] = True
                changed = True
            if changed:
                self._store.write(state)

    # ---- a cada volta --------------------------------------------------------------------------

    def tick(self) -> list[str]:
        """Confere o que está na hora e começa as rodadas. Devolve o que rodou (para os testes e o log)."""
        settings = self._settings.get()
        schedule, memory_on = settings["schedule"], settings["ai"]["memory_enabled"]
        now = self._clock()
        started: list[str] = []
        with self._lock:
            state = self._state()
            changed = False
            if schedule["enabled"]:
                started, changed = self._routines_due(state, now, schedule["catchup_hours"], memory_on)
            if schedule["heartbeat_enabled"] and memory_on:
                before = state.get("heartbeat_at")
                if self._heartbeat_due(state, now, schedule["heartbeat_minutes"], settings["sleep"]):
                    started.append("heartbeat")
                changed = changed or state.get("heartbeat_at") != before
            if changed:
                self._store.write(state)
        # Revisão da memória: a conversa ficou parada, a KIRA relê e guarda o que for duradouro.
        memory_settings = settings["memory"]
        if self._review and memory_on and memory_settings["auto_review"] and self._review(memory_settings["review_idle_minutes"]):
            started.append("revisao")
        return started

    def next_runs(self) -> dict[str, str | None]:
        """Próxima vez de cada rotina com horário ligado (para a tela)."""
        now = self._clock()
        return {
            routine["nome"]: (next_occurrence(routine["agenda"], now).isoformat(timespec="minutes") if routine["agenda"]["ativa"] else None)
            for routine in self._memory.routines()
            if routine["agenda"]
        }

    def _routines_due(self, state: dict[str, Any], now: datetime, catchup_hours: int, memory_on: bool) -> tuple[list[str], bool]:
        started, changed = [], False
        window = max(ON_TIME_WINDOW, timedelta(hours=catchup_hours))
        for routine in self._memory.routines():
            agenda = routine["agenda"]
            if not agenda or not agenda["ativa"]:
                continue
            name, signature = routine["nome"], _signature(agenda)
            record = state["routines"].get(name)
            if not isinstance(record, dict) or record.get("agenda") != signature:
                # Horário novo (ou rotina nova): começa a contar de agora, sem rodar o que "já passou".
                state["routines"][name] = {"agenda": signature, "at": now.isoformat(timespec="seconds")}
                changed = True
                continue
            occurrence = last_occurrence(agenda, now)
            if occurrence is None or occurrence <= datetime.fromisoformat(record["at"]):
                continue
            record["at"] = occurrence.isoformat(timespec="seconds")  # esta vez está resolvida (rodando ou não)
            changed = True
            late = now - occurrence
            if late > window:
                logger.info("Rotina %s das %s não rodou: o PC estava desligado há mais tempo que o permitido", name, agenda["hora"])
                _record(state, name, occurrence, now, "perdida")
                continue
            if not memory_on:
                logger.info("Rotina %s não rodou: a memória está desligada", name)
                _record(state, name, occurrence, now, "memoria_desligada")
                continue
            if self._run(self._routine_turn(name, agenda, occurrence, late), True):
                started.append(name)
                _record(state, name, occurrence, now, "atrasada" if late > ON_TIME_WINDOW else "rodou")
            else:
                _record(state, name, occurrence, now, "sem_claude")
        return started, changed

    def status(self) -> dict[str, Any]:
        """Para o menu Rotinas: o que rodou (ou não) por último e quando foi a última verificação periódica."""
        with self._lock:
            state = self._state()
        return {"history": state["history"][:MAX_HISTORY], "heartbeat_at": state.get("heartbeat_at")}

    def _routine_turn(self, name: str, agenda: dict[str, Any], occurrence: datetime, late: timedelta) -> AutoTurn:
        delay = f" (era para as {agenda['hora']}, mas o PC estava desligado)" if late > ON_TIME_WINDOW else ""
        context = self._day_context().strip()
        prompt = (
            f"[Rotina agendada pela KIRA: \"{name}\", {occurrence.strftime('%d/%m/%Y')} às {agenda['hora']}{delay}. "
            "O usuário não pediu agora e pode não estar olhando. Leia a rotina em dados/rotinas.json e execute os "
            "passos com as ferramentas; no fim, responda com um resumo curto. Se algum passo pedir confirmação, "
            "deixe o usuário decidir pelo cartão.]"
        )
        if context:
            prompt += f"\n\nContexto de hoje (dados do app):\n{context}"
        return AutoTurn(prompt=prompt, label=f"Rotina: {name}", origin="schedule")

    def _heartbeat_due(self, state: dict[str, Any], now: datetime, minutes: int, sleep: dict[str, Any]) -> bool:
        last = state.get("heartbeat_at")
        if not isinstance(last, str):
            state["heartbeat_at"] = now.isoformat(timespec="seconds")  # primeira: depois de um intervalo
            return False
        if now - datetime.fromisoformat(last) < timedelta(minutes=minutes):
            return False
        if sleep.get("schedule_enabled") and in_clock_window(sleep["start"], sleep["end"], now):
            return False  # horário de dormir: não incomoda
        turn = AutoTurn(
            prompt=(
                f"[Verificação periódica da KIRA (heartbeat), sem o usuário pedir. Leia {HEARTBEAT_FILE} e confira cada "
                "item (lembretes com lembretes_listar, diário de hoje...). Se houver algo que o usuário precise saber "
                "AGORA, responda com um aviso curto. Se não houver nada, responda só NADA (sem HTML). Não faça ações no "
                "PC e não altere a memória nesta verificação.]"
            ),
            label="Verificação periódica",
            origin="heartbeat",
            quiet=True,
        )
        if not self._run(turn, False):
            return False  # a KIRA estava respondendo: tenta na próxima volta
        state["heartbeat_at"] = now.isoformat(timespec="seconds")
        return True

    def _loop(self) -> None:
        while not self._stop.wait(CHECK_SECONDS):
            try:
                started = self.tick()
                if started:
                    logger.info("Agendamentos iniciados: %s", ", ".join(started))
            except Exception:  # noqa: BLE001 - a thread nunca deve morrer
                logger.exception("Falha ao conferir os agendamentos")

    def _state(self) -> dict[str, Any]:
        data = self._store.read()
        data = data if isinstance(data, dict) else {}
        for key in ("routines", "defaults"):
            if not isinstance(data.get(key), dict):
                data[key] = {}
        if not isinstance(data.get("history"), list):
            data["history"] = []
        return data


# ---- funções puras (testáveis) -------------------------------------------------------------------


def build_day_context(conversations: list[dict[str, Any]], actions: list[dict[str, Any]], today: str) -> str:
    """Resumo do dia para as rotinas (o Claude não vê as outras conversas nem o registro de ações)."""
    titles = [str(c.get("title") or "")[:80] for c in conversations if str(c.get("updated_at", "")).startswith(today)]
    done = [a for a in actions if str(a.get("at", "")).startswith(today) and a.get("status") == "done"]
    lines = []
    if titles:
        lines.append(f"- Conversas de hoje ({len(titles)}): " + "; ".join(titles[:10]))
    if done:
        labels = list(dict.fromkeys(str(a.get("label") or a.get("title") or "")[:60] for a in done))
        lines.append(f"- Ações da KIRA no PC hoje ({len(done)}): " + "; ".join(labels[:15]))
    return "\n".join(lines)


def _record(state: dict[str, Any], name: str, occurrence: datetime, now: datetime, status: str) -> None:
    """Histórico (mais recente primeiro): rodou, atrasada, perdida, memoria_desligada ou sem_claude."""
    entry = {"nome": name, "horario": occurrence.isoformat(timespec="minutes"), "em": now.isoformat(timespec="seconds"), "status": status}
    state["history"] = [entry, *state["history"]][:MAX_HISTORY]


def _signature(agenda: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps([agenda["hora"], agenda["dias"]]).encode()).hexdigest()[:12]


def _at(day: datetime, hour: str) -> datetime:
    hours, minutes = (int(part) for part in hour.split(":"))
    return day.replace(hour=hours, minute=minutes, second=0, microsecond=0)


def last_occurrence(agenda: dict[str, Any], now: datetime) -> datetime | None:
    """A vez mais recente (até agora) em que a rotina deveria ter rodado."""
    for offset in range(LOOKBACK_DAYS):
        candidate = _at(now - timedelta(days=offset), agenda["hora"])
        if candidate <= now and candidate.isoweekday() in agenda["dias"]:
            return candidate
    return None


def next_occurrence(agenda: dict[str, Any], now: datetime) -> datetime:
    """A próxima vez (depois de agora)."""
    for offset in range(LOOKBACK_DAYS):
        candidate = _at(now + timedelta(days=offset), agenda["hora"])
        if candidate > now and candidate.isoweekday() in agenda["dias"]:
            return candidate
    raise ValueError("Agenda sem dias.")


def in_clock_window(start: str, end: str, now: datetime) -> bool:
    """`now` está entre start e end (HH:MM)? Atravessa a meia-noite (23:00 às 07:00)."""
    begin, finish = (time(*(int(p) for p in value.split(":"))) for value in (start, end))
    current = now.time().replace(second=0, microsecond=0, tzinfo=None)
    if begin <= finish:
        return begin <= current < finish
    return current >= begin or current < finish
