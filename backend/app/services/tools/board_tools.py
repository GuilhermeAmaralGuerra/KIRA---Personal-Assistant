"""Ferramentas do quadro de tarefas (menu Tarefas): listar, criar, alterar/mover e apagar."""

from datetime import date
from typing import Any

from app.services.tools.base import CONFIRM, Tool, ToolContext, ToolResult, schema, short, text_arg

PRIORITY_LABELS = {"alta": "alta", "media": "média", "baixa": "baixa"}


def _describe(task: dict[str, Any], columns: dict[str, str]) -> str:
    parts = [f"[{task['id']}] {task['title']}", f"coluna: {columns.get(task['column'], task['column'])}"]
    if task["priority"] != "media":
        parts.append(f"prioridade {PRIORITY_LABELS[task['priority']]}")
    if task.get("due"):
        late = not task.get("done_at") and task["due"] < date.today().isoformat()
        parts.append(f"prazo {task['due']}{' (ATRASADA)' if late else ''}")
    if task.get("tags"):
        parts.append("etiquetas: " + ", ".join(task["tags"]))
    if task.get("notes"):
        parts.append(f"notas: {short(task['notes'], 160)}")
    return " · ".join(parts)


def _list(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    board = ctx.board.board()
    columns = {c["id"]: c["name"] for c in board["columns"]}
    wanted = text_arg(args, "coluna", required=False, limit=40)
    column_id = ctx.board.find_column(wanted)["id"] if wanted else None
    include_done = bool(args.get("incluir_concluidas")) or column_id is not None
    tasks = [
        t for t in board["tasks"]
        if (column_id is None or t["column"] == column_id) and (include_done or not t.get("done_at"))
    ]
    header = "Colunas do quadro: " + " → ".join(f"{c['name']}{' (concluída)' if c['done'] else ''}" for c in board["columns"])
    if not tasks:
        return ToolResult(text=f"{header}\nNenhuma tarefa{' nessa coluna' if column_id else ' pendente'}.", summary="Nenhuma tarefa")
    lines = [f"- {_describe(t, columns)}" for t in tasks[:100]]
    return ToolResult(text=f"{header}\nTarefas:\n" + "\n".join(lines), summary=f"{len(tasks)} tarefas")


def _create(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    task = ctx.board.create_task(
        text_arg(args, "titulo", limit=200),
        column=text_arg(args, "coluna", required=False, limit=40) or None,
        notes=text_arg(args, "notas", required=False, limit=4000),
        priority=text_arg(args, "prioridade", required=False, limit=10) or "media",
        due=text_arg(args, "prazo", required=False, limit=10) or None,
        tags=args.get("etiquetas") or [],
    )
    ctx.emit_ui("tasks", {"action": "changed"})
    column = ctx.board.find_column(task["column"])["name"]
    return ToolResult(text=f"Tarefa criada em {column}: {task['title']} (id {task['id']}).", summary=f"{column} · {short(task['title'], 40)}")


def _update(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    task_id = text_arg(args, "id", limit=20)
    mapping = {"titulo": "title", "notas": "notes", "prioridade": "priority", "prazo": "due", "etiquetas": "tags", "coluna": "column"}
    changes = {field: args[key] for key, field in mapping.items() if key in args}
    if not changes:
        raise ValueError("Diga o que mudar (titulo, notas, prioridade, prazo, etiquetas ou coluna).")
    task = ctx.board.update_task(task_id, changes)
    ctx.emit_ui("tasks", {"action": "changed"})
    column = ctx.board.find_column(task["column"])["name"]
    return ToolResult(text=f"Tarefa atualizada ({column}): {task['title']}.", summary=f"{column} · {short(task['title'], 40)}")


def _delete(args: dict[str, Any], ctx: ToolContext) -> ToolResult:
    task = ctx.board.delete_task(text_arg(args, "id", limit=20))
    ctx.emit_ui("tasks", {"action": "changed"})
    return ToolResult(text=f"Tarefa apagada: {task['title']}.", summary=short(task["title"], 50))


_FIELDS = {
    "titulo": {"type": "string"},
    "coluna": {"type": "string", "description": "Nome da coluna (ex.: Planejamento, Em andamento, Em revisão, Concluídas)."},
    "notas": {"type": "string"},
    "prioridade": {"type": "string", "enum": ["baixa", "media", "alta"]},
    "prazo": {"type": "string", "description": "AAAA-MM-DD (vazio tira o prazo)."},
    "etiquetas": {"type": "array", "items": {"type": "string"}},
}

TOOLS = [
    Tool("tarefas_listar", "Ver tarefas",
         "Lista as tarefas do quadro do menu Tarefas (por padrão só as pendentes). coluna='nome' filtra; incluir_concluidas=true mostra as feitas.",
         schema({"coluna": {"type": "string"}, "incluir_concluidas": {"type": "boolean"}}), _list, label="Vendo as tarefas"),
    Tool("tarefa_criar", "Criar tarefa",
         "Cria uma tarefa no quadro (menu Tarefas). Sem coluna, vai para a primeira (Planejamento).",
         schema(_FIELDS, ["titulo"]), _create, label=lambda a: f"Tarefa: {short(str(a.get('titulo', '')), 40)}"),
    Tool("tarefa_atualizar", "Atualizar tarefa",
         "Muda uma tarefa pelo id: título, notas, prioridade, prazo, etiquetas ou coluna (mover, ex.: coluna='Concluídas').",
         schema({"id": {"type": "string"}, **_FIELDS}, ["id"]), _update, label="Atualizando uma tarefa"),
    Tool("tarefa_apagar", "Apagar tarefa", "Apaga uma tarefa do quadro pelo id (para concluir, mova para a coluna concluída).",
         schema({"id": {"type": "string"}}, ["id"]), _delete, risk=CONFIRM, label="Apagando uma tarefa",
         confirm="Permitir que a KIRA apague esta tarefa do quadro?"),
]
