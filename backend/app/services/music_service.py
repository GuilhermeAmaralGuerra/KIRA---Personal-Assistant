"""Biblioteca de músicas locais: varre uma pasta e lê as tags dos arquivos."""

import hashlib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app.utils.media_server import AUDIO_EXTENSIONS, MediaServer

MAX_TRACKS = 2000


@dataclass(frozen=True)
class Track:
    id: str
    title: str
    artist: str
    album: str
    duration: float
    path: str


class MusicService:
    def __init__(self, media_server: MediaServer) -> None:
        self._media = media_server

    def list_tracks(self, folder: str) -> dict[str, Any]:
        root = Path(folder).expanduser()
        if not root.is_dir():
            return {"folder": str(root), "exists": False, "tracks": []}

        self._media.allow_root(root)
        tracks = sorted(scan_folder(root), key=lambda t: (t.artist.lower(), t.album.lower(), t.title.lower()))
        return {
            "folder": str(root),
            "exists": True,
            "tracks": [{**asdict(track), "url": self._media.url_for(Path(track.path))} for track in tracks],
        }


def scan_folder(root: Path, limit: int = MAX_TRACKS) -> list[Track]:
    tracks: list[Track] = []
    for path in root.rglob("*"):
        if len(tracks) >= limit:
            break
        if path.suffix.lower() in AUDIO_EXTENSIONS and path.is_file():
            tracks.append(read_track(path))
    return tracks


def read_track(path: Path) -> Track:
    title, artist, album, duration = path.stem, "", "", 0.0
    try:
        from mutagen import File as read_audio_file  # import tardio: só quando há músicas

        audio = read_audio_file(path, easy=True)
        if audio is not None:
            tags = audio.tags or {}
            title = _first(tags.get("title")) or title
            artist = _first(tags.get("artist")) or ""
            album = _first(tags.get("album")) or ""
            duration = float(getattr(audio.info, "length", 0.0) or 0.0)
    except Exception:  # noqa: BLE001 - arquivo com tag inválida não deve quebrar a biblioteca
        pass
    track_id = hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:12]
    return Track(id=track_id, title=title, artist=artist, album=album, duration=round(duration, 1), path=str(path))


def _first(value: Any) -> str:
    if isinstance(value, list):
        return str(value[0]).strip() if value else ""
    return str(value).strip() if value else ""
