"""Programas instalados (Menu Iniciar) e janelas abertas."""

import ctypes
import json
import os
import subprocess
import threading
import time
import unicodedata
from ctypes import wintypes
from dataclasses import dataclass

import psutil

from app.utils import win32

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi

APPS_CACHE_SECONDS = 600
# Apelidos comuns em português para programas do Windows.
ALIASES = {
    "explorador de arquivos": "explorer.exe",
    "explorador": "explorer.exe",
    "gerenciador de tarefas": "taskmgr.exe",
    "bloco de notas": "notepad.exe",
    "notepad": "notepad.exe",
    "calculadora": "calc.exe",
    "paint": "mspaint.exe",
}


@dataclass(frozen=True)
class StartApp:
    name: str
    app_id: str


_apps_cache: tuple[float, list[StartApp]] | None = None
_apps_lock = threading.Lock()


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).split())


def start_apps() -> list[StartApp]:
    """Apps do Menu Iniciar (desktop e da Store), via Get-StartApps (com cache)."""
    global _apps_cache
    with _apps_lock:
        if _apps_cache and time.monotonic() - _apps_cache[0] < APPS_CACHE_SECONDS:
            return _apps_cache[1]
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True, timeout=30, creationflags=_NO_WINDOW,
        )
        try:
            raw = json.loads(completed.stdout.decode("utf-8", errors="replace") or "[]")
        except json.JSONDecodeError:
            raw = []
        raw = raw if isinstance(raw, list) else [raw]
        apps = [StartApp(str(a.get("Name", "")), str(a.get("AppID", ""))) for a in raw if isinstance(a, dict) and a.get("AppID")]
        _apps_cache = (time.monotonic(), apps)
        return apps


def rank_apps(query: str, apps: list[StartApp], limit: int = 8) -> list[StartApp]:
    needle = normalize(query)
    if not needle:
        return []
    scored = []
    for app in apps:
        name = normalize(app.name)
        if name == needle:
            score = 100
        elif name.startswith(needle):
            score = 80
        elif needle in name:
            score = 60
        else:
            words = set(needle.split())
            overlap = len(words & set(name.split()))
            score = 30 * overlap // max(len(words), 1)
        if score > 0:
            scored.append((score, -len(name), app))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [app for _, _, app in scored[:limit]]


def launch_app(app: StartApp) -> None:
    os.startfile(f"shell:AppsFolder\\{app.app_id}")  # type: ignore[attr-defined]


def launch_alias(query: str) -> str | None:
    executable = ALIASES.get(normalize(query))
    if executable:
        os.startfile(executable)  # type: ignore[attr-defined]
    return executable


# ---- janelas -----------------------------------------------------------------------------

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
DWMWA_CLOAKED = 14
SW_MINIMIZE, SW_MAXIMIZE, SW_RESTORE = 6, 3, 9
WM_CLOSE = 0x0010
user32.GetWindowLongW.restype = ctypes.c_long
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    process: str


def list_windows(exclude_pid: int | None = None) -> list[WindowInfo]:
    windows: list[WindowInfo] = []
    buffer = ctypes.create_unicode_buffer(512)

    def visit(hwnd: int, _: int) -> bool:
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        cloaked = ctypes.c_int(0)
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if exclude_pid and pid.value == exclude_pid:
            return True
        user32.GetWindowTextW(hwnd, buffer, len(buffer))
        try:
            process = psutil.Process(pid.value).name()
        except (psutil.Error, OSError):
            process = ""
        if buffer.value not in ("Program Manager",):
            windows.append(WindowInfo(int(hwnd), buffer.value, process))
        return True

    user32.EnumWindows(_WNDENUMPROC(visit), 0)
    return windows


def find_window(query: str, windows: list[WindowInfo]) -> WindowInfo:
    needle = normalize(query)
    for matcher in (
        lambda w: normalize(w.title) == needle,
        lambda w: normalize(w.process).removesuffix(".exe") == needle,
        lambda w: needle in normalize(w.title),
        lambda w: needle in normalize(w.process),
    ):
        found = [w for w in windows if matcher(w)]
        if found:
            return found[0]
    raise ValueError(f"Nenhuma janela aberta parecida com '{query}'.")


def focus_window(hwnd: int) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Truque padrão: o Windows só deixa trocar o foco depois de um evento de teclado.
    user32.keybd_event(0x12, 0, 0, 0)  # Alt
    user32.keybd_event(0x12, 0, 0x0002, 0)
    user32.SetForegroundWindow(hwnd)


def show_window(hwnd: int, command: int) -> None:
    user32.ShowWindow(hwnd, command)


def process_has_window(pid: int) -> bool:
    """O processo tem alguma janela visível com título (ex.: o navegador ainda aberto na tela)?"""
    found = False

    def visit(hwnd: int, _: int) -> bool:
        nonlocal found
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            found = True
            return False  # para a enumeração
        return True

    user32.EnumWindows(_WNDENUMPROC(visit), 0)
    return found


def snap_window(hwnd: int, side: str) -> None:
    """Encaixa a janela na metade esquerda/direita da tela onde ela está."""
    monitor = win32.monitor_of_window(hwnd)
    if monitor is None:
        raise ValueError("Não achei a tela dessa janela.")
    work = monitor.work_area
    half = (work.right - work.left) // 2
    left = work.left if side == "esquerda" else work.left + half
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetWindowPos(hwnd, None, left, work.top, half, work.bottom - work.top, 0x0004)  # SWP_NOZORDER
    focus_window(hwnd)


def close_window(hwnd: int) -> None:
    """Pede para a janela fechar (como clicar no X: o programa pode perguntar se quer salvar)."""
    user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
