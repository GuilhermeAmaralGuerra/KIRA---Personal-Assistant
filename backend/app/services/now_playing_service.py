"""O que está tocando no PC (Spotify, YouTube Music no navegador, etc.) e seus controles."""

import base64
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, Protocol

from app.utils.system_media import Command, MediaSession

# Apps cujo áudio é da própria KIRA (o player local roda no WebView2): não devem
# aparecer como "tocando no PC", senão a KIRA mostraria a si mesma.
_OWN_APP_HINTS = ("kira.exe", "ilhaassistente", "msedgewebview2", "python")

# Identificador do app no Windows → nome exibido.
_KNOWN_SOURCES = (
    ("spotify", "Spotify"),
    ("music.youtube", "YouTube Music"),
    ("youtube music", "YouTube Music"),
    ("chrome", "Google Chrome"),
    ("msedge", "Microsoft Edge"),
    ("firefox", "Firefox"),
    ("brave", "Brave"),
    ("opera", "Opera"),
    ("zunemusic", "Media Player"),
    ("vlc", "VLC"),
)

_COMMANDS: tuple[Command, ...] = ("play_pause", "next", "previous", "seek")


class MediaClient(Protocol):
    available: bool

    def sessions(self) -> list[MediaSession]: ...

    def thumbnail(self, app_id: str) -> tuple[bytes, str] | None: ...

    def command(self, app_id: str, command: Command, value: float | None = None) -> bool: ...


# Navegadores (Chrome, Edge) publicam o título ANTES de carregar a capa e, nesse meio-tempo,
# mostram o próprio ícone como imagem. Por isso a capa é relida nos primeiros segundos da música.
ARTWORK_SETTLE_SECONDS = 20.0
ARTWORK_RETRY_SECONDS = 2.0
ARTWORK_REFRESH_SECONDS = 60.0


class NowPlayingService:
    def __init__(
        self,
        client: MediaClient,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._clock = clock
        self._monotonic = monotonic
        self._artwork_key: tuple[str, str, str] | None = None
        self._artwork: str | None = None
        self._track_started_at = 0.0
        self._artwork_read_at = 0.0

    @property
    def available(self) -> bool:
        return self._client.available

    def current(self) -> dict[str, Any] | None:
        session = pick_session(self._client.sessions())
        if session is None:
            return None
        return {
            "app_id": session.app_id,
            "source": source_name(session.app_id),
            "title": session.title,
            "artist": session.artist,
            "album": session.album,
            "status": session.status,
            "position": round(self._current_position(session), 1),
            "duration": round(session.duration, 1),
            "can_play_pause": session.can_play_pause,
            "can_next": session.can_next,
            "can_previous": session.can_previous,
            "can_seek": session.can_seek and session.duration > 0,
            "artwork": self._artwork_for(session),
        }

    def control(self, command: str, value: float | None = None) -> dict[str, Any] | None:
        if command not in _COMMANDS:
            raise ValueError("Comando de mídia inválido.")
        session = pick_session(self._client.sessions())
        if session is None:
            raise ValueError("Nada tocando no PC no momento.")
        if not self._client.command(session.app_id, command, value):  # type: ignore[arg-type]
            raise ValueError(f"{source_name(session.app_id)} não aceitou o comando.")
        return self.current()

    def _current_position(self, session: MediaSession) -> float:
        """O Windows informa a posição no instante da última atualização; avança até agora."""
        if session.status != "playing":
            return session.position
        elapsed = max((self._clock() - session.updated_at).total_seconds(), 0.0)
        position = session.position + elapsed
        return min(position, session.duration) if session.duration > 0 else position

    def _artwork_for(self, session: MediaSession) -> str | None:
        """Capa em data URL, sem ler a imagem a cada consulta (é caro).

        Lê quando a música muda; nos primeiros 20 s relê a cada 2 s (até o player trocar o ícone
        provisório pela capa de verdade) e, depois, a cada minuto.
        """
        key = (session.app_id, session.title, session.artist)
        now = self._monotonic()
        if key != self._artwork_key:
            self._artwork_key = key
            self._artwork = None  # nunca mostra a capa da música anterior
            self._track_started_at = now
            self._read_artwork(session.app_id, now)
        else:
            since_read = now - self._artwork_read_at
            settling = now - self._track_started_at < ARTWORK_SETTLE_SECONDS
            if (settling and since_read >= ARTWORK_RETRY_SECONDS) or since_read >= ARTWORK_REFRESH_SECONDS:
                self._read_artwork(session.app_id, now)
        return self._artwork

    def _read_artwork(self, app_id: str, now: float) -> None:
        self._artwork_read_at = now
        thumbnail = self._client.thumbnail(app_id)
        if thumbnail:
            data, content_type = thumbnail
            self._artwork = f"data:{content_type};base64,{base64.b64encode(data).decode('ascii')}"


def pick_session(sessions: list[MediaSession]) -> MediaSession | None:
    """Escolhe a sessão a exibir: a que está tocando; senão, a última pausada com título."""
    candidates = [s for s in sessions if s.title and not is_own_app(s.app_id)]
    playing = [s for s in candidates if s.status == "playing"]
    if playing:
        return playing[0]
    paused = [s for s in candidates if s.status in ("paused", "changing")]
    return paused[0] if paused else None


def is_own_app(app_id: str) -> bool:
    lowered = app_id.lower()
    return any(hint in lowered for hint in _OWN_APP_HINTS)


def source_name(app_id: str) -> str:
    lowered = app_id.lower()
    for hint, name in _KNOWN_SOURCES:
        if hint in lowered:
            return name
    # Ex.: "SomeApp.exe" → "SomeApp"
    return app_id.removesuffix(".exe").split("!")[0].split(".")[-1] or "Outro app"
