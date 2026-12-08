"""Varredura de uso de disco: soma o tamanho de cada pasta e guarda os maiores arquivos.

Genérico e sem estado: quem chama decide onde guardar o resultado e quando parar.
"""

import heapq
import os
import stat
import time
from collections.abc import Callable
from dataclasses import dataclass, field

# Pausa curtíssima a cada N entradas: a varredura roda numa thread Python e, sem isso,
# disputaria o processador com a animação da ilha.
YIELD_EVERY = 1500
YIELD_SECONDS = 0.001


@dataclass
class DirNode:
    name: str
    size: int = 0  # soma de tudo dentro (arquivos + subpastas)
    files: int = 0  # quantidade de arquivos dentro (recursivo)
    children: dict[str, "DirNode"] = field(default_factory=dict)  # chave: nome normalizado

    def child(self, name: str) -> "DirNode | None":
        return self.children.get(os.path.normcase(name))


@dataclass(frozen=True)
class FileInfo:
    path: str
    size: int


@dataclass
class ScanProgress:
    files: int = 0
    bytes: int = 0
    skipped: int = 0  # pastas sem permissão ou inacessíveis


@dataclass
class ScanResult:
    root: DirNode
    largest_files: list[FileInfo]
    progress: ScanProgress


class ScanCancelled(Exception):
    pass


def scan_tree(
    root_path: str,
    should_stop: Callable[[], bool] = lambda: False,
    progress: ScanProgress | None = None,
    top_files: int = 100,
) -> ScanResult:
    """Varre `root_path` inteira. `progress` é atualizado durante a varredura."""
    progress = progress or ScanProgress()
    largest: list[tuple[int, str]] = []  # heap mínimo com os maiores arquivos
    seen = 0

    def visit(path: str, node: DirNode) -> None:
        nonlocal seen
        try:
            entries = list(os.scandir(path))
        except OSError:
            progress.skipped += 1
            return
        for entry in entries:
            seen += 1
            if seen % YIELD_EVERY == 0:
                if should_stop():
                    raise ScanCancelled
                time.sleep(YIELD_SECONDS)
            try:
                if _is_link(entry):
                    continue  # atalhos/junctions apontam para outro lugar (ou criam laços)
                if entry.is_dir(follow_symlinks=False):
                    child = DirNode(entry.name)
                    node.children[os.path.normcase(entry.name)] = child
                    visit(entry.path, child)
                    node.size += child.size
                    node.files += child.files
                else:
                    size = entry.stat(follow_symlinks=False).st_size
                    node.size += size
                    node.files += 1
                    progress.files += 1
                    progress.bytes += size
                    _keep_largest(largest, size, entry.path, top_files)
            except OSError:
                progress.skipped += 1

    root = DirNode(os.path.basename(root_path.rstrip("\\/")) or root_path)
    visit(root_path, root)
    files = [FileInfo(path, size) for size, path in sorted(largest, reverse=True)]
    return ScanResult(root=root, largest_files=files, progress=progress)


def _is_link(entry: os.DirEntry[str]) -> bool:
    if entry.is_symlink():
        return True
    try:
        attributes = getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
    except OSError:
        return False
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _keep_largest(heap: list[tuple[int, str]], size: int, path: str, limit: int) -> None:
    if len(heap) < limit:
        heapq.heappush(heap, (size, path))
    elif size > heap[0][0]:
        heapq.heapreplace(heap, (size, path))
