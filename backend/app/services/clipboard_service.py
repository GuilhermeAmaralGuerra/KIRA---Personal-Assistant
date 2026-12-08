"""Histórico da área de transferência (só texto, só na memória do app, nunca em disco).

Serve para pedidos como "traduz o que eu copiei" ou "resume o que copiei antes".
Textos que parecem senha não entram no histórico. A KIRA só lê com a confirmação do usuário.
"""

import re
import threading
from collections import deque
from collections.abc import Callable
from datetime import datetime
from typing import Any

HISTORY_SIZE = 20
MAX_TEXT = 20000
POLL_SECONDS = 1.0
_PASSWORD_LIKE = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^\w\s])\S{8,64}$")


def looks_like_secret(text: str) -> bool:
    return bool(_PASSWORD_LIKE.match(text.strip()))


class ClipboardService:
    def __init__(
        self,
        read_text: Callable[[], str | None],
        write_text: Callable[[str], None],
        sequence: Callable[[], int],
        enabled: Callable[[], bool],
    ) -> None:
        self._read_text = read_text
        self._write_text = write_text
        self._sequence = sequence
        self._enabled = enabled
        self._history: deque[dict[str, Any]] = deque(maxlen=HISTORY_SIZE)
        self._last_sequence = -1
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self) -> None:
        self._stop.set()

    def current(self) -> str:
        text = self._read_text()
        if not text:
            raise ValueError("A área de transferência não tem texto agora.")
        return text[:MAX_TEXT]

    def history(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(reversed(self._history))

    def write(self, text: str) -> None:
        self._write_text(text[:MAX_TEXT])

    def clear(self) -> None:
        with self._lock:
            self._history.clear()

    def poll_once(self) -> None:
        sequence = self._sequence()
        if sequence == self._last_sequence:
            return
        self._last_sequence = sequence
        if not self._enabled():
            return
        text = self._read_text()
        if not text or not text.strip() or looks_like_secret(text):
            return
        text = text[:MAX_TEXT]
        with self._lock:
            if self._history and self._history[-1]["text"] == text:
                return
            self._history.append({"text": text, "at": datetime.now().astimezone().isoformat(timespec="seconds")})

    def _loop(self) -> None:
        while not self._stop.wait(POLL_SECONDS):
            try:
                self.poll_once()
            except Exception:  # noqa: BLE001 - área de transferência ocupada por outro app
                continue
