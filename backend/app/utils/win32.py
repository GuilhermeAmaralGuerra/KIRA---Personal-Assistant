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
user32.GetAsyncKeyState.restype = ctypes.c_short

SPI_GETWORKAREA = 0x0030
SM_SWAPBUTTON = 23
VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_ASYNCWINDOWPOS = 0x4000
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DONOTROUND = 1
DWMWCP_ROUND = 2
ERROR_ALREADY_EXISTS = 183
MONITORINFOF_PRIMARY = 0x1

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)


class _MONITORINFOEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
        ("szDevice", wintypes.WCHAR * 32),
    ]


user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, _MONITORENUMPROC, wintypes.LPARAM]
# Atenção: o user32 é o mesmo objeto em todos os módulos; quem pedir dados de tela usa monitor_of_window.
user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFOEXW)]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HMONITOR
MONITOR_DEFAULTTONEAREST = 2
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


@dataclass(frozen=True)
class Monitor:
    r"""Uma tela conectada. `device` (ex.: \\.\DISPLAY2) identifica a tela entre execuções."""

    device: str
    bounds: Rect
    work_area: Rect  # sem a barra de tarefas
    primary: bool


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


def is_primary_button_down() -> bool:
    """Botão principal do mouse pressionado agora (o direito, para quem inverteu os botões)."""
    button = VK_RBUTTON if user32.GetSystemMetrics(SM_SWAPBUTTON) else VK_LBUTTON
    return bool(user32.GetAsyncKeyState(button) & 0x8000)


def get_work_area() -> Rect:
    """Área útil do monitor principal (sem a barra de tarefas)."""
    rect = wintypes.RECT()
    user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
    return Rect(rect.left, rect.top, rect.right, rect.bottom)


def list_monitors() -> list[Monitor]:
    """Telas conectadas, da esquerda para a direita (como aparecem nas configurações do Windows)."""
    monitors: list[Monitor] = []

    def collect(hmonitor: int, _hdc: int, _rect: object, _data: int) -> bool:
        monitor = _monitor_info(hmonitor)
        if monitor:
            monitors.append(monitor)
        return True

    user32.EnumDisplayMonitors(None, None, _MONITORENUMPROC(collect), 0)
    return sorted(monitors, key=lambda monitor: (monitor.bounds.left, monitor.bounds.top))


def monitor_of_window(hwnd: int) -> Monitor | None:
    """A tela onde a janela está (a com a maior parte dela; fora de todas, a mais próxima)."""
    return _monitor_info(user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST))


def _monitor_info(hmonitor: int) -> Monitor | None:
    info = _MONITORINFOEXW()
    info.cbSize = ctypes.sizeof(_MONITORINFOEXW)
    if not hmonitor or not user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
        return None
    return Monitor(
        device=info.szDevice,
        bounds=_to_rect(info.rcMonitor),
        work_area=_to_rect(info.rcWork),
        primary=bool(info.dwFlags & MONITORINFOF_PRIMARY),
    )


def _to_rect(rect: wintypes.RECT) -> Rect:
    return Rect(rect.left, rect.top, rect.right, rect.bottom)


def get_dpi_scale(hwnd: int) -> float:
    try:
        return user32.GetDpiForWindow(hwnd) / 96
    except AttributeError:
        return 1.0


def set_window_bounds(hwnd: int, rect: Rect) -> None:
    """Move/redimensiona a janela SEM esperar a thread dela (SWP_ASYNCWINDOWPOS).

    As animações rodam em outra thread. Esperar a thread da janela (o padrão do SetWindowPos)
    travava a KIRA quando duas mudanças chegavam juntas (ex.: animação + "sempre visível" ao
    entrar na tela cheia): a janela congelava no tamanho antigo com o conteúdo já em tela cheia.
    """
    user32.SetWindowPos(
        hwnd, None, rect.left, rect.top, rect.width, rect.height, SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS
    )


def set_topmost(hwnd: int, on_top: bool) -> None:
    """Liga/desliga o "sempre visível" direto no Windows, também sem esperar a thread da janela.

    (O `window.on_top` do pywebview muda o TopMost do WinForms a partir da thread que chamou,
    e isso travava junto com a animação.)"""
    user32.SetWindowPos(
        hwnd, HWND_TOPMOST if on_top else HWND_NOTOPMOST, 0, 0, 0, 0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS,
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


# ---- notificações: o usuário está em tela cheia? a ilha está escondida? -----------------------

# SHQueryUserNotificationState (QUERY_USER_NOTIFICATION_STATE)
QUNS_NOT_PRESENT = 1  # tela bloqueada / outro usuário
QUNS_BUSY = 2  # app em tela cheia
QUNS_RUNNING_D3D_FULL_SCREEN = 3  # jogo em tela cheia exclusiva
QUNS_PRESENTATION_MODE = 4
QUNS_ACCEPTS_NOTIFICATIONS = 5
QUNS_QUIET_TIME = 6
QUNS_APP = 7
FULLSCREEN_STATES = (QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE)


def user_notification_state() -> int:
    """O que o usuário está fazendo, segundo o Windows (QUNS_*); 0 se não der para saber."""
    state = ctypes.c_int(0)
    try:
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
            return 0
    except OSError:
        return 0
    return state.value


def is_window_hidden(hwnd: int) -> bool:
    """A janela não aparece (escondida ou minimizada)?"""
    if not hwnd:
        return True
    return not user32.IsWindowVisible(hwnd) or bool(user32.IsIconic(hwnd))
