"""Visões da memória calculadas em Python puro, sem IA e sem gastar o plano.

- mapa (grafo): arquivos e seus assuntos (títulos "## ...") viram nós; links [..](..) entre arquivos,
  e menções a um assunto ou arquivo dentro de outro, viram ligações;
- saúde: tamanho do índice, arquivos fora do índice, links quebrados, JSON com erro, arquivos vazios
  ou grandes demais e diários antigos para consolidar, com o que dá para arrumar sozinho.
"""

import json
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.services.memory_service import ALLOWED_SUFFIXES, INDEX_FILE, INDEX_PROMPT_LIMIT, MemoryService, fold

MAX_NODES = 400
MAX_EDGES = 1200
MAX_TOPICS_PER_FILE = 25
MIN_TOPIC_LENGTH = 3
BIG_FILE_BYTES = 16 * 1024
OLD_DIARY_DAYS = 60
EMPTY_MARKERS = ("(nada ainda)",)
# Pastas cujos arquivos não precisam estar no índice (o índice cita a pasta).
UNINDEXED_FOLDERS = ("diario/", "dados/")

_LINK = re.compile(r"\[[^\]]*\]\(([^)\s#]+)(?:#[^)]*)?\)")
_HEADING = re.compile(r"^(#{2,3})\s+(.+?)\s*#*\s*$")
_DIARY = re.compile(r"^diario/(\d{4}-\d{2}-\d{2})\.md$")
_GENERIC_TOPICS = {"fatos rapidos", "arquivos", "notas", "observacoes", "geral", "outros", "resumo", "detalhes"}


def _files(memory: MemoryService) -> dict[str, str]:
    memory.ensure_initialized()
    texts: dict[str, str] = {}
    for path in sorted(memory.root.rglob("*")):
        if path.is_file() and path.suffix.lower() in ALLOWED_SUFFIXES:
            try:
                texts[path.relative_to(memory.root).as_posix()] = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
    return texts


def _resolve_link(source: str, target: str) -> str | None:
    """Link relativo de um arquivo da memória → caminho dentro da memória (ou None se for externo)."""
    if "://" in target or target.startswith(("mailto:", "/")):
        return None
    parts = [p for p in source.split("/")[:-1]]
    for piece in target.replace("\\", "/").split("/"):
        if piece in ("", "."):
            continue
        if piece == "..":
            if not parts:
                return None
            parts.pop()
        else:
            parts.append(piece)
    return "/".join(parts) if parts else None


def _topics(path: str, text: str) -> list[str]:
    """Assuntos de um arquivo: títulos ## / ### (.md) ou nomes de rotinas (rotinas.json)."""
    if path.endswith(".json"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return []
        items = data.get("rotinas") if isinstance(data, dict) else None
        return [str(r["nome"]).strip() for r in items or [] if isinstance(r, dict) and isinstance(r.get("nome"), str)][:MAX_TOPICS_PER_FILE]
    found = []
    for line in text.splitlines():
        match = _HEADING.match(line.strip())
        if match:
            title = match.group(2).strip().strip("*").strip()
            if len(title) >= MIN_TOPIC_LENGTH and fold(title) not in _GENERIC_TOPICS:
                found.append(title[:60])
    return list(dict.fromkeys(found))[:MAX_TOPICS_PER_FILE]


def _group(path: str) -> str:
    if path == INDEX_FILE:
        return "indice"
    if "/" in path:
        return path.split("/", 1)[0]
    return "raiz"


def graph(memory: MemoryService) -> dict[str, Any]:
    """Nós (arquivos e assuntos) e ligações (contém, link, menção) para o "mapa da memória"."""
    texts = _files(memory)
    folded = {path: fold(text) for path, text in texts.items()}
    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str]] = set()

    def connect(source: str, target: str, kind: str) -> None:
        key = (min(source, target), max(source, target))
        if source == target or key in seen_edges or len(edges) >= MAX_EDGES:
            return
        seen_edges.add(key)
        edges.append({"source": source, "target": target, "kind": kind})

    topics: dict[str, tuple[str, str]] = {}  # id do assunto → (arquivo, título dobrado)
    for path, text in texts.items():
        if len(nodes) >= MAX_NODES:
            break
        name = path.rsplit("/", 1)[-1]
        nodes.append({
            "id": path,
            "kind": "file",
            "label": name.rsplit(".", 1)[0],
            "path": path,
            "group": _group(path),
            "size": len(text.encode("utf-8")),
        })
        for title in _topics(path, text):
            if len(nodes) >= MAX_NODES:
                break
            topic_id = f"{path}#{fold(title)}"
            nodes.append({"id": topic_id, "kind": "topic", "label": title, "path": path, "group": _group(path), "size": 0})
            topics[topic_id] = (path, fold(title))
            connect(path, topic_id, "contem")

    file_ids = {n["id"] for n in nodes if n["kind"] == "file"}
    # Links entre arquivos.
    for path, text in texts.items():
        if path not in file_ids:
            continue
        for match in _LINK.finditer(text):
            target = _resolve_link(path, match.group(1))
            if target in file_ids:
                connect(path, target, "link")
    # Menções: o nome de um assunto (ex.: uma pessoa) ou de um arquivo de projeto aparece em outro arquivo.
    for topic_id, (owner, title) in topics.items():
        for path, text in folded.items():
            if path != owner and path in file_ids and _mentions(text, title):
                connect(path, topic_id, "mencao")
    for target in file_ids:
        stem = fold(target.rsplit("/", 1)[-1].rsplit(".", 1)[0].replace("-", " ").replace("_", " "))
        if len(stem) < 4 or target == INDEX_FILE or target.startswith("diario/"):
            continue
        for path, text in folded.items():
            if path != target and path in file_ids and _mentions(text, stem):
                connect(path, target, "mencao")

    degree: dict[str, int] = {}
    for edge in edges:
        for key in ("source", "target"):
            degree[edge[key]] = degree.get(edge[key], 0) + 1
    for node in nodes:
        node["degree"] = degree.get(node["id"], 0)
    return {"nodes": nodes, "edges": edges, "truncated": len(nodes) >= MAX_NODES or len(edges) >= MAX_EDGES}


def _mentions(text: str, term: str) -> bool:
    """`term` aparece em `text` como palavra inteira (os dois já sem acento e minúsculos)."""
    start = text.find(term)
    while start != -1:
        before = text[start - 1] if start > 0 else " "
        after = text[start + len(term)] if start + len(term) < len(text) else " "
        if not before.isalnum() and not after.isalnum():
            return True
        start = text.find(term, start + 1)
    return False


def health(memory: MemoryService, today: date | None = None) -> dict[str, Any]:
    """Números da memória e problemas encontrados (cada um com uma sugestão e, às vezes, conserto automático)."""
    today = today or date.today()
    texts = _files(memory)
    index = texts.get(INDEX_FILE, "")
    index_folded = fold(index)
    issues: list[dict[str, Any]] = []

    def issue(kind: str, severity: str, message: str, paths: list[str], fix: str | None = None) -> None:
        if paths or kind == "index_size":
            issues.append({"kind": kind, "severity": severity, "message": message, "paths": paths[:30], "fix": fix})

    # Índice: vai em toda conversa; grande demais é cortado.
    index_ratio = len(index.strip()) / INDEX_PROMPT_LIMIT
    if index_ratio > 1:
        issue("index_size", "danger", "O índice passou do limite e está sendo cortado nas conversas. Peça para a KIRA organizar a memória.", [INDEX_FILE])
    elif index_ratio > 0.75:
        issue("index_size", "warn", "O índice está ficando grande (vai junto em toda conversa). Vale organizar.", [INDEX_FILE])

    # Arquivos que o índice não cita (a KIRA não sabe que existem).
    missing = []
    for path in texts:
        if path == INDEX_FILE or path.startswith(UNINDEXED_FOLDERS) or path == "dados/rotinas.json":
            continue
        name = path.rsplit("/", 1)[-1]
        if fold(path) not in index_folded and fold(name) not in index_folded:
            missing.append(path)
    issue("not_indexed", "warn", "Arquivos fora do índice: a KIRA pode não lembrar que eles existem.", missing, fix="index_missing")

    # Links quebrados.
    broken = []
    for path, text in texts.items():
        for match in _LINK.finditer(text):
            target = _resolve_link(path, match.group(1))
            if target is not None and Path(target).suffix.lower() in ALLOWED_SUFFIXES and target not in texts:
                broken.append(f"{path} → {match.group(1)}")
    issue("broken_links", "warn", "Links para arquivos que não existem mais.", broken)

    invalid = []
    for path, text in texts.items():
        if path.endswith(".json"):
            try:
                json.loads(text)
            except json.JSONDecodeError:
                invalid.append(path)
    issue("invalid_json", "danger", "JSON com erro: a KIRA não consegue ler. Abra e corrija (ou restaure pelo Histórico).", invalid)

    empty = [p for p, t in texts.items() if p.endswith(".md") and p != INDEX_FILE and _is_empty(t)]
    issue("empty", "info", "Arquivos ainda vazios (normal no começo; a KIRA preenche conforme conversa).", empty)

    big = [p for p, t in texts.items() if len(t.encode("utf-8")) > BIG_FILE_BYTES]
    issue("big", "info", "Arquivos grandes: ler inteiros gasta mais do plano. A organização pode dividir ou resumir.", big)

    diary_days = sorted(d for p in texts if (d := _diary_date(p)))
    old_diaries = [f"diario/{d.isoformat()}.md" for d in diary_days if (today - d).days > OLD_DIARY_DAYS]
    issue("old_diary", "info", f"Diários com mais de {OLD_DIARY_DAYS} dias: a organização pode resumir por mês.", old_diaries)

    folders: dict[str, int] = {}
    for path in texts:
        group = _group(path)
        folders[group] = folders.get(group, 0) + 1
    words = sum(len(t.split()) for p, t in texts.items() if p.endswith(".md"))
    topics = sum(len(_topics(p, t)) for p, t in texts.items())
    score = 100
    for item in issues:
        score -= {"danger": 25, "warn": 10, "info": 2}[item["severity"]] if item["kind"] != "empty" else 0
    return {
        "score": max(0, min(100, score)),
        "stats": {
            "files": len(texts),
            "words": words,
            "topics": topics,
            "folders": folders,
            "index_chars": len(index.strip()),
            "index_limit": INDEX_PROMPT_LIMIT,
            "diary_days": len(diary_days),
            "first_diary": diary_days[0].isoformat() if diary_days else None,
            "last_diary": diary_days[-1].isoformat() if diary_days else None,
        },
        "issues": issues,
    }


def index_missing(memory: MemoryService) -> int:
    """Conserto automático: acrescenta ao índice os arquivos que ele não cita. Devolve quantos."""
    report = health(memory)
    missing = next((i["paths"] for i in report["issues"] if i["kind"] == "not_indexed"), [])
    if not missing:
        return 0
    index_path = memory.root / INDEX_FILE
    text = index_path.read_text(encoding="utf-8", errors="replace")
    lines = [f"- [{p}]({p}) — {_title(memory.root / p)}" for p in missing]
    marker = "## Fatos rápidos"
    block = "\n".join(lines) + "\n"
    if marker in text:
        head, tail = text.split(marker, 1)
        text = head.rstrip("\n") + "\n" + block + "\n" + marker + tail
    else:
        text = text.rstrip("\n") + "\n" + block
    memory.write(INDEX_FILE, text)
    return len(missing)


def _title(path: Path) -> str:
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("# "):
                return line[2:].strip()[:60]
    except OSError:
        pass
    return path.stem.replace("-", " ")


def _is_empty(text: str) -> bool:
    body = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")]
    return not body or all(line in EMPTY_MARKERS for line in body)


def _diary_date(path: str) -> date | None:
    match = _DIARY.match(path)
    if not match:
        return None
    try:
        return datetime.strptime(match.group(1), "%Y-%m-%d").date()
    except ValueError:
        return None
