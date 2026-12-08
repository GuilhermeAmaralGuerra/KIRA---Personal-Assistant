"""Abre links no navegador padrão do usuário (só http/https)."""

import webbrowser
from urllib.parse import urlparse

MAX_URL_LENGTH = 2048


def open_url(url: str) -> None:
    if not isinstance(url, str) or len(url) > MAX_URL_LENGTH:
        raise ValueError("Link inválido.")
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Só é possível abrir links http ou https.")
    webbrowser.open(parsed.geturl())
