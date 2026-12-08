from datetime import datetime, timedelta, timezone

import pytest

from app.services.now_playing_service import NowPlayingService, pick_session, source_name
from app.utils.system_media import MediaSession

NOW = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)


def session(**overrides) -> MediaSession:
    values = {
        "app_id": "Spotify.exe",
        "title": "Ciclo do Karma",
        "artist": "Anirap",
        "album": "",
        "status": "playing",
        "position": 60.0,
        "duration": 240.0,
        "updated_at": NOW - timedelta(seconds=5),
        "can_play_pause": True,
        "can_next": True,
        "can_previous": True,
        "can_seek": True,
    }
    return MediaSession(**{**values, **overrides})


class FakeClient:
    available = True

    def __init__(self, sessions):
        self._sessions = sessions
        self.thumbnail_reads = 0
        self.commands = []

    def sessions(self):
        return self._sessions

    def thumbnail(self, app_id):
        self.thumbnail_reads += 1
        return b"PNG", "image/png"

    def command(self, app_id, command, value=None):
        self.commands.append((app_id, command, value))
        return True


def service_for(*sessions):
    client = FakeClient(list(sessions))
    return NowPlayingService(client, clock=lambda: NOW), client


def test_prefers_the_session_that_is_playing():
    paused = session(app_id="Chrome", status="paused")
    playing = session(app_id="Spotify.exe", status="playing")

    assert pick_session([paused, playing]) is playing


def test_ignores_the_islands_own_audio_and_sessions_without_title():
    own = session(app_id="IlhaAssistente.exe")
    untitled = session(app_id="Chrome", title="")

    assert pick_session([own, untitled]) is None


def test_position_advances_while_playing_and_stops_at_duration():
    service, _ = service_for(session(position=60.0, updated_at=NOW - timedelta(seconds=5)))
    assert service.current()["position"] == 65.0

    service, _ = service_for(session(position=238.0, updated_at=NOW - timedelta(seconds=30)))
    assert service.current()["position"] == 240.0

    service, _ = service_for(session(status="paused", position=60.0))
    assert service.current()["position"] == 60.0


def test_artwork_is_read_only_when_the_track_changes():
    service, client = service_for(session())

    first = service.current()["artwork"]
    service.current()

    assert first == "data:image/png;base64,UE5H"
    assert client.thumbnail_reads == 1


def test_control_sends_the_command_to_the_active_app():
    service, client = service_for(session(app_id="Chrome", status="paused"))

    service.control("next")
    service.control("seek", 90)

    assert client.commands == [("Chrome", "next", None), ("Chrome", "seek", 90)]


def test_control_rejects_unknown_commands_and_empty_state():
    service, _ = service_for(session())
    with pytest.raises(ValueError, match="inválido"):
        service.control("explodir")

    empty, _ = service_for()
    with pytest.raises(ValueError, match="Nada tocando"):
        empty.control("play_pause")


@pytest.mark.parametrize(
    ("app_id", "expected"),
    [
        ("Spotify.exe", "Spotify"),
        ("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify", "Spotify"),
        ("Chrome", "Google Chrome"),
        ("MSEdge", "Microsoft Edge"),
        ("music.youtube.com-Default", "YouTube Music"),
        ("Foobar.exe", "Foobar"),
    ],
)
def test_friendly_source_names(app_id, expected):
    assert source_name(app_id) == expected


def test_artwork_is_reread_while_the_browser_loads_the_cover():
    """Chrome publica o título antes da capa (mostra o próprio ícone): a KIRA relê nos primeiros segundos."""
    thumbnails = [(b"ICONE-CHROME", "image/png"), (b"CAPA", "image/jpeg")]
    client = FakeClient([session(app_id="Chrome")])
    reads = []

    def thumbnail(app_id):
        reads.append(app_id)
        return thumbnails[0] if len(reads) == 1 else thumbnails[1]

    client.thumbnail = thumbnail
    now = [100.0]
    service = NowPlayingService(client, clock=lambda: NOW, monotonic=lambda: now[0])

    assert service.current()["artwork"] == "data:image/png;base64,SUNPTkUtQ0hST01F"  # ícone provisório
    now[0] += 1.0
    service.current()
    assert len(reads) == 1  # não relê antes de 2 s
    now[0] += 1.5
    assert service.current()["artwork"] == "data:image/jpeg;base64,Q0FQQQ=="  # capa de verdade
    now[0] += 30
    service.current()
    reads_after_settle = len(reads)
    now[0] += 5
    service.current()
    assert len(reads) == reads_after_settle  # depois de 20 s, só a cada minuto
    now[0] += 60
    service.current()
    assert len(reads) == reads_after_settle + 1


def test_artwork_of_previous_track_is_not_reused():
    client = FakeClient([session(title="Música A")])
    service = NowPlayingService(client, clock=lambda: NOW, monotonic=lambda: 0.0)
    service.current()
    client._sessions = [session(title="Música B")]
    client.thumbnail = lambda app_id: None
    assert service.current()["artwork"] is None
