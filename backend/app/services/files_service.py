"""Navegação, busca e abertura de arquivos do usuário."""

import os
import stat
import subprocess
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

SEARCH_LIMIT = 100
SEARCH_TIMEOUT_SECONDS = 3.0


@dataclass(frozen=True)
class QuickFolder:
    id: str
    label: str
    path: str


@dataclass(frozen=True)
class FileEntry:
    name: str
    path: str
    is_dir: bool
    size: int
    modified: float
    extension: str


class FilesService:
    def __init__(self, quick_folders: list[QuickFolder]) -> None:
        self._quick_folders = quick_folders

    def quick_folders(self) -> list[dict[str, str]]:
        return [asdict(folder) for folder in self._quick_folders if Path(folder.path).is_dir()]

    def list_directory(self, path: str) -> dict[str, Any]:
        directory = _existing_directory(path)
        try:
            entries = [entry for item in directory.iterdir() if (entry := _to_entry(item))]
        except PermissionError:
            raise ValueError("Sem permissão para abrir esta pasta.") from None
        entries.sort(key=lambda e: (not e.is_dir, e.name.lower()))
        parent = directory.parent if directory.parent != directory else None
        return {
            "path": str(directory),
            "parent": str(parent) if parent else None,
            "entries": [asdict(entry) for entry in entries],
        }

    def search(self, path: str, query: str) -> dict[str, Any]:
        """Busca por nome (sem diferenciar maiúsculas), com limite de resultados e de tempo."""
        root = _existing_directory(path)
        needle = (query or "").strip().lower()
        if len(needle) < 2:
            raise ValueError("Digite pelo menos 2 caracteres para buscar.")

        results: list[FileEntry] = []
        deadline = time.monotonic() + SEARCH_TIMEOUT_SECONDS
        truncated = False
        for current, dirs, files in os.walk(root, onerror=lambda _: None):
            dirs[:] = [d for d in dirs if not _is_hidden(Path(current) / d)]
            for name in [*dirs, *files]:
                if needle in name.lower() and (entry := _to_entry(Path(current) / name)):
                    results.append(entry)
                if len(results) >= SEARCH_LIMIT:
                    break
            if len(results) >= SEARCH_LIMIT or time.monotonic() > deadline:
                truncated = True
                break
        return {"path": str(root), "query": query, "truncated": truncated, "entries": [asdict(e) for e in results]}

    def open(self, path: str) -> None:
        target = Path(path)
        if not target.exists():
            raise ValueError("Arquivo não encontrado.")
        os.startfile(target)  # type: ignore[attr-defined]  # abre com o programa padrão do Windows

    def reveal(self, path: str) -> None:
        target = Path(path)
        if not target.exists():
            raise ValueError("Arquivo não encontrado.")
        subprocess.Popen(["explorer", "/select,", str(target)])


def _existing_directory(path: str) -> Path:
    directory = Path(path).expanduser()
    if not directory.is_dir():
        raise ValueError("Pasta não encontrada.")
    return directory.resolve()


def _is_hidden(path: Path) -> bool:
    if path.name.startswith("."):
        return True
    try:
        attributes = getattr(path.stat(), "st_file_attributes", 0)
    except OSError:
        return True
    return bool(attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))


def _to_entry(path: Path) -> FileEntry | None:
    if _is_hidden(path):
        return None
    try:
        info = path.stat()
    except OSError:
        return None
    is_dir = path.is_dir()
    return FileEntry(
        name=path.name,
        path=str(path),
        is_dir=is_dir,
        size=0 if is_dir else info.st_size,
        modified=info.st_mtime,
        extension="" if is_dir else path.suffix.lower().lstrip("."),
    )
