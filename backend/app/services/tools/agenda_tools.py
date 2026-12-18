"""Ferramentas da agenda da KIRA (menu Agenda, local): ver, criar, mudar e apagar eventos."""

from datetime import date, timedelta
from typing import Any

from app.services.tools.base import CONFIRM, Tool, ToolContext, ToolResult, schema, short, text_arg

REPEAT_FREQS = {"diario": "daily", "semanal": "weekly", "mensal": "monthly", "anual": "yearly", "dias_uteis": "weekly"}
KIND_LABELS = {"rotina": "rotina", "lembrete": "lembrete", "tarefa": "prazo de tarefa", "feriado": "feriado", "diario": "diário"}


def _when(item: dict[str, Any]) -> str:
    if item["all_day"]:
        if item["end"] != item["start"]:
            return f"{item['start']} a {item['end']} (dia inteiro)"
        return f"{item['start']} (dia inteiro)"
    end = item["end"][11:16] if item["end"][:10] == item["start"][:10] else item["end"].replace("T", " ")
    return f"{item['start'].replace('T', ' ')}–{end}"


def _list(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    today = date.today()
    start = text_arg(args, "de", required=False, limit=10) or today.isoformat()
    end = text_arg(args, "ate", required=False, limit=10) or (date.fromisoformat(start) + timedelta(days=7)).isoformat()
    query = text_arg(args, "buscar", required=False, limit=100)
    if query:
        found = ctx.agenda.search(query)
        if not found:
            return ToolResult(text=f"Nenhum evento com \"{query}\".", summary="Nada encontrado")
        lines = [f"- [{e['id']}] {e['title']} · próxima vez: {(e['next'] or 'já passou').replace('T', ' ')}"
                 f"{' · ' + e['recurrence_label'] if e['recurrence_label'] else ''}{' · ' + e['location'] if e['location'] else ''}" for e in found[:30]]
        return ToolResult(text="Eventos encontrados:\n" + "\n".join(lines), summary=f"{len(found)} eventos")
    events = ctx.agenda.occurrences(start, end)
    calendars = {c["id"]: c["name"] for c in ctx.agenda.state()["calendars"]}
    lines = []
    for event in events[:150]:
        extra = [calendars.get(event["calendar"], event["calendar"])]
        if event["recurrence_label"]:
            extra.append(event["recurrence_label"])
        if event["location"]:
            extra.append(event["location"])
        lines.append(f"- [{event['event_id']}] {_when(event)} {event['title']} ({' · '.join(extra)})")
    others = ctx.agenda_layers(start, end) if args.get("incluir_outros", True) else []
    other_lines = [f"- {_when(i)} {KIND_LABELS.get(i['kind'], i['kind'])}: {i['title']}" for i in others[:80] if i["kind"] != "diario"]
    text = f"Agenda de {start} a {end}:\n" + ("\n".join(lines) if lines else "(nenhum evento)")
    if other_lines:
        text += "\nOutras coisas com data (rotinas, lembretes, prazos, feriados):\n" + "\n".join(other_lines)
    return ToolResult(text=text, summary=f"{len(events)} eventos")


def _fields(args: dict[str, Any]) -> dict[str, Any]:
    mapping = {"titulo": "title", "inicio": "start", "fim": "end", "dia_inteiro": "all_day", "agenda": "calendar", "local": "location", "notas": "notes"}
    fields = {field: args[key] for key, field in mapping.items() if key in args}
    if "alertas_minutos" in args:
        fields["alerts"] = args["alertas_minutos"]
    if "repetir" in args:
        repeat = args.get("repetir") or ""
        if not repeat or repeat == "nao":
            fields["recurrence"] = None
        else:
            if repeat not in REPEAT_FREQS:
                raise ValueError("repetir: diario, dias_uteis, semanal, mensal, anual ou nao.")
            rule: dict[str, Any] = {"freq": REPEAT_FREQS[repeat], "interval": int(args.get("intervalo") or 1)}
            if repeat == "dias_uteis":
                rule["days"] = [1, 2, 3, 4, 5]
            elif repeat == "semanal" and args.get("dias_semana"):
                rule["days"] = args["dias_semana"]
            if args.get("repetir_ate"):
                rule["until"] = args["repetir_ate"]
            fields["recurrence"] = rule
    return fields


def _create(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    event = ctx.agenda.create_event(_fields(args))
    ctx.emit_ui("agenda", {"action": "changed"})
    when = _when({**event, "end": event["end"]})
    extra = f" · {event['recurrence_label']}" if event["recurrence_label"] else ""
    return ToolResult(text=f"Evento criado: {event['title']} em {when}{extra} (id {event['id']}).", summary=f"{short(event['title'], 36)} · {when[:16]}")


def _update(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    event_id = text_arg(args, "id", limit=40).split("@")[0]
    changes = _fields(args)
    if not changes:
        raise ValueError("Diga o que mudar.")
    event = ctx.agenda.update_event(event_id, changes, scope="all")
    ctx.emit_ui("agenda", {"action": "changed"})
    return ToolResult(text=f"Evento atualizado: {event['title']} ({_when(event)}).", summary=short(event["title"], 50))


def _delete(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    event = ctx.agenda.delete_event(text_arg(args, "id", limit=40).split("@")[0])
    ctx.emit_ui("agenda", {"action": "changed"})
    return ToolResult(text=f"Evento apagado: {event['title']}.", summary=short(event["title"], 50))


_FIELDS = {
    "titulo": {"type": "string"},
    "inicio": {"type": "string", "description": "AAAA-MM-DDTHH:MM (ou AAAA-MM-DD com dia_inteiro=true)."},
    "fim": {"type": "string", "description": "AAAA-MM-DDTHH:MM (opcional: sem fim, dura o tempo padrão)."},
    "dia_inteiro": {"type": "boolean"},
    "agenda": {"type": "string", "description": "Nome da agenda (ex.: Pessoal, Trabalho, Saúde, Aniversários)."},
    "local": {"type": "string"},
    "notas": {"type": "string"},
    "alertas_minutos": {"type": "array", "items": {"type": "integer"}, "description": "Minutos antes para avisar (ex.: [10, 1440])."},
    "repetir": {"type": "string", "enum": ["nao", "diario", "dias_uteis", "semanal", "mensal", "anual"]},
    "intervalo": {"type": "integer", "description": "A cada quantos dias/semanas/meses/anos (padrão 1)."},
    "dias_semana": {"type": "array", "items": {"type": "integer"}, "description": "Semanal: 1=segunda ... 7=domingo."},
    "repetir_ate": {"type": "string", "description": "AAAA-MM-DD (opcional)."},
}

TOOLS = [
    Tool("agenda_listar", "Ver agenda",
         "Mostra a agenda da KIRA (menu Agenda) entre de e ate (AAAA-MM-DD; padrão: hoje + 7 dias), com eventos e também rotinas, "
         "lembretes, prazos de tarefas e feriados. buscar='texto' procura eventos pelo nome/local/notas.",
         schema({"de": {"type": "string"}, "ate": {"type": "string"}, "buscar": {"type": "string"}, "incluir_outros": {"type": "boolean"}}),
         _list, label="Vendo a agenda"),
    Tool("agenda_criar", "Criar evento",
         "Cria um evento na agenda da KIRA (local, no PC). Por padrão avisa 10 min antes.",
         schema(_FIELDS, ["titulo", "inicio"]), _create, label=lambda a: f"Agenda: {short(str(a.get('titulo', '')), 40)}"),
    Tool("agenda_atualizar", "Atualizar evento",
         "Muda um evento pelo id (em eventos que se repetem, muda a série toda).",
         schema({"id": {"type": "string"}, **_FIELDS}, ["id"]), _update, label="Atualizando a agenda"),
    Tool("agenda_apagar", "Apagar evento", "Apaga um evento da agenda pelo id (em séries, apaga todas as vezes).",
         schema({"id": {"type": "string"}}, ["id"]), _delete, risk=CONFIRM, label="Apagando um evento",
         confirm="Permitir que a KIRA apague este evento da agenda?"),
]
