"""Onde está o espaço ocupado: unidades de disco e análise das maiores pastas/arquivos.

A análise roda em segundo plano (pode levar de segundos a minutos) e o resultado fica
guardado: navegar para dentro de uma pasta já analisada é instantâneo.
"""

import os
import threading
import time
from pathlib import Path
from typing import Any, Literal

import psutil

from app.utils.disk_scanner import DirNode, ScanCancelled, ScanProgress, ScanResult, scan_tree

Status = Literal["idle", "scanning", "done", "cancelled", "error"]

MAX_CHILDREN = 200
LARGEST_FILES_SHOWN = 15


class StorageService:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._status: Status = "idle"
        self._root_path: str | None = None
        self._progress = ScanProgress()
        self._result: ScanResult | None = None
        self._started_at = 0.0
        self._finished_at = 0.0
        self._error: str | None = None
        self._cancel = threading.Event()

    # ---- unidades ----------------------------------------------------------------------

    def drives(self) -> list[dict[str, Any]]:
        drives = []
        for partition in psutil.disk_partitions(all=False):
            # Unidades de CD vazias e de rede podem travar ou falhar: só discos locais.
            if "cdrom" in partition.opts or "remote" in partition.opts or not partition.fstype:
                continue
            try:
                usage = psutil.disk_usage(partition.mountpoint)
            except OSError:
                continue
            drives.append(
                {
                    "path": partition.mountpoint,
                    "label": partition.mountpoint.rstrip("\\"),
                    "total": usage.total,
                    "used": usage.used,
                    "free": usage.free,
                    "percent": usage.percent,
                }
            )
        return drives

    # ---- análise -------------------------------------------------------------------------

    def start_scan(self, path: str) -> dict[str, Any]:
        root = _existing_directory(path)
        with self._lock:
            if self._status == "scanning":
                if self._root_path == root:
                    return self._status_dict()
                self._cancel.set()  # troca de pasta: cancela a análise anterior
            self._cancel = threading.Event()
            self._status = "scanning"
            self._root_path = root
            self._progress = ScanProgress()
            self._result = None
            self._error = None
            self._started_at = time.monotonic()
            cancel, progress = self._cancel, self._progress
        threading.Thread(target=self._run, args=(root, cancel, progress), name="storage-scan", daemon=True).start()
        return self.status()

    def cancel_scan(self) -> dict[str, Any]:
        self._cancel.set()
        return self.status()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return self._status_dict()

    def folder(self, path: str) -> dict[str, Any]:
        """Conteúdo de uma pasta dentro da análise concluída, do maior para o menor."""
        with self._lock:
            result, root_path = self._result, self._root_path
        if result is None or root_path is None:
            raise ValueError("Nenhuma análise concluída. Clique em Analisar.")
        node, resolved = _find_node(result.root, root_path, path)
        if node is None:
            raise ValueError("Esta pasta não faz parte da análise atual.")

        children = sorted(node.children.values(), key=lambda child: child.size, reverse=True)
        loose_files = node.size - sum(child.size for child in children)
        prefix = os.path.normcase(resolved.rstrip("\\/") + os.sep)
        largest = [f for f in result.largest_files if os.path.normcase(f.path).startswith(prefix)]
        return {
            "root": root_path,
            "path": resolved,
            "size": node.size,
            "files": node.files,
            "loose_files_size": max(loose_files, 0),
            "children": [
                {"name": c.name, "path": os.path.join(resolved, c.name), "size": c.size, "files": c.files}
                for c in children[:MAX_CHILDREN]
            ],
            "largest_files": [
                {"name": os.path.basename(f.path), "path": f.path, "size": f.size}
                for f in largest[:LARGEST_FILES_SHOWN]
            ],
        }

    # ---- internos ------------------------------------------------------------------------

    def _run(self, root: str, cancel: threading.Event, progress: ScanProgress) -> None:
        try:
            result = scan_tree(root, should_stop=cancel.is_set, progress=progress)
            outcome: Status = "done"
            error = None
        except ScanCancelled:
            result, outcome, error = None, "cancelled", None
        except Exception as exc:  # noqa: BLE001 - qualquer falha vira mensagem na tela
            result, outcome, error = None, "error", str(exc)
        with self._lock:
            if self._cancel is not cancel:
                return  # uma análise mais nova assumiu
            self._result = result
            self._status = outcome
            self._error = error
            self._finished_at = time.monotonic()

    def _status_dict(self) -> dict[str, Any]:
        end = time.monotonic() if self._status == "scanning" else self._finished_at
        return {
            "status": self._status,
            "root": self._root_path,
            "files": self._progress.files,
            "bytes": self._progress.bytes,
            "skipped": self._progress.skipped,
            "elapsed_seconds": round(max(end - self._started_at, 0), 1) if self._started_at else 0,
            "error": self._error,
        }


def _existing_directory(path: str) -> str:
    directory = Path(path).expanduser()
    if not directory.is_dir():
        raise ValueError("Pasta não encontrada.")
    return str(directory.resolve())


def _find_node(root: DirNode, root_path: str, path: str) -> tuple[DirNode | None, str]:
    target = str(Path(path).expanduser().resolve())
    try:
        relative = os.path.relpath(target, root_path)
    except ValueError:  # outra unidade de disco
        return None, target
    if relative == ".":
        return root, root_path
    if relative.startswith(".."):
        return None, target
    node: DirNode | None = root
    for part in Path(relative).parts:
        node = node.child(part) if node else None
    return node, target
