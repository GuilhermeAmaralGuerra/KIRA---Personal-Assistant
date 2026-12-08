"""Ponte com as sessões de mídia do Windows (System Media Transport Controls).

É o mesmo sistema que alimenta o controle de mídia do Windows (teclas de volume,
tela de bloqueio). Spotify, YouTube Music no navegador e outros players publicam
nele o que está tocando, então dá para ler e controlar sem login e sem API externa.

A API do WinRT é assíncrona: este módulo roda um loop asyncio numa thread própria e
expõe métodos síncronos simples para o resto do app.
"""

import asyncio
import logging
import threading
from collections.abc import Coroutine
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

logger = logging.getLogger(__name__)

try:  # disponível apenas no Windows 10+ com os pacotes winrt instalados
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSession as Session,
        GlobalSystemMediaTransportControlsSessionManager as SessionManager,
    )
    from winrt.windows.storage.streams import Buffer, InputStreamOptions

    WINRT_AVAILABLE = True
except ImportError:  # pragma: no cover - depende do sistema
    WINRT_AVAILABLE = False

Status = Literal["playing", "paused", "stopped", "changing"]
Command = Literal["play_pause", "next", "previous", "seek"]

CALL_TIMEOUT_SECONDS = 3.0
TICKS_PER_SECOND = 10_000_000  # o Windows mede tempo em unidades de 100ns


@dataclass(frozen=True)
class MediaSession:
    app_id: str
    title: str
    artist: str
    album: str
    status: Status
    position: float  # segundos, no instante `updated_at`
    duration: float  # 0 quando o app não informa
    updated_at: datetime
    can_play_pause: bool
    can_next: bool
    can_previous: bool
    can_seek: bool


class SystemMediaClient:
    def __init__(self) -> None:
        self.available = WINRT_AVAILABLE
        self._loop: asyncio.AbstractEventLoop | None = None
        self._manager: Any = None
        self._lock = threading.Lock()

    # ---- API síncrona usada pelos services -------------------------------------

    def sessions(self) -> list[MediaSession]:
        if not self.available:
            return []
        return self._run(self._read_sessions()) or []

    def thumbnail(self, app_id: str) -> tuple[bytes, str] | None:
        """Capa da sessão (bytes e tipo, ex.: image/png) ou None."""
        if not self.available:
            return None
        return self._run(self._read_thumbnail(app_id))

    def command(self, app_id: str, command: Command, value: float | None = None) -> bool:
        if not self.available:
            return False
        return bool(self._run(self._send_command(app_id, command, value)))

    # ---- infraestrutura -------------------------------------------------------------

    def _run(self, coroutine: Coroutine[Any, Any, Any]) -> Any:
        loop = self._ensure_loop()
        try:
            return asyncio.run_coroutine_threadsafe(coroutine, loop).result(CALL_TIMEOUT_SECONDS)
        except Exception:  # noqa: BLE001 - um player com problema não pode derrubar o app
            logger.debug("Falha ao falar com as sessões de mídia", exc_info=True)
            return None

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                threading.Thread(target=self._loop.run_forever, name="system-media", daemon=True).start()
            return self._loop

    async def _get_manager(self) -> Any:
        if self._manager is None:
            self._manager = await SessionManager.request_async()
        return self._manager

    async def _find(self, app_id: str) -> Any:
        manager = await self._get_manager()
        return next((s for s in manager.get_sessions() if s.source_app_user_model_id == app_id), None)

    async def _read_sessions(self) -> list[MediaSession]:
        manager = await self._get_manager()
        return [await _to_media_session(session) for session in manager.get_sessions()]

    async def _read_thumbnail(self, app_id: str) -> tuple[bytes, str] | None:
        session = await self._find(app_id)
        if session is None:
            return None
        properties = await session.try_get_media_properties_async()
        if properties.thumbnail is None:
            return None
        stream = await properties.thumbnail.open_read_async()
        buffer = Buffer(stream.size)
        await stream.read_async(buffer, buffer.capacity, InputStreamOptions.READ_AHEAD)
        return bytes(buffer), stream.content_type or "image/png"

    async def _send_command(self, app_id: str, command: Command, value: float | None) -> bool:
        session = await self._find(app_id)
        if session is None:
            return False
        if command == "play_pause":
            return await session.try_toggle_play_pause_async()
        if command == "next":
            return await session.try_skip_next_async()
        if command == "previous":
            return await session.try_skip_previous_async()
        if command == "seek" and value is not None:
            return await session.try_change_playback_position_async(int(value * TICKS_PER_SECOND))
        return False


_STATUS_NAMES: dict[int, Status] = {2: "changing", 3: "stopped", 4: "playing", 5: "paused"}


async def _to_media_session(session: "Session") -> MediaSession:
    properties = await session.try_get_media_properties_async()
    info = session.get_playback_info()
    timeline = session.get_timeline_properties()
    controls = info.controls
    return MediaSession(
        app_id=session.source_app_user_model_id or "",
        title=(properties.title or "").strip(),
        artist=(properties.artist or "").strip(),
        album=(properties.album_title or "").strip(),
        status=_STATUS_NAMES.get(int(info.playback_status), "stopped"),
        position=_seconds(timeline.position),
        duration=_seconds(timeline.end_time),
        updated_at=timeline.last_updated_time or datetime.now(timezone.utc),
        can_play_pause=bool(controls.is_play_pause_toggle_enabled or controls.is_play_enabled or controls.is_pause_enabled),
        can_next=bool(controls.is_next_enabled),
        can_previous=bool(controls.is_previous_enabled),
        can_seek=bool(controls.is_playback_position_enabled),
    )


def _seconds(value: timedelta | None) -> float:
    return value.total_seconds() if value else 0.0
