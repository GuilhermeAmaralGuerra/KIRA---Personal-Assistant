"""Anexos colados/arrastados no chat: salvos em data/.kira/anexos (a KIRA os lê com arquivo_ler)."""

import base64
import binascii
import re
import time
from pathlib import Path

MAX_BYTES = 15 * 1024 * 1024
KEEP_DAYS = 30
_UNSAFE = re.compile(r"[^\w.\- ]+", re.UNICODE)


def save_attachment(folder: Path, name: str, data_base64: str) -> str:
    try:
        data = base64.b64decode(data_base64 or "", validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Anexo inválido.") from None
    if not data:
        raise ValueError("O anexo está vazio.")
    if len(data) > MAX_BYTES:
        raise ValueError("O anexo pode ter no máximo 15 MB.")
    safe = _UNSAFE.sub("_", Path(str(name or "anexo")).name).strip(" .") or "anexo"
    folder.mkdir(parents=True, exist_ok=True)
    _cleanup(folder)
    path = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{safe[:80]}"
    path.write_bytes(data)
    return str(path.resolve())


def _cleanup(folder: Path) -> None:
    """Apaga anexos com mais de 30 dias (são cópias; os originais continuam onde estavam)."""
    limit = time.time() - KEEP_DAYS * 86400
    for item in folder.iterdir():
        try:
            if item.is_file() and item.stat().st_mtime < limit:
                item.unlink()
        except OSError:
            continue
