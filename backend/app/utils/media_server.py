"""Servidor HTTP local (127.0.0.1) que entrega arquivos de áudio para o player.

O WebView não pode ler arquivos arbitrários do disco; este servidor libera apenas
arquivos de áudio dentro das pastas autorizadas e exige um token aleatório.
Suporta requisições Range, necessárias para avançar/voltar na música.
"""

import mimetypes
import secrets
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

AUDIO_EXTENSIONS = {".mp3", ".wav", ".ogg", ".oga", ".m4a", ".aac", ".flac", ".opus", ".webm"}
_EXTRA_TYPES = {".m4a": "audio/mp4", ".flac": "audio/flac", ".opus": "audio/ogg", ".aac": "audio/aac"}
_CHUNK_SIZE = 64 * 1024


class MediaServer:
    def __init__(self) -> None:
        self._token = secrets.token_urlsafe(16)
        self._allowed_roots: list[Path] = []
        self._lock = threading.Lock()
        self._server: ThreadingHTTPServer | None = None

    def start(self) -> None:
        handler = _build_handler(self)
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()

    def allow_root(self, folder: Path) -> None:
        with self._lock:
            self._allowed_roots = [folder.resolve()]

    def url_for(self, path: Path) -> str:
        if self._server is None:
            raise RuntimeError("O servidor de mídia não foi iniciado.")
        port = self._server.server_address[1]
        return f"http://127.0.0.1:{port}/media?token={self._token}&path={quote(str(path))}"

    def resolve_request(self, token: str, raw_path: str) -> Path | None:
        """Retorna o arquivo pedido apenas se for um áudio dentro de uma pasta autorizada."""
        if not secrets.compare_digest(token, self._token):
            return None
        try:
            path = Path(raw_path).resolve(strict=True)
        except (OSError, RuntimeError):
            return None
        with self._lock:
            roots = list(self._allowed_roots)
        inside_allowed_root = any(path.is_relative_to(root) for root in roots)
        if inside_allowed_root and path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS:
            return path
        return None


def _content_type(path: Path) -> str:
    return _EXTRA_TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    if not header or not header.startswith("bytes="):
        return None
    start_text, _, end_text = header[6:].split(",")[0].partition("-")
    try:
        if start_text:
            start = int(start_text)
            end = int(end_text) if end_text else size - 1
        else:  # "bytes=-500": últimos 500 bytes
            start = max(size - int(end_text), 0)
            end = size - 1
    except ValueError:
        return None
    if start > end or start >= size:
        return None
    return start, min(end, size - 1)


def _build_handler(server: MediaServer) -> type[BaseHTTPRequestHandler]:
    class MediaRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (nome exigido pelo http.server)
            url = urlparse(self.path)
            query = parse_qs(url.query)
            path = None
            if url.path == "/media":
                path = server.resolve_request(query.get("token", [""])[0], query.get("path", [""])[0])
            if path is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return

            size = path.stat().st_size
            byte_range = _parse_range(self.headers.get("Range"), size)
            start, end = byte_range or (0, size - 1)
            length = end - start + 1

            self.send_response(HTTPStatus.PARTIAL_CONTENT if byte_range else HTTPStatus.OK)
            self.send_header("Content-Type", _content_type(path))
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            if byte_range:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()

            try:
                with path.open("rb") as file:
                    file.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = file.read(min(_CHUNK_SIZE, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # o player cancelou a requisição (ex.: ao avançar a música)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass  # silencioso: o app roda sem console

    return MediaRequestHandler

