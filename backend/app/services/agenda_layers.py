"""O que mais tem data no app, para aparecer na agenda junto com os eventos (as "camadas").

- rotinas com horário (automações): cada dia em que rodam, no horário;
- lembretes (inclusive as próximas vezes dos que se repetem);
- tarefas do quadro com prazo;
- feriados nacionais e datas comemorativas (calculados, sem internet);
- dias com diário na memória.
"""

import re
from datetime import date, datetime, timedelta
from typing import Any

from app.services.reminder_service import next_occurrence, normalize_repeat

MAX_PER_LAYER = 2000
_DIARY = re.compile(r"^(\d{4}-\d{2}-\d{2})\.md$")


def easter(year: int) -> date:
    """Domingo de Páscoa (algoritmo de Meeus/Butcher, calendário gregoriano)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    weekday = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * weekday) // 451
    month = (h + weekday - 7 * m + 114) // 31
    day = (h + weekday - 7 * m + 114) % 31 + 1
    return date(year, month, day)


def _nth_sunday(year: int, month: int, nth: int) -> date:
    first = date(year, month, 1)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (nth - 1))


def holidays(year: int) -> list[dict[str, Any]]:
    """Feriados nacionais (tipo "feriado"), pontos facultativos e datas comemorativas do Brasil."""
    pascoa = easter(year)
    items = [
        (date(year, 1, 1), "Confraternização Universal", "feriado"),
        (pascoa - timedelta(days=48), "Carnaval", "facultativo"),
        (pascoa - timedelta(days=47), "Carnaval", "facultativo"),
        (pascoa - timedelta(days=46), "Quarta-feira de Cinzas", "facultativo"),
        (pascoa - timedelta(days=2), "Sexta-feira Santa", "feriado"),
        (pascoa, "Páscoa", "comemorativo"),
        (date(year, 4, 21), "Tiradentes", "feriado"),
        (date(year, 5, 1), "Dia do Trabalho", "feriado"),
        (_nth_sunday(year, 5, 2), "Dia das Mães", "comemorativo"),
        (pascoa + timedelta(days=60), "Corpus Christi", "facultativo"),
        (date(year, 6, 12), "Dia dos Namorados", "comemorativo"),
        (_nth_sunday(year, 8, 2), "Dia dos Pais", "comemorativo"),
        (date(year, 9, 7), "Independência do Brasil", "feriado"),
        (date(year, 10, 12), "Nossa Senhora Aparecida", "feriado"),
        (date(year, 10, 15), "Dia do Professor", "comemorativo"),
        (date(year, 11, 2), "Finados", "feriado"),
        (date(year, 11, 15), "Proclamação da República", "feriado"),
        (date(year, 11, 20), "Dia Nacional de Zumbi e da Consciência Negra", "feriado"),
        (date(year, 12, 24), "Véspera de Natal", "facultativo"),
        (date(year, 12, 25), "Natal", "feriado"),
        (date(year, 12, 31), "Véspera de Ano-Novo", "facultativo"),
    ]
    labels = {"feriado": "Feriado nacional", "facultativo": "Ponto facultativo", "comemorativo": "Data comemorativa"}
    return [
        {"id": f"feriado:{day.isoformat()}:{index}", "kind": "feriado", "title": title, "start": day.isoformat(), "end": day.isoformat(),
         "all_day": True, "detail": labels[kind], "status": kind}
        for index, (day, title, kind) in enumerate(items)
    ]


def build_layers(
    first: date,
    last: date,
    layers: dict[str, bool],
    routines: list[dict[str, Any]],
    schedule_enabled: bool,
    reminders: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    done_columns: set[str],
    diary_days: list[str],
) -> list[dict[str, Any]]:
    """Itens das camadas ligadas entre first e last (inclusive)."""
    items: list[dict[str, Any]] = []
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]

    if layers.get("rotinas"):
        count = 0
        for routine in routines:
            agenda = routine.get("agenda")
            if not agenda:
                continue
            status = "ativa" if agenda["ativa"] and schedule_enabled else "pausada" if not agenda["ativa"] else "desligada"
            for day in days:
                if day.isoweekday() in agenda["dias"] and count < MAX_PER_LAYER:
                    items.append({
                        "id": f"rotina:{routine['nome']}:{day.isoformat()}", "kind": "rotina", "title": routine["nome"],
                        "start": f"{day.isoformat()}T{agenda['hora']}", "end": f"{day.isoformat()}T{agenda['hora']}",
                        "all_day": False, "status": status, "ref": routine["nome"],
                        "detail": {"ativa": "Rotina automática", "pausada": "Rotina pausada", "desligada": "Horários das rotinas desligados"}[status],
                    })
                    count += 1

    if layers.get("lembretes"):
        count = 0
        for reminder in reminders:
            if reminder.get("status") not in ("pending", "fired"):
                continue
            due = datetime.fromisoformat(reminder["due"])
            try:
                repeat = normalize_repeat(reminder.get("repeat"))
            except ValueError:
                repeat = None
            label = reminder.get("repeat_label") or ""
            while count < MAX_PER_LAYER:
                local = due.astimezone().replace(tzinfo=None) if due.tzinfo else due
                if local.date() > last:
                    break
                if local.date() >= first:
                    items.append({
                        "id": f"lembrete:{reminder['id']}:{local.isoformat(timespec='minutes')}", "kind": "lembrete",
                        "title": reminder["text"], "start": local.isoformat(timespec="minutes"), "end": local.isoformat(timespec="minutes"),
                        "all_day": False, "status": reminder["status"], "ref": reminder["id"],
                        "detail": ("Timer" if reminder.get("kind") == "timer" else "Lembrete") + (f" · {label}" if label else ""),
                    })
                    count += 1
                if not repeat:
                    break
                due = next_occurrence(due, repeat, after=due, anchor_day=reminder.get("anchor_day"))

    if layers.get("tarefas"):
        for task in tasks:
            due = task.get("due")
            if not due or not first.isoformat() <= due <= last.isoformat():
                continue
            done = bool(task.get("done_at")) or task.get("column") in done_columns
            items.append({
                "id": f"tarefa:{task['id']}", "kind": "tarefa", "title": task["title"], "start": due, "end": due, "all_day": True,
                "status": "feita" if done else "pendente", "ref": task["id"],
                "detail": "Tarefa concluída" if done else f"Prazo da tarefa · prioridade {task.get('priority', 'media').replace('media', 'média')}",
            })

    if layers.get("feriados"):
        for year in range(first.year, last.year + 1):
            items.extend(h for h in holidays(year) if first.isoformat() <= h["start"] <= last.isoformat())

    if layers.get("diario"):
        for day in diary_days:
            if first.isoformat() <= day <= last.isoformat():
                items.append({
                    "id": f"diario:{day}", "kind": "diario", "title": "Diário", "start": day, "end": day, "all_day": True,
                    "status": "", "ref": f"diario/{day}.md", "detail": "O que aconteceu neste dia (memória)",
                })

    items.sort(key=lambda i: (i["start"][:10], not i["all_day"], i["start"], i["kind"]))
    return items


def diary_days(memory_root: Any) -> list[str]:
    folder = memory_root / "diario"
    if not folder.is_dir():
        return []
    return sorted(match.group(1) for path in folder.iterdir() if (match := _DIARY.match(path.name)))
