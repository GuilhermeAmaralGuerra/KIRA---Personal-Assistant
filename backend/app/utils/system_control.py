"""Comandos do Windows usados pelas ferramentas da KIRA.

Tudo que mexe no sistema fica aqui, isolado, para os testes poderem substituir por
simulações (os testes nunca alteram volume, rede, energia ou arquivos do PC de verdade).
"""

import asyncio
import base64
import ctypes
import io
import os
import subprocess
from contextlib import contextmanager
from ctypes import wintypes
from collections.abc import Iterator
from pathlib import Path

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

SETTINGS_PAGES = {
    "wifi": "ms-settings:network-wifi",
    "bluetooth": "ms-settings:bluetooth",
    "som": "ms-settings:sound",
    "tela": "ms-settings:display",
    "notificacoes": "ms-settings:notifications",
    "nao_perturbe": "ms-settings:notifications",
    "energia": "ms-settings:powersleep",
    "bateria": "ms-settings:batterysaver",
    "atualizacoes": "ms-settings:windowsupdate",
    "aplicativos": "ms-settings:appsfeatures",
    "armazenamento": "ms-settings:storagesense",
    "personalizacao": "ms-settings:personalization",
    "rede": "ms-settings:network-status",
    "mouse": "ms-settings:mousetouchpad",
    "teclado": "ms-settings:typing",
    "privacidade": "ms-settings:privacy",
}


# ---- volume (Core Audio, via pycaw) --------------------------------------------------------


@contextmanager
def _com() -> Iterator[None]:
    import comtypes

    comtypes.CoInitialize()
    try:
        yield
    finally:
        comtypes.CoUninitialize()


def _endpoint():  # noqa: ANN202
    from pycaw.pycaw import AudioUtilities

    return AudioUtilities.GetSpeakers().EndpointVolume


def get_volume() -> dict[str, object]:
    with _com():
        endpoint = _endpoint()
        return {"nivel": round(endpoint.GetMasterVolumeLevelScalar() * 100), "mudo": bool(endpoint.GetMute())}


def set_volume(level: int) -> None:
    with _com():
        _endpoint().SetMasterVolumeLevelScalar(max(0, min(100, level)) / 100, None)


def set_mute(muted: bool) -> None:
    with _com():
        _endpoint().SetMute(1 if muted else 0, None)


# ---- brilho (só monitores internos, como de notebook) ---------------------------------------


def set_brightness(level: int) -> None:
    script = (
        "$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop; "
        f"Invoke-CimMethod -InputObject $m -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={int(level)}}} | Out-Null"
    )
    completed = subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script], capture_output=True, timeout=20, creationflags=_NO_WINDOW
    )
    if completed.returncode != 0:
        raise ValueError("Não foi possível mudar o brilho: só funciona na tela de notebooks (não em monitores externos).")


# ---- Wi-Fi e Bluetooth (rádios do Windows) -------------------------------------------------


def set_radio(kind: str, on: bool) -> str:
    from winrt.windows.devices.radios import Radio, RadioAccessStatus, RadioKind, RadioState

    target = RadioKind.WI_FI if kind == "wifi" else RadioKind.BLUETOOTH

    async def run() -> str:
        access = await Radio.request_access_async()
        if access != RadioAccessStatus.ALLOWED:
            raise ValueError("O Windows não permitiu controlar os rádios (veja Privacidade → Rádios).")
        radios = [radio for radio in await Radio.get_radios_async() if radio.kind == target]
        if not radios:
            raise ValueError("Este PC não tem esse rádio.")
        for radio in radios:
            await radio.set_state_async(RadioState.ON if on else RadioState.OFF)
        return radios[0].name

    return asyncio.run(run())


# ---- energia ---------------------------------------------------------------------------------


def lock_pc() -> None:
    user32.LockWorkStation()


def sleep_pc() -> None:
    ctypes.windll.powrprof.SetSuspendState(False, True, False)


def schedule_shutdown(restart: bool, minutes: int) -> None:
    seconds = max(0, minutes) * 60
    subprocess.run(
        ["shutdown", "/r" if restart else "/s", "/t", str(seconds)], capture_output=True, timeout=20, creationflags=_NO_WINDOW
    )


def cancel_shutdown() -> bool:
    completed = subprocess.run(["shutdown", "/a"], capture_output=True, timeout=20, creationflags=_NO_WINDOW)
    return completed.returncode == 0


# ---- teclas de mídia -------------------------------------------------------------------------

MEDIA_KEYS = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1}
KEYEVENTF_KEYUP = 0x0002


def press_media_key(command: str) -> None:
    code = MEDIA_KEYS[command]
    user32.keybd_event(code, 0, 0, 0)
    user32.keybd_event(code, 0, KEYEVENTF_KEYUP, 0)


# ---- lixeira (com "desfazer" do Windows) --------------------------------------------------------


class _SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_ushort),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", ctypes.c_void_p),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


FO_DELETE = 0x0003
FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 0x0004, 0x0010, 0x0040, 0x0400


def send_to_recycle_bin(paths: list[Path]) -> None:
    joined = "\0".join(str(path) for path in paths) + "\0\0"
    operation = _SHFILEOPSTRUCTW(
        hwnd=None, wFunc=FO_DELETE, pFrom=joined, pTo=None,
        fFlags=FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI,
    )
    result = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    if result != 0 or operation.fAnyOperationsAborted:
        raise ValueError("O Windows não conseguiu mover para a Lixeira (arquivo em uso ou sem permissão?).")


# ---- área de transferência (texto) -----------------------------------------------------------

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.OpenClipboard.argtypes = [wintypes.HWND]
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = wintypes.LPVOID
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL


def clipboard_sequence() -> int:
    return int(user32.GetClipboardSequenceNumber())


def read_clipboard_text() -> str | None:
    if not user32.OpenClipboard(None):
        return None
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return None
        try:
            return ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def write_clipboard_text(text: str) -> None:
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    if not user32.OpenClipboard(None):
        raise ValueError("A área de transferência está ocupada. Tente de novo.")
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        pointer = kernel32.GlobalLock(handle)
        ctypes.memmove(pointer, data, size)
        kernel32.GlobalUnlock(handle)
        user32.SetClipboardData(CF_UNICODETEXT, handle)
    finally:
        user32.CloseClipboard()


# ---- tela ----------------------------------------------------------------------------------------


def screenshot_png_base64(
    max_width: int = 1568, bbox: tuple[int, int, int, int] | None = None
) -> tuple[str, tuple[int, int]]:
    """Print de uma área da tela (em pixels físicos; sem área: a tela principal), reduzido para não
    gastar o limite do plano à toa."""
    from PIL import ImageGrab

    image = ImageGrab.grab(bbox=bbox, all_screens=bbox is not None)
    if image.width > max_width:
        image = image.resize((max_width, round(image.height * max_width / image.width)))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return base64.b64encode(buffer.getvalue()).decode("ascii"), image.size


def open_settings_page(page: str) -> None:
    uri = SETTINGS_PAGES.get(page)
    if not uri:
        raise ValueError("Página de configuração desconhecida.")
    os.startfile(uri)  # type: ignore[attr-defined]
