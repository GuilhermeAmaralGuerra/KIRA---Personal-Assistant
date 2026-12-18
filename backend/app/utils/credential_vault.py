"""Cofre de segredos da KIRA: o Gerenciador de Credenciais do Windows.

Tokens (conectores MCP hoje; Telegram, Google, Spotify... depois) ficam guardados pelo Windows,
protegidos pela conta do usuário, e nunca em texto puro no settings.json. Cada segredo é uma
credencial "genérica" com o nome `KIRA:<chave>` (ex.: `KIRA:mcp/agenda/env/TOKEN`), visível em
Painel de Controle → Gerenciador de Credenciais → Credenciais do Windows.

Sem dependência nova: usa CredWriteW/CredReadW/CredDeleteW/CredEnumerateW (advapi32) via ctypes.
`MemoryVault` faz o mesmo papel nos testes (nada é gravado no Windows).
"""

import ctypes
import logging
import sys
import threading
from ctypes import wintypes
from typing import Protocol

from app.utils import logs

logger = logging.getLogger(__name__)

TARGET_PREFIX = "KIRA:"
# Limite do Windows para o conteúdo de uma credencial (CRED_MAX_CREDENTIAL_BLOB_SIZE).
MAX_SECRET_BYTES = 5 * 512
MAX_KEY_LENGTH = 200

_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2  # só neste PC, para este usuário do Windows (não vai para outros PCs)
_ERROR_NOT_FOUND = 1168


class Vault(Protocol):
    # False = some ao fechar a KIRA: nada que precise durar pode ir para ele.
    persistent: bool

    def get(self, key: str) -> str | None: ...

    def set(self, key: str, value: str) -> None: ...

    def delete(self, key: str) -> None: ...

    def keys(self, prefix: str = "") -> list[str]: ...


def _check_key(key: str) -> str:
    if not isinstance(key, str) or not key.strip() or len(key) > MAX_KEY_LENGTH or "*" in key:
        raise ValueError("Nome de segredo inválido.")
    return key.strip()


def _check_value(value: str) -> bytes:
    if not isinstance(value, str):
        raise ValueError("O segredo precisa ser um texto.")
    data = value.encode("utf-8")
    if len(data) > MAX_SECRET_BYTES:
        raise ValueError(f"Segredo grande demais para o cofre do Windows (máximo {MAX_SECRET_BYTES} bytes).")
    return data


class MemoryVault:
    """Cofre só na memória (testes, ou quando o do Windows não está disponível)."""

    def __init__(self, persistent: bool = True) -> None:
        # Nos testes ele faz o papel do cofre de verdade; como reserva (sem o do Windows), não é persistente.
        self.persistent = persistent
        self._items: dict[str, str] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> str | None:
        with self._lock:
            value = self._items.get(_check_key(key))
        logs.register_secret(value)
        return value

    def set(self, key: str, value: str) -> None:
        _check_value(value)
        logs.register_secret(value)
        with self._lock:
            self._items[_check_key(key)] = value

    def delete(self, key: str) -> None:
        with self._lock:
            self._items.pop(_check_key(key), None)

    def keys(self, prefix: str = "") -> list[str]:
        with self._lock:
            return sorted(key for key in self._items if key.startswith(prefix))


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class _CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", _FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


_PCREDENTIAL = ctypes.POINTER(_CREDENTIAL)


class WindowsVault:
    """O Gerenciador de Credenciais do Windows (credenciais genéricas `KIRA:<chave>`)."""

    persistent = True

    def __init__(self, prefix: str = TARGET_PREFIX) -> None:
        if sys.platform != "win32":
            raise OSError("O cofre do Windows só existe no Windows.")
        self._prefix = prefix
        api = ctypes.WinDLL("advapi32", use_last_error=True)
        self._write = api.CredWriteW
        self._write.argtypes = [_PCREDENTIAL, wintypes.DWORD]
        self._write.restype = wintypes.BOOL
        self._read = api.CredReadW
        self._read.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(_PCREDENTIAL)]
        self._read.restype = wintypes.BOOL
        self._delete = api.CredDeleteW
        self._delete.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self._delete.restype = wintypes.BOOL
        self._enumerate = api.CredEnumerateW
        self._enumerate.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(ctypes.POINTER(_PCREDENTIAL))
        ]
        self._enumerate.restype = wintypes.BOOL
        self._free = api.CredFree
        self._free.argtypes = [ctypes.c_void_p]
        self._free.restype = None

    def get(self, key: str) -> str | None:
        pointer = _PCREDENTIAL()
        if not self._read(self._prefix + _check_key(key), _CRED_TYPE_GENERIC, 0, ctypes.byref(pointer)):
            error = ctypes.get_last_error()
            if error == _ERROR_NOT_FOUND:
                return None
            raise OSError(error, f"Não consegui ler o cofre do Windows (erro {error}).")
        try:
            credential = pointer.contents
            value = ctypes.string_at(credential.CredentialBlob, credential.CredentialBlobSize).decode("utf-8", errors="replace")
        finally:
            self._free(pointer)
        logs.register_secret(value)
        return value

    def set(self, key: str, value: str) -> None:
        data = _check_value(value)
        logs.register_secret(value)
        blob = (ctypes.c_ubyte * max(1, len(data))).from_buffer_copy(data or b"\0")
        credential = _CREDENTIAL()
        credential.Type = _CRED_TYPE_GENERIC
        credential.TargetName = self._prefix + _check_key(key)
        credential.Comment = "Guardado pela KIRA"
        credential.CredentialBlobSize = len(data)
        credential.CredentialBlob = ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte))
        credential.Persist = _CRED_PERSIST_LOCAL_MACHINE
        credential.UserName = "KIRA"
        if not self._write(ctypes.byref(credential), 0):
            error = ctypes.get_last_error()
            raise OSError(error, f"Não consegui guardar no cofre do Windows (erro {error}).")

    def delete(self, key: str) -> None:
        if not self._delete(self._prefix + _check_key(key), _CRED_TYPE_GENERIC, 0):
            error = ctypes.get_last_error()
            if error != _ERROR_NOT_FOUND:
                raise OSError(error, f"Não consegui apagar do cofre do Windows (erro {error}).")

    def keys(self, prefix: str = "") -> list[str]:
        count = wintypes.DWORD()
        items = ctypes.POINTER(_PCREDENTIAL)()
        if not self._enumerate(self._prefix + "*", 0, ctypes.byref(count), ctypes.byref(items)):
            error = ctypes.get_last_error()
            if error == _ERROR_NOT_FOUND:
                return []
            raise OSError(error, f"Não consegui listar o cofre do Windows (erro {error}).")
        try:
            names = [items[index].contents.TargetName for index in range(count.value)]
        finally:
            self._free(items)
        found = [name[len(self._prefix):] for name in names if name and name.startswith(self._prefix)]
        return sorted(key for key in found if key.startswith(prefix))


def default_vault() -> Vault:
    """O cofre do Windows; se não der (outro sistema, erro raro), um cofre só na memória."""
    try:
        return WindowsVault()
    except (OSError, AttributeError):
        logger.warning("Cofre do Windows indisponível: segredos ficam só na memória nesta sessão", exc_info=True)
        return MemoryVault(persistent=False)
