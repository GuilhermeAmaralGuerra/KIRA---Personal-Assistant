"""Histórico da memória: o que mudou, quando, por quem e com volta atrás.

Antes de cada mudança (uma resposta da KIRA, uma edição no menu Memória, a organização semanal...)
o conteúdo dos arquivos é lido; depois, o que mudou vira uma entrada do histórico com o texto de
antes e o de depois. Assim o usuário vê exatamente o que a KIRA anotou e pode restaurar qualquer
versão anterior, inclusive depois de "Apagar toda a memória".

Fica FORA da pasta de memória (o Claude não lê o histórico): historico.json + versoes/<sha>.txt
(cada texto é guardado uma vez só, pelo conteúdo).
"""

import difflib
import hashlib
import json
import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from app.services.memory_service import ALLOWED_SUFFIXES, MemoryService

logger = logging.getLogger(__name__)

MAX_ENTRIES = 300
MAX_CAPTURE_BYTES = 8 * 1024 * 1024  # memória maior que isso: as versões param de ser guardadas
MAX_DIFF_LINES = 400
DIFF_CONTEXT = 2

# Quem mudou a memória (aparece na tela).
SOURCES = {
    "conversa": "Conversa",
    "revisao": "Revisão automática",
    "rotina": "Rotina",
    "heartbeat": "Verificação periódica",
    "voce": "Você",
    "restaurar": "Restaurado",
}


class MemoryHistory:
    def __init__(self, memory: MemoryService, folder: Path) -> None:
        self._memory = memory
        self._folder = folder
        self._blobs = folder / "versoes"
        self._file = folder / "historico.json"
        self._lock = threading.Lock()

    # ---- captura --------------------------------------------------------------------------

    def capture(self) -> dict[str, str] | None:
        """Texto de cada arquivo da memória agora (None se a memória estiver grande demais)."""
        root = self._memory.root
        if not root.exists():
            return {}
        texts: dict[str, str] = {}
        total = 0
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in ALLOWED_SUFFIXES:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            total += len(text)
            if total > MAX_CAPTURE_BYTES:
                logger.warning("Memória grande demais para guardar versões (%s bytes)", total)
                return None
            texts[path.relative_to(root).as_posix()] = text
        return texts

    def record(self, before: dict[str, str] | None, source: str, label: str = "") -> dict[str, Any] | None:
        """Compara `before` com a memória de agora e guarda o que mudou. Devolve a entrada (ou None)."""
        if before is None:
            return None
        after = self.capture()
        if after is None:
            return None
        changes = []
        for path in sorted(set(before) | set(after)):
            old, new = before.get(path), after.get(path)
            if old == new:
                continue
            added, removed = _count_changes(old or "", new or "")
            changes.append({
                "path": path,
                "change": "criado" if old is None else "apagado" if new is None else "alterado",
                "before": self._store_blob(old),
                "after": self._store_blob(new),
                "added": added,
                "removed": removed,
            })
        if not changes:
            return None
        entry = {
            "id": uuid.uuid4().hex[:12],
            "at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": source if source in SOURCES else "conversa",
            "label": (label or "").strip()[:120],
            "changes": changes,
        }
        with self._lock:
            entries = [entry, *self._read()]
            kept, dropped = entries[:MAX_ENTRIES], entries[MAX_ENTRIES:]
            self._write(kept)
            if dropped:
                self._prune(kept)
        return _public(entry)

    # ---- consulta -------------------------------------------------------------------------

    def entries(self, limit: int = 100, path: str | None = None) -> list[dict[str, Any]]:
        """Mais recentes primeiro; com `path`, só as entradas que mexeram nesse arquivo."""
        with self._lock:
            items = self._read()
        if path:
            items = [e for e in items if any(c["path"] == path for c in e["changes"])]
        return [_public(e) for e in items[: max(1, min(int(limit), MAX_ENTRIES))]]

    def diff(self, entry_id: str, path: str) -> dict[str, Any]:
        """Antes × depois de um arquivo numa entrada, linha a linha (trechos iguais longos ficam recolhidos)."""
        change = self._find(entry_id, path)
        before = self._load_blob(change["before"])
        after = self._load_blob(change["after"])
        return {
            "path": path,
            "change": change["change"],
            "lines": diff_lines(before or "", after or ""),
            "can_restore": True,
        }

    def restore(self, entry_id: str, path: str) -> dict[str, Any] | None:
        """Volta o arquivo para como estava ANTES dessa mudança (se não existia, apaga)."""
        change = self._find(entry_id, path)
        before = self._load_blob(change["before"])
        if change["before"] is not None and before is None:
            raise ValueError("Essa versão não está mais guardada.")
        snapshot = self.capture()
        if before is None:
            self._memory.delete(path)
        else:
            self._memory.write(path, before)
        return self.record(snapshot, "restaurar", f"{path} (versão de {_short_date(self._entry_at(entry_id))})")

    def clear(self) -> None:
        with self._lock:
            self._write([])
            self._prune([])

    # ---- internos -------------------------------------------------------------------------

    def _find(self, entry_id: str, path: str) -> dict[str, Any]:
        with self._lock:
            entry = next((e for e in self._read() if e["id"] == entry_id), None)
        change = next((c for c in (entry or {}).get("changes", []) if c["path"] == path), None)
        if change is None:
            raise ValueError("Essa mudança não está mais no histórico.")
        return change

    def _entry_at(self, entry_id: str) -> str:
        with self._lock:
            return next((e["at"] for e in self._read() if e["id"] == entry_id), "")

    def _store_blob(self, text: str | None) -> str | None:
        if text is None:
            return None
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:32]
        path = self._blobs / f"{digest}.txt"
        if not path.exists():
            self._blobs.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return digest

    def _load_blob(self, digest: str | None) -> str | None:
        if digest is None:
            return None
        try:
            return (self._blobs / f"{digest}.txt").read_text(encoding="utf-8")
        except OSError:
            return None

    def _prune(self, kept: list[dict[str, Any]]) -> None:
        """Apaga as versões que nenhuma entrada usa mais."""
        used = {c[key] for e in kept for c in e["changes"] for key in ("before", "after") if c.get(key)}
        if not self._blobs.exists():
            return
        for blob in self._blobs.glob("*.txt"):
            if blob.stem not in used:
                try:
                    blob.unlink()
                except OSError:
                    pass

    def _read(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(data, list):
            return []
        return [e for e in data if isinstance(e, dict) and isinstance(e.get("changes"), list) and isinstance(e.get("id"), str)]

    def _write(self, entries: list[dict[str, Any]]) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        temporary = self._file.with_suffix(".tmp")
        temporary.write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self._file)


def _public(entry: dict[str, Any]) -> dict[str, Any]:
    """Entrada para a tela (sem os identificadores internos das versões)."""
    return {
        "id": entry["id"],
        "at": entry["at"],
        "source": entry["source"],
        "source_label": SOURCES.get(entry["source"], "Conversa"),
        "label": entry.get("label", ""),
        "changes": [
            {"path": c["path"], "change": c["change"], "added": c.get("added", 0), "removed": c.get("removed", 0)}
            for c in entry["changes"]
        ],
    }


def _count_changes(old: str, new: str) -> tuple[int, int]:
    added = removed = 0
    for line in difflib.ndiff(old.splitlines(), new.splitlines()):
        if line.startswith("+ "):
            added += 1
        elif line.startswith("- "):
            removed += 1
    return added, removed


def diff_lines(old: str, new: str) -> list[dict[str, Any]]:
    """[{kind: same|add|del|gap, text}] com no máximo DIFF_CONTEXT linhas iguais em volta de cada mudança."""
    old_lines, new_lines = old.splitlines(), new.splitlines()
    result: list[dict[str, Any]] = []
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        if tag == "equal":
            same = old_lines[a1:a2]
            first, last = a1 == 0, a2 == len(old_lines)
            head = [] if first else same[:DIFF_CONTEXT]
            tail = [] if last else same[-DIFF_CONTEXT:]
            if len(same) <= len(head) + len(tail) + 1:
                result += [{"kind": "same", "text": t} for t in same]
            else:
                result += [{"kind": "same", "text": t} for t in head]
                result.append({"kind": "gap", "text": f"{len(same) - len(head) - len(tail)} linhas iguais"})
                result += [{"kind": "same", "text": t} for t in tail]
            continue
        result += [{"kind": "del", "text": t} for t in old_lines[a1:a2]]
        result += [{"kind": "add", "text": t} for t in new_lines[b1:b2]]
    if len(result) > MAX_DIFF_LINES:
        result = result[:MAX_DIFF_LINES] + [{"kind": "gap", "text": "… (diferença longa, cortada)"}]
    return result


def _short_date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d/%m %H:%M")
    except ValueError:
        return "antes"
