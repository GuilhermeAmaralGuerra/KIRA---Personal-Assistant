"""Quadro de tarefas (menu Tarefas): colunas como "Planejamento → Em andamento → Em revisão → Concluídas".

Salvo em tarefas.json na pasta de dados. As colunas são do usuário: renomear, criar, apagar e
reordenar. Uma coluna marcada como "concluída" (done) conta como tarefa terminada (não atrasa,
some das pendentes). A ordem das tarefas dentro de cada coluna é a ordem da lista.
"""

import re
import threading
import unicodedata
import uuid
from datetime import date, datetime
from typing import Any

from app.utils.json_store import JsonStore

DEFAULT_COLUMNS = [
    {"id": "planejamento", "name": "Planejamento", "done": False},
    {"id": "andamento", "name": "Em andamento", "done": False},
    {"id": "revisao", "name": "Em revisão", "done": False},
    {"id": "concluidas", "name": "Concluídas", "done": True},
]
PRIORITIES = ("baixa", "media", "alta")
MAX_COLUMNS = 12
MAX_TASKS = 1000
MAX_TITLE = 200
MAX_NOTES = 4000
MAX_TAGS = 8
MAX_TAG = 30
MAX_COLUMN_NAME = 40
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class BoardService:
    def __init__(self, store: JsonStore) -> None:
        self._store = store
        self._lock = threading.Lock()

    # ---- leitura -------------------------------------------------------------------------

    def board(self) -> dict[str, Any]:
        with self._lock:
            return self._read()

    def find_column(self, name_or_id: str) -> dict[str, Any]:
        """Coluna pelo id ou pelo nome (sem diferenciar maiúsculas) — o Claude costuma usar o nome."""
        key = (name_or_id or "").strip().lower()
        columns = self.board()["columns"]
        for column in columns:
            if column["id"] == key or column["name"].lower() == key:
                return column
        names = ", ".join(c["name"] for c in columns)
        raise ValueError(f"Coluna não encontrada: {name_or_id}. Colunas: {names}.")

    # ---- tarefas --------------------------------------------------------------------------

    def create_task(
        self,
        title: str,
        column: str | None = None,
        notes: str = "",
        priority: str = "media",
        due: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            if len(data["tasks"]) >= MAX_TASKS:
                raise ValueError(f"O quadro chegou ao limite de {MAX_TASKS} tarefas. Apague as antigas.")
            column_id = self._column_id(data, column) if column else data["columns"][0]["id"]
            now = _now()
            task = {
                "id": uuid.uuid4().hex[:10],
                "title": _title(title),
                "notes": _notes(notes),
                "column": column_id,
                "priority": _priority(priority),
                "due": _due(due),
                "tags": _tags(tags),
                "created_at": now,
                "updated_at": now,
                "done_at": now if self._is_done(data, column_id) else None,
            }
            data["tasks"].append(task)
            self._write(data)
            return task

    def update_task(self, task_id: str, changes: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(changes, dict):
            raise ValueError("Alterações inválidas.")
        with self._lock:
            data = self._read()
            task = _find(data["tasks"], task_id)
            if "title" in changes:
                task["title"] = _title(changes["title"])
            if "notes" in changes:
                task["notes"] = _notes(changes["notes"])
            if "priority" in changes:
                task["priority"] = _priority(changes["priority"])
            if "due" in changes:
                task["due"] = _due(changes["due"])
            if "tags" in changes:
                task["tags"] = _tags(changes["tags"])
            if "column" in changes:
                self._set_column(data, task, self._column_id(data, changes["column"]))
            task["updated_at"] = _now()
            self._write(data)
            return task

    def move_task(self, task_id: str, column: str, index: int | None = None) -> dict[str, Any]:
        """Leva a tarefa para a coluna, na posição `index` entre as tarefas dela (None = no fim)."""
        with self._lock:
            data = self._read()
            task = _find(data["tasks"], task_id)
            column_id = self._column_id(data, column)
            self._set_column(data, task, column_id)
            task["updated_at"] = _now()
            others = [t for t in data["tasks"] if t is not task]
            in_column = [t for t in others if t["column"] == column_id]
            position = len(in_column) if index is None else max(0, min(int(index), len(in_column)))
            if position < len(in_column):
                insert_at = others.index(in_column[position])
            elif in_column:
                insert_at = others.index(in_column[-1]) + 1
            else:
                insert_at = len(others)
            others.insert(insert_at, task)
            data["tasks"] = others
            self._write(data)
            return task

    def delete_task(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            data = self._read()
            task = _find(data["tasks"], task_id)
            data["tasks"] = [t for t in data["tasks"] if t is not task]
            self._write(data)
            return task

    def clear_done(self) -> int:
        """Apaga as tarefas das colunas concluídas (botão "Limpar concluídas")."""
        with self._lock:
            data = self._read()
            done = {c["id"] for c in data["columns"] if c["done"]}
            before = len(data["tasks"])
            data["tasks"] = [t for t in data["tasks"] if t["column"] not in done]
            self._write(data)
            return before - len(data["tasks"])

    # ---- colunas --------------------------------------------------------------------------

    def save_columns(self, columns: list[dict[str, Any]], move_to: str | None = None) -> dict[str, Any]:
        """Salva as colunas como a tela mandou (ordem, nomes, "concluída", novas e apagadas).

        Colunas apagadas que ainda têm tarefas: as tarefas vão para `move_to` (ou a 1ª coluna).
        """
        if not isinstance(columns, list) or not columns:
            raise ValueError("O quadro precisa de pelo menos uma coluna.")
        if len(columns) > MAX_COLUMNS:
            raise ValueError(f"No máximo {MAX_COLUMNS} colunas.")
        with self._lock:
            data = self._read()
            existing = {c["id"] for c in data["columns"]}
            clean: list[dict[str, Any]] = []
            names: set[str] = set()
            for raw in columns:
                if not isinstance(raw, dict):
                    raise ValueError("Coluna inválida.")
                name = str(raw.get("name") or "").strip()
                if not name:
                    raise ValueError("Toda coluna precisa de um nome.")
                if len(name) > MAX_COLUMN_NAME:
                    raise ValueError(f"O nome da coluna pode ter no máximo {MAX_COLUMN_NAME} caracteres.")
                if name.lower() in names:
                    raise ValueError(f"Há duas colunas chamadas \"{name}\".")
                names.add(name.lower())
                column_id = str(raw.get("id") or "")
                if column_id not in existing or column_id in {c["id"] for c in clean}:
                    column_id = _new_column_id(name, {c["id"] for c in clean} | existing)
                clean.append({"id": column_id, "name": name, "done": bool(raw.get("done"))})
            kept = {c["id"] for c in clean}
            target = move_to if move_to in kept else clean[0]["id"]
            for task in data["tasks"]:
                if task["column"] not in kept:
                    task["column"] = target
            data["columns"] = clean
            for task in data["tasks"]:  # coluna passou (ou deixou) de ser "concluída"
                done = self._is_done(data, task["column"])
                if done and not task.get("done_at"):
                    task["done_at"] = _now()
                elif not done:
                    task["done_at"] = None
            self._write(data)
            return data

    # ---- internos ------------------------------------------------------------------------

    def _set_column(self, data: dict[str, Any], task: dict[str, Any], column_id: str) -> None:
        if task["column"] == column_id:
            return
        task["column"] = column_id
        task["done_at"] = _now() if self._is_done(data, column_id) else None

    def _column_id(self, data: dict[str, Any], column: str) -> str:
        key = str(column or "").strip().lower()
        for item in data["columns"]:
            if item["id"] == key or item["name"].lower() == key:
                return item["id"]
        raise ValueError(f"Coluna não encontrada: {column}. Colunas: {', '.join(c['name'] for c in data['columns'])}.")

    @staticmethod
    def _is_done(data: dict[str, Any], column_id: str) -> bool:
        return any(c["id"] == column_id and c["done"] for c in data["columns"])

    def _read(self) -> dict[str, Any]:
        raw = self._store.read()
        raw = raw if isinstance(raw, dict) else {}
        columns = [
            {"id": str(c["id"]), "name": str(c.get("name") or c["id"])[:MAX_COLUMN_NAME], "done": bool(c.get("done"))}
            for c in raw.get("columns") or []
            if isinstance(c, dict) and c.get("id")
        ][:MAX_COLUMNS] or [dict(c) for c in DEFAULT_COLUMNS]
        ids = {c["id"] for c in columns}
        tasks = []
        for task in raw.get("tasks") or []:
            if not isinstance(task, dict) or not task.get("id") or not str(task.get("title") or "").strip():
                continue
            task.setdefault("notes", "")
            task.setdefault("tags", [])
            task.setdefault("due", None)
            task.setdefault("done_at", None)
            task["priority"] = task.get("priority") if task.get("priority") in PRIORITIES else "media"
            if task.get("column") not in ids:
                task["column"] = columns[0]["id"]  # coluna sumiu (arquivo editado à mão)
            tasks.append(task)
        return {"columns": columns, "tasks": tasks}

    def _write(self, data: dict[str, Any]) -> None:
        self._store.write({"columns": data["columns"], "tasks": data["tasks"]})


# ---- validação -------------------------------------------------------------------------------


def _find(tasks: list[dict[str, Any]], task_id: str) -> dict[str, Any]:
    for task in tasks:
        if task["id"] == task_id:
            return task
    raise ValueError("Tarefa não encontrada.")


def _title(value: Any) -> str:
    title = " ".join(str(value or "").split())
    if not title:
        raise ValueError("Dê um título para a tarefa.")
    if len(title) > MAX_TITLE:
        raise ValueError(f"O título pode ter no máximo {MAX_TITLE} caracteres.")
    return title


def _notes(value: Any) -> str:
    notes = str(value or "").strip()
    if len(notes) > MAX_NOTES:
        raise ValueError(f"As anotações podem ter no máximo {MAX_NOTES} caracteres.")
    return notes


def _priority(value: Any) -> str:
    priority = str(value or "media").strip().lower().replace("é", "e")
    if priority not in PRIORITIES:
        raise ValueError("Prioridade: baixa, media ou alta.")
    return priority


def _due(value: Any) -> str | None:
    if value in (None, ""):
        return None
    text = str(value).strip()[:10]
    if not _DATE.match(text):
        raise ValueError("Prazo no formato AAAA-MM-DD.")
    try:
        date.fromisoformat(text)
    except ValueError:
        raise ValueError("Essa data não existe.") from None
    return text


def _tags(value: Any) -> list[str]:
    if value in (None, ""):
        return []
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list):
        raise ValueError("Etiquetas: uma lista de textos.")
    tags = list(dict.fromkeys(str(tag).strip().lower()[:MAX_TAG] for tag in value if str(tag).strip()))
    if len(tags) > MAX_TAGS:
        raise ValueError(f"No máximo {MAX_TAGS} etiquetas por tarefa.")
    return tags


def _new_column_id(name: str, taken: set[str]) -> str:
    base = "".join(c for c in unicodedata.normalize("NFKD", name.lower()) if c.isalnum() and not unicodedata.combining(c))[:20] or "coluna"
    candidate, counter = base, 2
    while candidate in taken:
        candidate, counter = f"{base}{counter}", counter + 1
    return candidate
