"""Atalho global do Windows (funciona com qualquer programa em primeiro plano)."""

import ctypes
import logging
import threading
from collections.abc import Callable
from ctypes import wintypes

logger = logging.getLogger(__name__)

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_NOREPEAT = 0x0001, 0x0002, 0x0004, 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012
HOTKEY_ID = 0x4B49  # "KI"


class GlobalHotkey:
    """Registra Ctrl+Alt+K (padrão) numa thread própria com fila de mensagens."""

    def __init__(self, callback: Callable[[], None], modifiers: int = MOD_CONTROL | MOD_ALT, key: str = "K") -> None:
        self._callback = callback
        self._modifiers = modifiers | MOD_NOREPEAT
        self._key = ord(key.upper())
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self.registered = False

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        ready = threading.Event()
        self._thread = threading.Thread(target=self._loop, args=(ready,), daemon=True)
        self._thread.start()
        ready.wait(2)

    def stop(self) -> None:
        if self.running and self._thread_id:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(timeout=2)  # type: ignore[union-attr]
        self._thread = None

    def _loop(self, ready: threading.Event) -> None:
        self._thread_id = kernel32.GetCurrentThreadId()
        self.registered = bool(user32.RegisterHotKey(None, HOTKEY_ID, self._modifiers, self._key))
        ready.set()
        if not self.registered:
            logger.warning("Atalho global indisponível (outro programa já usa Ctrl+Alt+K?)")
            return
        message = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == WM_HOTKEY and message.wParam == HOTKEY_ID:
                    try:
                        self._callback()
                    except Exception:  # noqa: BLE001 - o atalho nunca derruba a thread
                        logger.exception("Erro no atalho global")
        finally:
            user32.UnregisterHotKey(None, HOTKEY_ID)
            self.registered = False
