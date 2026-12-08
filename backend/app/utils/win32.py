"""Chamadas Win32 usadas para posicionar e estilizar a janela da ilha."""

import ctypes
import os
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi
kernel32 = ctypes.windll.kernel32
winmm = ctypes.windll.winmm

# Assinaturas explícitas: evita truncar handles de 64 bits.
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
kernel32.CreateMutexW.restype = wintypes.HANDLE

SPI_GETWORKAREA = 0x0030
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1
DWMWCP_ROUND = 2
ERROR_ALREADY_EXISTS = 183

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_single_instance_handle: int | None = None


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom


def enable_dpi_awareness() -> None:
    """Coordenadas em pixels físicos, iguais às usadas pelo pywebview."""
    try:
        user32.SetProcessDPIAware()
    except AttributeError:
        pass


def acquire_single_instance(name: str) -> bool:
    """Retorna False se outra instância do app já estiver aberta."""
    global _single_instance_handle
    _single_instance_handle = kernel32.CreateMutexW(None, False, f"Local\\{name}")
    return ctypes.GetLastError() != ERROR_ALREADY_EXISTS


def find_process_window(title: str) -> int:
    """Janela com este título pertencente a ESTE processo (ignora outras instâncias)."""
    pid = os.getpid()
    found = ctypes.c_void_p(0)
    buffer = ctypes.create_unicode_buffer(256)

    def check(hwnd: int, _: int) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            user32.GetWindowTextW(hwnd, buffer, len(buffer))
            if buffer.value == title:
                found.value = hwnd
                return False  # para a enumeração
        return True

    user32.EnumWindows(_WNDENUMPROC(check), 0)
    return found.value or 0


def get_window_rect(hwnd: int) -> Rect:
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return Rect(rect.left, rect.top, rect.right, rect.bottom)


def get_cursor_position() -> tuple[int, int]:
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def get_work_area() -> Rect:
    """Área útil do monitor principal (sem a barra de tarefas)."""
    rect = wintypes.RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
    return Rect(rect.left, rect.top, rect.right, rect.bottom)


def get_dpi_scale(hwnd: int) -> float:
    try:
        return user32.GetDpiForWindow(hwnd) / 96
    except AttributeError:
        return 1.0


def set_window_bounds(hwnd: int, rect: Rect) -> None:
    user32.SetWindowPos(
        hwnd, None, rect.left, rect.top, rect.width, rect.height, SWP_NOZORDER | SWP_NOACTIVATE
    )


def set_rounded_corners(hwnd: int, rounded: bool) -> None:
    """Cantos arredondados nativos do Windows 11 (sem efeito em versões anteriores)."""
    preference = ctypes.c_int(DWMWCP_ROUND if rounded else DWMWCP_DONOTROUND)
    dwmapi.DwmSetWindowAttribute(
        hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(preference), ctypes.sizeof(preference)
    )


@contextmanager
def high_resolution_timer() -> Iterator[None]:
    """Durante animações, faz o sleep do Windows ter precisão de 1ms (o padrão é ~15,6ms)."""
    winmm.timeBeginPeriod(1)
    try:
        yield
    finally:
        winmm.timeEndPeriod(1)
