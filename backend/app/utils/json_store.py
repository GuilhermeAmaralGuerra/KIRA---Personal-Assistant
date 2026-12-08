"""Persistência simples em arquivo JSON, com escrita atômica e proteção contra arquivo corrompido."""

import json
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any


class JsonStore:
    def __init__(self, path: Path, default_factory: Callable[[], Any]) -> None:
        self._path = path
        self._default_factory = default_factory
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self._path

    def read(self) -> Any:
        with self._lock:
            if not self._path.exists():
                return self._default_factory()
            try:
                return json.loads(self._path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                # Guarda o arquivo inválido para inspeção e recomeça com os padrões.
                self._path.replace(self._path.with_suffix(".corrupt.json"))
                return self._default_factory()

    def write(self, data: Any) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            _replace_with_retry(temporary, self._path)


def _replace_with_retry(source: Path, target: Path, attempts: int = 20) -> None:
    """Troca atômica (nunca deixa o arquivo pela metade).

    No Windows, antivírus/indexador podem segurar o arquivo logo após a escrita,
    causando PermissionError; nesse caso tenta novamente (até ~1,6s no total).
    """
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(min(0.02 * (attempt + 1), 0.1))
