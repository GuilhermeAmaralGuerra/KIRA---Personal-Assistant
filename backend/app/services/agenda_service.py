"""Agenda da KIRA (local, sem integração com nada): eventos, agendas coloridas, repetição e alertas.

Datas são locais e sem fuso: "AAAA-MM-DD" (dia inteiro) ou "AAAA-MM-DDTHH:MM". Um evento que se
repete é guardado uma vez só; as ocorrências são calculadas para o período pedido pela tela. Mudar
"só este" cria um evento separado e marca a data como exceção na série; "este e os próximos" corta a
série no dia anterior e começa uma nova.

Além dos eventos, a tela mostra o que mais tem data no app (camadas): rotinas com horário, lembretes,
tarefas com prazo, feriados nacionais e os dias com diário na memória. Isso é montado em
agenda_layers.py; aqui ficam só os eventos.

Alertas: na hora certa (ex.: 10 min antes), a agenda cria um lembrete "agora" no ReminderService, que
já avisa na pílula, no Windows e tem Adiar/Concluir.
"""

import calendar as _calendar
import logging
import re
import threading
import uuid
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from app.utils.json_store import JsonStore

logger = logging.getLogger(__name__)

DEFAULT_CALENDARS = [
    {"id": "pessoal", "name": "Pessoal", "color": "#7c5cff", "visible": True},
    {"id": "trabalho", "name": "Trabalho", "color": "#3b82f6", "visible": True},
    {"id": "saude", "name": "Saúde", "color": "#22c55e", "visible": True},
    {"id": "aniversarios", "name": "Aniversários", "color": "#ec4899", "visible": True},
]
DEFAULT_PREFS = {
    "week_start": 0,  # 0 = domingo, 1 = segunda
    "view": "month",
    "default_duration": 60,
    "default_alert": 10,  # minutos antes (-1 = sem alerta)
    "work_start": "08:00",
    "work_end": "18:00",
    "layers": {"rotinas": True, "lembretes": True, "tarefas": True, "feriados": True, "diario": True},
}
VIEWS = ("day", "week", "month", "year", "list")
LAYERS = tuple(DEFAULT_PREFS["layers"])
FREQS = ("daily", "weekly", "monthly", "yearly")
SCOPES = ("this", "following", "all")
MAX_EVENTS = 5000
MAX_CALENDARS = 20
MAX_TITLE = 200
MAX_LOCATION = 200
MAX_NOTES = 4000
MAX_ALERTS = 5
MAX_ALERT_MINUTES = 4 * 7 * 24 * 60
MAX_RANGE_DAYS = 400
MAX_OCCURRENCES = 3000
MAX_ITERATIONS = 40000
ALERT_LATE_TOLERANCE = timedelta(minutes=10)  # PC dormindo: avisa se passou no máximo isto
CHECK_SECONDS = 15.0

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_CLOCK = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

CreateReminder = Callable[[str, datetime], Any]


class AgendaService:
    def __init__(self, store: JsonStore, clock: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._clock = clock  # hora local, sem fuso
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._create_reminder: CreateReminder | None = None
        self._listener: Callable[[], None] | None = None

    # ---- ciclo de vida (alertas) --------------------------------------------------------------

    def set_alert_handler(self, create_reminder: CreateReminder, on_change: Callable[[], None] | None = None) -> None:
        self._create_reminder = create_reminder
        self._listener = on_change

    def start(self) -> None:
        threading.Thread(target=self._loop, name="agenda", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(CHECK_SECONDS):
            try:
                self.check_alerts()
            except Exception:  # noqa: BLE001 - a thread nunca deve morrer
                logger.exception("Falha ao conferir os alertas da agenda")

    def check_alerts(self) -> list[str]:
        """Alertas que chegaram na hora viram lembretes "agora". Devolve os textos (para os testes)."""
        now = self._clock().replace(second=0, microsecond=0)
        sent: list[str] = []
        with self._lock:
            data = self._read()
            fired: dict[str, str] = data["alerts_sent"]
            window_start = now - ALERT_LATE_TOLERANCE
            # Alertas vão até 4 semanas antes: olha os eventos até lá na frente.
            for occurrence in expand(data["events"], (now - timedelta(days=1)).date(), (now + timedelta(days=29)).date()):
                start = parse_moment(occurrence["start"])
                for minutes in occurrence["alerts"]:
                    at = start - timedelta(minutes=minutes)
                    key = f"{occurrence['id']}|{minutes}"
                    if window_start <= at <= now and key not in fired:
                        fired[key] = now.isoformat(timespec="minutes")
                        sent.append(alert_text(occurrence, minutes))
            if sent:
                # Esquece alertas de mais de 40 dias (o arquivo não cresce para sempre).
                limit = (now - timedelta(days=40)).isoformat(timespec="minutes")
                data["alerts_sent"] = {k: v for k, v in fired.items() if v >= limit}
                self._write(data)
        if self._create_reminder:
            for text in sent:
                try:
                    self._create_reminder(text, now)
                except Exception:  # noqa: BLE001
                    logger.exception("Não consegui criar o aviso da agenda")
        return sent

    # ---- leitura ------------------------------------------------------------------------------

    def state(self) -> dict[str, Any]:
        with self._lock:
            data = self._read()
        return {"calendars": data["calendars"], "prefs": data["prefs"]}

    def occurrences(self, start: str, end: str, only_visible: bool = False) -> list[dict[str, Any]]:
        """Ocorrências dos eventos entre start e end (datas, inclusive), em ordem."""
        first, last = parse_range(start, end)
        with self._lock:
            data = self._read()
        hidden = {c["id"] for c in data["calendars"] if not c["visible"]} if only_visible else set()
        colors = {c["id"]: c["color"] for c in data["calendars"]}
        result = []
        for occurrence in expand([e for e in data["events"] if e["calendar"] not in hidden], first, last):
            occurrence["color"] = colors.get(occurrence["calendar"], "#7c5cff")
            result.append(occurrence)
        return result

    def get_event(self, event_id: str) -> dict[str, Any]:
        with self._lock:
            return dict(_find(self._read()["events"], event_id))

    def search(self, query: str, limit: int = 50) -> list[dict[str, Any]]:
        """Eventos com o texto no título, local ou notas, com a próxima (ou a última) vez."""
        from app.services.memory_service import fold

        terms = [fold(t) for t in (query or "").split() if t.strip()]
        if not terms:
            return []
        today = self._clock().date()
        with self._lock:
            data = self._read()
        colors = {c["id"]: c["color"] for c in data["calendars"]}
        found = []
        for event in data["events"]:
            text = fold(" ".join([event["title"], event.get("location", ""), event.get("notes", "")]))
            if not all(term in text for term in terms):
                continue
            upcoming = expand([event], today, today + timedelta(days=366))
            when = upcoming[0] if upcoming else None
            found.append({
                **_public(event),
                "color": colors.get(event["calendar"], "#7c5cff"),
                "next": when["start"] if when else None,
                "next_end": when["end"] if when else None,
            })
        found.sort(key=lambda e: (e["next"] is None, e["next"] or "", e["start"]))
        return found[:limit]

    # ---- eventos ------------------------------------------------------------------------------

    def create_event(self, fields: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            if len(data["events"]) >= MAX_EVENTS:
                raise ValueError(f"A agenda pode ter no máximo {MAX_EVENTS} eventos.")
            prefs = data["prefs"]
            event = validate_event(fields, data["calendars"], base=None, default_alert=prefs["default_alert"], default_duration=prefs["default_duration"])
            event["id"] = uuid.uuid4().hex[:12]
            event["created_at"] = event["updated_at"] = _stamp(self._clock())
            data["events"].append(event)
            self._write(data)
        return _public(event)

    def update_event(self, event_id: str, changes: dict[str, Any], scope: str = "all", occurrence: str | None = None) -> dict[str, Any]:
        """Muda um evento. Em séries: scope "this" (só a ocorrência `occurrence`), "following" ou "all"."""
        scope = scope if scope in SCOPES else "all"
        with self._lock:
            data = self._read()
            event = _find(data["events"], event_id)
            stamp = _stamp(self._clock())
            if not event.get("recurrence") or scope == "all":
                changes = dict(changes)
                if event.get("recurrence") and occurrence and "start" in changes:
                    changes.update(_shift_series(event, changes, _occurrence_day(event, occurrence)))
                updated = validate_event({**event, **changes}, data["calendars"], base=event)
                if event.get("recurrence") and updated.get("recurrence") and updated["start"][:10] != event["start"][:10]:
                    updated["exceptions"] = []  # a série mudou de dia: as exceções antigas não valem mais
                event.clear()
                event.update(updated, id=event_id, created_at=updated.get("created_at") or stamp, updated_at=stamp)
                result = event
            else:
                day = _occurrence_day(event, occurrence)
                original = expand([event], day, day)
                if not original:
                    raise ValueError("Essa data não faz parte da repetição.")
                # Campos da ocorrência (início/fim dela) + o que mudou.
                base = {**event, "start": original[0]["start"], "end": original[0]["end"]}
                if scope == "this":
                    single = validate_event({**base, **changes, "recurrence": None}, data["calendars"], base=None)
                    single.update(id=uuid.uuid4().hex[:12], created_at=stamp, updated_at=stamp, series=event_id)
                    event.setdefault("exceptions", []).append(day.isoformat())
                    data["events"].append(single)
                    result = single
                else:  # "following": corta a série e começa outra a partir daqui
                    new = validate_event({**base, **changes}, data["calendars"], base=None)
                    if new.get("recurrence") and event["recurrence"].get("count"):
                        done = len(expand([{**event, "exceptions": []}], parse_moment(event["start"]).date(), day - timedelta(days=1)))
                        new["recurrence"]["count"] = max(1, event["recurrence"]["count"] - done)
                    new.update(id=uuid.uuid4().hex[:12], created_at=stamp, updated_at=stamp)
                    _end_series_before(event, day)
                    event["updated_at"] = stamp
                    data["events"].append(new)
                    result = new
            data["events"] = [e for e in data["events"] if not _empty_series(e)]
            self._write(data)
        return _public(result)

    def delete_event(self, event_id: str, scope: str = "all", occurrence: str | None = None) -> dict[str, Any]:
        scope = scope if scope in SCOPES else "all"
        with self._lock:
            data = self._read()
            event = _find(data["events"], event_id)
            if not event.get("recurrence") or scope == "all":
                data["events"] = [e for e in data["events"] if e["id"] != event_id]
            else:
                day = _occurrence_day(event, occurrence)
                if scope == "this":
                    event.setdefault("exceptions", []).append(day.isoformat())
                else:
                    _end_series_before(event, day)
                data["events"] = [e for e in data["events"] if not _empty_series(e)]
            self._write(data)
        return _public(event)

    def duplicate_event(self, event_id: str) -> dict[str, Any]:
        event = self.get_event(event_id)
        copy = {k: v for k, v in event.items() if k not in ("id", "exceptions", "series", "created_at", "updated_at")}
        copy["title"] = f"{event['title']} (cópia)"[:MAX_TITLE]
        return self.create_event(copy)

    # ---- agendas e preferências ---------------------------------------------------------------

    def save_calendars(self, calendars: list[dict[str, Any]], move_to: str | None = None) -> dict[str, Any]:
        """Salva a lista de agendas (criar, renomear, cor, mostrar/esconder, apagar).

        Eventos de uma agenda apagada vão para `move_to` (ou para a primeira agenda).
        """
        if not isinstance(calendars, list) or not calendars:
            raise ValueError("Mantenha pelo menos uma agenda.")
        if len(calendars) > MAX_CALENDARS:
            raise ValueError(f"No máximo {MAX_CALENDARS} agendas.")
        with self._lock:
            data = self._read()
            taken: set[str] = set()
            clean = []
            for item in calendars:
                if not isinstance(item, dict):
                    raise ValueError("Agenda inválida.")
                name = str(item.get("name") or "").strip()[:40]
                if not name:
                    raise ValueError("Dê um nome para cada agenda.")
                if name.lower() in {c["name"].lower() for c in clean}:
                    raise ValueError(f"Já existe uma agenda chamada \"{name}\".")
                color = str(item.get("color") or "")
                calendar_id = str(item.get("id") or "").strip() or _slug(name, taken)
                if calendar_id in taken:
                    calendar_id = _slug(name, taken)
                taken.add(calendar_id)
                clean.append({
                    "id": calendar_id,
                    "name": name,
                    "color": color if _COLOR.match(color) else "#7c5cff",
                    "visible": item.get("visible", True) is not False,
                })
            ids = {c["id"] for c in clean}
            target = move_to if move_to in ids else clean[0]["id"]
            for event in data["events"]:
                if event["calendar"] not in ids:
                    event["calendar"] = target
            data["calendars"] = clean
            self._write(data)
        return self.state()

    def save_prefs(self, patch: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(patch, dict):
            raise ValueError("Preferências inválidas.")
        with self._lock:
            data = self._read()
            prefs = data["prefs"]
            for key, value in patch.items():
                if key == "layers" and isinstance(value, dict):
                    prefs["layers"].update({k: bool(v) for k, v in value.items() if k in LAYERS})
                elif key in prefs and key != "layers":
                    prefs[key] = value
            data["prefs"] = _clean_prefs(prefs)
            self._write(data)
        return self.state()

    # ---- resumo para as rotinas e para a KIRA -------------------------------------------------

    def day_summary(self, day: date | None = None) -> str:
        day = day or self._clock().date()
        items = self.occurrences(day.isoformat(), day.isoformat())
        if not items:
            return ""
        parts = [f"{'dia inteiro' if o['all_day'] else o['start'][11:16]} {o['title']}" for o in items[:15]]
        return f"- Agenda de hoje ({len(items)}): " + "; ".join(parts)

    # ---- internos -------------------------------------------------------------------------------

    def _read(self) -> dict[str, Any]:
        raw = self._store.read()
        raw = raw if isinstance(raw, dict) else {}
        calendars = [c for c in raw.get("calendars") or [] if isinstance(c, dict) and isinstance(c.get("id"), str)]
        if not calendars:
            calendars = [dict(c) for c in DEFAULT_CALENDARS]
        ids = {c["id"] for c in calendars}
        events = []
        for event in raw.get("events") or []:
            if not isinstance(event, dict) or not isinstance(event.get("id"), str):
                continue
            try:
                parse_moment(event["start"])
                parse_moment(event["end"])
            except (KeyError, TypeError, ValueError):
                continue  # evento estragado no arquivo: ignora
            if event.get("calendar") not in ids:
                event["calendar"] = calendars[0]["id"]
            event.setdefault("alerts", [])
            event.setdefault("exceptions", [])
            events.append(event)
        prefs = _clean_prefs({**DEFAULT_PREFS, **(raw.get("prefs") if isinstance(raw.get("prefs"), dict) else {})})
        sent = raw.get("alerts_sent") if isinstance(raw.get("alerts_sent"), dict) else {}
        return {"calendars": calendars, "events": events, "prefs": prefs, "alerts_sent": sent}

    def _write(self, data: dict[str, Any]) -> None:
        self._store.write(data)
        if self._listener:
            try:
                self._listener()
            except Exception:  # noqa: BLE001
                logger.debug("Falha ao avisar a tela da agenda", exc_info=True)


# ---- validação ---------------------------------------------------------------------------------


def validate_event(
    fields: dict[str, Any], calendars: list[dict[str, Any]], base: dict[str, Any] | None, default_alert: int = -1, default_duration: int = 60
) -> dict[str, Any]:
    """Evento limpo a partir do que veio da tela ou da KIRA (erros em português)."""
    if not isinstance(fields, dict):
        raise ValueError("Evento inválido.")
    title = str(fields.get("title") or "").strip()
    if not title:
        raise ValueError("Dê um título para o evento.")
    all_day = bool(fields.get("all_day"))
    start_raw = str(fields.get("start") or "").strip()
    end_raw = str(fields.get("end") or "").strip() or start_raw
    try:
        start = parse_moment(start_raw)
        end = parse_moment(end_raw)
    except ValueError:
        raise ValueError("Data inválida: use AAAA-MM-DD ou AAAA-MM-DDTHH:MM.") from None
    if all_day:
        start_text, end_text = start.date().isoformat(), end.date().isoformat()
        if end.date() < start.date():
            raise ValueError("O fim precisa ser no mesmo dia ou depois do início.")
    else:
        if not _DATETIME.match(start_raw):
            start = start.replace(hour=9)  # veio só a data: 9h
        if not _DATETIME.match(end_raw) or end_raw == start_raw:
            end = start + timedelta(minutes=default_duration)  # sem fim: a duração padrão
        if end <= start:
            raise ValueError("O fim precisa ser depois do início.")
        if end - start > timedelta(days=60):
            raise ValueError("Um evento pode durar no máximo 60 dias.")
        start_text, end_text = start.isoformat(timespec="minutes"), end.isoformat(timespec="minutes")
    calendar_ids = [c["id"] for c in calendars]
    calendar_id = str(fields.get("calendar") or "").strip()
    if calendar_id not in calendar_ids:
        by_name = {c["name"].lower(): c["id"] for c in calendars}
        calendar_id = by_name.get(calendar_id.lower(), calendar_ids[0])
    raw_alerts = fields.get("alerts")
    if raw_alerts is None and base is None:
        raw_alerts = [default_alert] if default_alert >= 0 and not all_day else []
    alerts = sorted({int(a) for a in raw_alerts or [] if isinstance(a, (int, float)) and not isinstance(a, bool) and 0 <= a <= MAX_ALERT_MINUTES})
    if len(alerts) > MAX_ALERTS:
        raise ValueError(f"No máximo {MAX_ALERTS} alertas por evento.")
    event = {
        "title": title[:MAX_TITLE],
        "calendar": calendar_id,
        "all_day": all_day,
        "start": start_text,
        "end": end_text,
        "location": str(fields.get("location") or "").strip()[:MAX_LOCATION],
        "notes": str(fields.get("notes") or "").strip()[:MAX_NOTES],
        "alerts": alerts,
        "recurrence": normalize_recurrence(fields.get("recurrence"), start),
        "exceptions": [d for d in fields.get("exceptions") or [] if isinstance(d, str) and _DATE.match(d)] if base else [],
    }
    for key in ("created_at", "series"):
        if base and base.get(key):
            event[key] = base[key]
    return event


def normalize_recurrence(value: Any, start: datetime) -> dict[str, Any] | None:
    """{freq, interval, days (semanal, 1..7), until (AAAA-MM-DD) | count} ou None."""
    if not value:
        return None
    if not isinstance(value, dict) or value.get("freq") not in FREQS:
        raise ValueError("Repetição inválida.")
    interval = value.get("interval", 1)
    if not isinstance(interval, int) or isinstance(interval, bool) or not 1 <= interval <= 99:
        raise ValueError("O intervalo da repetição vai de 1 a 99.")
    rule: dict[str, Any] = {"freq": value["freq"], "interval": interval}
    if value["freq"] == "weekly":
        days = value.get("days") or [start.isoweekday()]
        days = sorted({int(d) for d in days if isinstance(d, (int, float)) and not isinstance(d, bool) and 1 <= int(d) <= 7})
        if not days:
            raise ValueError("Escolha pelo menos um dia da semana.")
        rule["days"] = days
    until, count = value.get("until"), value.get("count")
    if until:
        if not isinstance(until, str) or not _DATE.match(until):
            raise ValueError("Data final da repetição inválida.")
        if until < start.date().isoformat():
            raise ValueError("A repetição precisa terminar depois do início.")
        rule["until"] = until
    elif count:
        if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 999:
            raise ValueError("O número de repetições vai de 1 a 999.")
        rule["count"] = count
    return rule


def _clean_prefs(prefs: dict[str, Any]) -> dict[str, Any]:
    clean = dict(DEFAULT_PREFS)
    clean["layers"] = {**DEFAULT_PREFS["layers"], **{k: bool(v) for k, v in (prefs.get("layers") or {}).items() if k in LAYERS}}
    clean["week_start"] = 1 if prefs.get("week_start") == 1 else 0
    clean["view"] = prefs.get("view") if prefs.get("view") in VIEWS else "month"
    for key, low, high in (("default_duration", 5, 24 * 60), ("default_alert", -1, MAX_ALERT_MINUTES)):
        value = prefs.get(key)
        clean[key] = max(low, min(high, int(value))) if isinstance(value, (int, float)) and not isinstance(value, bool) else DEFAULT_PREFS[key]
    for key in ("work_start", "work_end"):
        value = prefs.get(key)
        clean[key] = value if isinstance(value, str) and _CLOCK.match(value) else DEFAULT_PREFS[key]
    if clean["work_end"] <= clean["work_start"]:
        clean["work_start"], clean["work_end"] = DEFAULT_PREFS["work_start"], DEFAULT_PREFS["work_end"]
    return clean


# ---- repetição (funções puras) -----------------------------------------------------------------


def parse_moment(value: str) -> datetime:
    """"AAAA-MM-DD" (meia-noite) ou "AAAA-MM-DDTHH:MM" → datetime local sem fuso."""
    if not isinstance(value, str) or not (_DATE.match(value) or _DATETIME.match(value)):
        raise ValueError(f"Data inválida: {value!r}")
    return datetime.fromisoformat(value)


def _add_months(day: date, months: int, anchor: int) -> date:
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    return date(year, month, min(anchor, _calendar.monthrange(year, month)[1]))


def _series_days(event: dict[str, Any], last: date) -> list[date]:
    """Dias de início de cada ocorrência, do começo da série até `last` (sem tirar exceções)."""
    first = parse_moment(event["start"]).date()
    rule = event.get("recurrence")
    if not rule:
        return [first] if first <= last else []
    until = date.fromisoformat(rule["until"]) if rule.get("until") else None
    count = rule.get("count")
    end = min(last, until) if until else last
    interval = rule.get("interval", 1)
    days: list[date] = []
    freq = rule["freq"]
    iterations = 0
    if freq == "weekly":
        weekdays = rule.get("days") or [first.isoweekday()]
        week = first - timedelta(days=first.isoweekday() - 1)  # segunda da 1ª semana
        while week <= end and iterations < MAX_ITERATIONS:
            for weekday in weekdays:
                day = week + timedelta(days=weekday - 1)
                if first <= day <= end:
                    days.append(day)
                    if count and len(days) >= count:
                        return days
            week += timedelta(weeks=interval)
            iterations += 1
        return days
    step = 0
    while iterations < MAX_ITERATIONS:
        if freq == "daily":
            day = first + timedelta(days=step * interval)
        elif freq == "monthly":
            day = _add_months(first, step * interval, first.day)
        else:  # yearly
            day = _add_months(first, step * interval * 12, first.day)
        if day > end:
            break
        days.append(day)
        if count and len(days) >= count:
            break
        step += 1
        iterations += 1
    return days


def expand(events: list[dict[str, Any]], first: date, last: date) -> list[dict[str, Any]]:
    """Ocorrências que tocam o período [first, last] (inclusive), em ordem de início."""
    result = []
    for event in events:
        start = parse_moment(event["start"])
        end = parse_moment(event["end"])
        duration = end - start
        span_days = (end.date() - start.date()).days
        exceptions = set(event.get("exceptions") or [])
        recurring = bool(event.get("recurrence"))
        for day in _series_days(event, last):
            if day + timedelta(days=span_days) < first or day.isoformat() in exceptions:
                continue
            occurrence_start = datetime.combine(day, start.time())
            occurrence_end = occurrence_start + duration
            if event["all_day"]:
                start_text, end_text = day.isoformat(), (day + timedelta(days=span_days)).isoformat()
            else:
                start_text, end_text = occurrence_start.isoformat(timespec="minutes"), occurrence_end.isoformat(timespec="minutes")
            result.append({
                "id": f"{event['id']}@{day.isoformat()}" if recurring else event["id"],
                "event_id": event["id"],
                "occurrence": day.isoformat(),
                "title": event["title"],
                "calendar": event["calendar"],
                "all_day": event["all_day"],
                "start": start_text,
                "end": end_text,
                "location": event.get("location", ""),
                "notes": event.get("notes", ""),
                "alerts": event.get("alerts", []),
                "recurring": recurring,
                "recurrence": event.get("recurrence"),
                "recurrence_label": describe_recurrence(event.get("recurrence")),
            })
            if len(result) >= MAX_OCCURRENCES:
                break
    result.sort(key=lambda o: (o["start"][:10], not o["all_day"], o["start"], o["title"].lower()))
    return result


_WEEKDAY_NAMES = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")


def describe_recurrence(rule: dict[str, Any] | None) -> str:
    if not rule:
        return ""
    interval = rule.get("interval", 1)
    freq = rule["freq"]
    if freq == "daily":
        text = "Todo dia" if interval == 1 else f"A cada {interval} dias"
    elif freq == "weekly":
        days = rule.get("days") or []
        names = ", ".join(_WEEKDAY_NAMES[d - 1] for d in days)
        if days == [1, 2, 3, 4, 5]:
            names = "dias úteis"
        text = (f"Toda semana ({names})" if interval == 1 else f"A cada {interval} semanas ({names})")
    elif freq == "monthly":
        text = "Todo mês" if interval == 1 else f"A cada {interval} meses"
    else:
        text = "Todo ano" if interval == 1 else f"A cada {interval} anos"
    if rule.get("until"):
        text += f", até {date.fromisoformat(rule['until']).strftime('%d/%m/%Y')}"
    elif rule.get("count"):
        text += f", {rule['count']} vezes"
    return text


def alert_text(occurrence: dict[str, Any], minutes: int) -> str:
    when = "o dia todo" if occurrence["all_day"] else f"às {occurrence['start'][11:16]}"
    if minutes == 0:
        lead = "Agora"
    elif minutes < 60:
        lead = f"Em {minutes} min"
    elif minutes % (24 * 60) == 0:
        days = minutes // (24 * 60)
        lead = "Amanhã" if days == 1 else f"Em {days} dias"
    elif minutes % 60 == 0:
        lead = f"Em {minutes // 60} h"
    else:
        lead = f"Em {minutes // 60} h {minutes % 60} min"
    place = f" · {occurrence['location']}" if occurrence.get("location") else ""
    return f"{lead}: {occurrence['title']} ({when}){place}"[:300]


# ---- internos ------------------------------------------------------------------------------------


def parse_range(start: str, end: str) -> tuple[date, date]:
    try:
        first, last = date.fromisoformat(str(start)[:10]), date.fromisoformat(str(end)[:10])
    except ValueError:
        raise ValueError("Período inválido.") from None
    if last < first:
        first, last = last, first
    if (last - first).days > MAX_RANGE_DAYS:
        raise ValueError("Período grande demais.")
    return first, last


def _occurrence_day(event: dict[str, Any], occurrence: str | None) -> date:
    try:
        return date.fromisoformat(str(occurrence or "")[:10])
    except ValueError:
        raise ValueError("Diga qual ocorrência (data) mudar.") from None


def _end_series_before(event: dict[str, Any], day: date) -> None:
    rule = event["recurrence"]
    rule.pop("count", None)
    rule["until"] = (day - timedelta(days=1)).isoformat()


def _empty_series(event: dict[str, Any]) -> bool:
    """Série que, depois de cortes e exceções, não tem mais nenhuma ocorrência."""
    rule = event.get("recurrence")
    if not rule:
        return False
    if rule.get("until"):
        last = date.fromisoformat(rule["until"])
    elif rule.get("count"):
        last = parse_moment(event["start"]).date() + timedelta(days=366 * 100)
    else:
        return False  # sem fim: sempre tem uma próxima
    exceptions = set(event.get("exceptions") or [])
    return all(day.isoformat() in exceptions for day in _series_days(event, last))


def _shift_series(event: dict[str, Any], changes: dict[str, Any], day: date) -> dict[str, Any]:
    """Editar "todos" a partir de uma ocorrência: o deslocamento (ex.: +1 h) vale para a série inteira."""
    original = expand([{**event, "exceptions": []}], day, day)
    if not original:
        raise ValueError("Essa data não faz parte da repetição.")
    new_start = parse_moment(str(changes["start"]))
    new_end = parse_moment(str(changes.get("end") or changes["start"]))
    shift = new_start - parse_moment(original[0]["start"])
    series_start = parse_moment(event["start"]) + shift
    series_end = series_start + (new_end - new_start)
    all_day = bool(changes.get("all_day", event["all_day"]))
    fmt = (lambda d: d.date().isoformat()) if all_day else (lambda d: d.isoformat(timespec="minutes"))
    return {"start": fmt(series_start), "end": fmt(series_end)}


def _find(events: list[dict[str, Any]], event_id: str) -> dict[str, Any]:
    for event in events:
        if event["id"] == event_id:
            return event
    raise ValueError("Evento não encontrado (foi apagado?).")


def _public(event: dict[str, Any]) -> dict[str, Any]:
    result = {k: v for k, v in event.items()}
    result["recurrence_label"] = describe_recurrence(event.get("recurrence"))
    return result


def _slug(name: str, taken: set[str]) -> str:
    from app.services.memory_service import fold

    base = re.sub(r"[^a-z0-9]+", "-", fold(name)).strip("-")[:20] or "agenda"
    candidate, number = base, 2
    while candidate in taken:
        candidate, number = f"{base}-{number}", number + 1
    return candidate


def _stamp(now: datetime) -> str:
    return now.isoformat(timespec="seconds")
