"""Quadro de tarefas (menu Tarefas) e as ferramentas da KIRA para ele. Só pastas temporárias do projeto."""

import json
from unittest.mock import MagicMock

import pytest

from app.services.board_service import DEFAULT_COLUMNS, BoardService
from app.services.tools import board_tools
from app.services.tools.base import ToolContext
from app.utils.json_store import JsonStore


@pytest.fixture
def board(tmp_path):
    return BoardService(JsonStore(tmp_path / "tarefas.json", dict))


def titles(board, column):
    return [t["title"] for t in board.board()["tasks"] if t["column"] == column]


# ---- colunas padrão e tarefas ----------------------------------------------------------------


def test_starts_with_the_default_columns(board):
    data = board.board()

    assert [c["name"] for c in data["columns"]] == ["Planejamento", "Em andamento", "Em revisão", "Concluídas"]
    assert [c["done"] for c in data["columns"]] == [False, False, False, True]
    assert data["tasks"] == []


def test_create_goes_to_the_first_column_by_default(board):
    task = board.create_task("  Revisar   o contrato ", priority="alta", due="2026-12-20", tags="Trabalho, urgente,trabalho")

    assert task["title"] == "Revisar o contrato"
    assert task["column"] == "planejamento" and task["priority"] == "alta"
    assert task["due"] == "2026-12-20" and task["tags"] == ["trabalho", "urgente"]
    assert task["done_at"] is None


def test_column_by_name_ignores_case(board):
    task = board.create_task("Deploy", column="em andamento")

    assert task["column"] == "andamento"


@pytest.mark.parametrize(
    "kwargs,message",
    [
        ({"title": "  "}, "título"),
        ({"title": "x" * 201}, "200"),
        ({"title": "ok", "priority": "urgentíssima"}, "Prioridade"),
        ({"title": "ok", "due": "20/12/2026"}, "AAAA-MM-DD"),
        ({"title": "ok", "due": "2026-02-30"}, "não existe"),
        ({"title": "ok", "column": "Inexistente"}, "Coluna não encontrada"),
        ({"title": "ok", "tags": [f"t{i}" for i in range(9)]}, "etiquetas"),
    ],
)
def test_invalid_tasks(board, kwargs, message):
    with pytest.raises(ValueError, match=message):
        board.create_task(**kwargs)


def test_update_fields_and_column(board):
    task = board.create_task("Escrever relatório")

    updated = board.update_task(task["id"], {"title": "Escrever o relatório", "notes": "seção 2", "due": "", "column": "Concluídas"})

    assert updated["title"] == "Escrever o relatório" and updated["notes"] == "seção 2" and updated["due"] is None
    assert updated["column"] == "concluidas" and updated["done_at"]


def test_moving_out_of_done_clears_done_at(board):
    task = board.create_task("Pagar boleto", column="Concluídas")
    assert task["done_at"]

    assert board.move_task(task["id"], "andamento")["done_at"] is None


def test_move_to_a_position_inside_the_column(board):
    a, b, c = (board.create_task(name, column="andamento") for name in ("A", "B", "C"))
    d = board.create_task("D")

    board.move_task(d["id"], "andamento", 1)
    assert titles(board, "andamento") == ["A", "D", "B", "C"]

    board.move_task(a["id"], "andamento", 3)  # reordena dentro da mesma coluna
    assert titles(board, "andamento") == ["D", "B", "C", "A"]

    board.move_task(b["id"], "revisao")  # sem índice: no fim
    board.move_task(c["id"], "revisao", 0)
    assert titles(board, "revisao") == ["C", "B"]


def test_delete_and_clear_done(board):
    keep = board.create_task("Fica")
    board.create_task("Feita 1", column="Concluídas")
    board.create_task("Feita 2", column="Concluídas")

    assert board.clear_done() == 2
    board.delete_task(keep["id"])
    assert board.board()["tasks"] == []
    with pytest.raises(ValueError):
        board.delete_task(keep["id"])


def test_survives_a_hand_edited_file(tmp_path):
    (tmp_path / "tarefas.json").write_text(json.dumps({
        "columns": [{"id": "a", "name": "A"}],
        "tasks": [{"id": "1", "title": "ok", "column": "sumiu", "priority": "???"}, {"id": "2", "title": ""}, "lixo"],
    }), encoding="utf-8")

    data = BoardService(JsonStore(tmp_path / "tarefas.json", dict)).board()

    assert [t["id"] for t in data["tasks"]] == ["1"]
    assert data["tasks"][0]["column"] == "a" and data["tasks"][0]["priority"] == "media"


# ---- editar colunas --------------------------------------------------------------------------


def test_rename_reorder_add_and_mark_done(board):
    columns = [dict(c) for c in DEFAULT_COLUMNS]
    columns[3]["name"] = "Feitas"
    columns.append({"name": "Aprovadas", "done": True})
    columns.insert(0, columns.pop(2))  # Em revisão primeiro

    data = board.save_columns(columns)

    assert [c["name"] for c in data["columns"]] == ["Em revisão", "Planejamento", "Em andamento", "Feitas", "Aprovadas"]
    assert data["columns"][-1]["id"] == "aprovadas" and data["columns"][-1]["done"] is True


def test_deleting_a_column_moves_its_tasks(board):
    task = board.create_task("Em revisão", column="revisao")
    columns = [c for c in DEFAULT_COLUMNS if c["id"] != "revisao"]

    board.save_columns(columns, move_to="andamento")

    assert board.board()["tasks"][0]["column"] == "andamento"
    assert board.board()["tasks"][0]["id"] == task["id"]


def test_marking_a_column_done_finishes_its_tasks(board):
    task = board.create_task("Aguardando aprovação", column="revisao")
    columns = [dict(c, done=c["id"] in ("revisao", "concluidas")) for c in DEFAULT_COLUMNS]

    board.save_columns(columns)

    assert board.board()["tasks"][0]["done_at"]
    board.save_columns([dict(c) for c in DEFAULT_COLUMNS])
    assert board.board()["tasks"][0]["done_at"] is None
    assert task["id"]


@pytest.mark.parametrize(
    "columns,message",
    [([], "pelo menos uma"), ([{"name": ""}], "nome"), ([{"name": "A"}, {"name": "a"}], "duas colunas"),
     ([{"name": f"C{i}"} for i in range(13)], "No máximo")],
)
def test_invalid_columns(board, columns, message):
    with pytest.raises(ValueError, match=message):
        board.save_columns(columns)


def test_new_column_ids_do_not_clash(board):
    data = board.save_columns([*DEFAULT_COLUMNS, {"name": "Planejamento!"}])

    ids = [c["id"] for c in data["columns"]]
    assert len(ids) == len(set(ids)) and ids[-1] == "planejamento2"


# ---- ferramentas da KIRA ---------------------------------------------------------------------


@pytest.fixture
def ctx(board):
    events = []
    context = ToolContext(services={"board": board}, emit_ui=lambda channel, payload: events.append(channel))
    context.events = events
    return context


def tool(name):
    return next(t for t in board_tools.TOOLS if t.name == name)


def test_tools_create_list_move_and_delete(ctx, board):
    created = tool("tarefa_criar").handler({"titulo": "Comprar presente", "prioridade": "alta", "prazo": "2000-01-01"}, ctx)
    task_id = board.board()["tasks"][0]["id"]
    assert "Planejamento" in created.text and ctx.events == ["tasks"]

    listed = tool("tarefas_listar").handler({}, ctx).text
    assert "Comprar presente" in listed and "ATRASADA" in listed and "prioridade alta" in listed
    assert "Planejamento → Em andamento → Em revisão → Concluídas (concluída)" in listed

    tool("tarefa_atualizar").handler({"id": task_id, "coluna": "Concluídas"}, ctx)
    assert "Nenhuma tarefa pendente" in tool("tarefas_listar").handler({}, ctx).text
    assert "Comprar presente" in tool("tarefas_listar").handler({"incluir_concluidas": True}, ctx).text
    assert "ATRASADA" not in tool("tarefas_listar").handler({"coluna": "concluídas"}, ctx).text

    tool("tarefa_apagar").handler({"id": task_id}, ctx)
    assert board.board()["tasks"] == []


def test_update_without_changes_is_refused(ctx, board):
    task = board.create_task("x")
    with pytest.raises(ValueError, match="o que mudar"):
        tool("tarefa_atualizar").handler({"id": task["id"]}, ctx)


def test_deleting_needs_confirmation_and_the_rest_is_free():
    assert tool("tarefa_apagar").risk_for({}) == "confirm"
    assert {tool(n).risk_for({}) for n in ("tarefas_listar", "tarefa_criar", "tarefa_atualizar")} == {"free"}


# ---- pela API ------------------------------------------------------------------------------


def test_api_board(board):
    from app.api import Api

    assistant = MagicMock()
    assistant.board = board
    services = {name: MagicMock() for name in ("island", "settings", "notes", "music", "now_playing", "files", "storage", "system", "startup")}
    api = Api(assistant=assistant, **services)

    created = api.task_create("Estudar", "andamento", {"priority": "baixa", "tags": ["curso"]})["data"]
    assert created["column"] == "andamento" and created["priority"] == "baixa"
    assert api.task_move(created["id"], "revisao", 0)["data"]["column"] == "revisao"
    assert api.task_update(created["id"], {"notes": "cap. 3"})["data"]["notes"] == "cap. 3"
    assert not api.task_create("  ")["ok"]
    assert len(api.board_columns_save([*DEFAULT_COLUMNS, {"name": "Aprovadas", "done": True}])["data"]["columns"]) == 5
    assert api.task_delete(created["id"])["ok"] and api.board_get()["data"]["tasks"] == []
