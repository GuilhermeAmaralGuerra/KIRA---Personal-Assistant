import urllib.error
import urllib.request

import pytest

from app.services.music_service import MusicService
from app.utils.media_server import MediaServer


@pytest.fixture
def media():
    server = MediaServer()
    server.start()
    yield server
    server.stop()


@pytest.fixture
def library(tmp_path):
    (tmp_path / "Album").mkdir()
    (tmp_path / "Album" / "Faixa Um.mp3").write_bytes(bytes(range(256)) * 4)
    (tmp_path / "capa.jpg").write_bytes(b"jpg")
    return tmp_path


def test_lists_audio_files_with_playable_urls(media, library):
    result = MusicService(media).list_tracks(str(library))

    assert result["exists"] is True
    assert [t["title"] for t in result["tracks"]] == ["Faixa Um"]  # sem tags: usa o nome do arquivo
    with urllib.request.urlopen(result["tracks"][0]["url"]) as response:
        assert response.status == 200
        assert len(response.read()) == 1024


def test_supports_range_requests_for_seeking(media, library):
    url = MusicService(media).list_tracks(str(library))["tracks"][0]["url"]
    request = urllib.request.Request(url, headers={"Range": "bytes=10-19"})

    with urllib.request.urlopen(request) as response:
        assert response.status == 206
        assert response.headers["Content-Range"] == "bytes 10-19/1024"
        assert response.read() == bytes(range(10, 20))


def test_refuses_files_outside_allowed_folder_or_wrong_token(media, library, tmp_path_factory):
    MusicService(media).list_tracks(str(library))
    outside = tmp_path_factory.mktemp("fora") / "segredo.mp3"
    outside.write_bytes(b"x")

    assert media.resolve_request("token-errado", str(library / "Album" / "Faixa Um.mp3")) is None
    for path in (outside, library / "capa.jpg"):
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(media.url_for(path))
        assert error.value.code == 404


def test_missing_music_folder_returns_empty_library(media, tmp_path):
    result = MusicService(media).list_tracks(str(tmp_path / "nao-existe"))

    assert result == {"folder": str(tmp_path / "nao-existe"), "exists": False, "tracks": []}
