import time

import pytest

from app.services.storage_service import StorageService
from app.utils.disk_scanner import ScanCancelled, scan_tree


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "Videos").mkdir()
    (tmp_path / "Videos" / "filme.mkv").write_bytes(b"x" * 5000)
    (tmp_path / "Videos" / "Ferias").mkdir()
    (tmp_path / "Videos" / "Ferias" / "clip.mp4").write_bytes(b"x" * 3000)
    (tmp_path / "Docs").mkdir()
    (tmp_path / "Docs" / "cv.pdf").write_bytes(b"x" * 100)
    (tmp_path / "solto.txt").write_bytes(b"x" * 10)
    return tmp_path


def wait_done(service, timeout=5):
    deadline = time.monotonic() + timeout
    while service.status()["status"] == "scanning" and time.monotonic() < deadline:
        time.sleep(0.02)
    return service.status()


def test_scan_sums_folders_recursively_and_keeps_largest_files(tree):
    result = scan_tree(str(tree))

    assert result.root.size == 8110
    assert result.root.files == 4
    assert result.root.child("Videos").size == 8000
    assert result.root.child("videos") is result.root.child("Videos")  # Windows ignora maiúsculas
    assert [f.size for f in result.largest_files] == [5000, 3000, 100, 10]


def test_scan_can_be_cancelled(tree, monkeypatch):
    # Confere o pedido de parada a cada entrada (o padrão é a cada 1500).
    monkeypatch.setattr("app.utils.disk_scanner.YIELD_EVERY", 1)

    with pytest.raises(ScanCancelled):
        scan_tree(str(tree), should_stop=lambda: True)


def test_service_lists_children_biggest_first_and_drills_down(tree):
    service = StorageService()
    service.start_scan(str(tree))
    status = wait_done(service)

    assert status["status"] == "done"
    assert status["files"] == 4
    top = service.folder(str(tree))
    assert [c["name"] for c in top["children"]] == ["Videos", "Docs"]
    assert top["loose_files_size"] == 10

    videos = service.folder(top["children"][0]["path"])
    assert videos["size"] == 8000
    assert [c["name"] for c in videos["children"]] == ["Ferias"]
    assert [f["name"] for f in videos["largest_files"]] == ["filme.mkv", "clip.mp4"]


def test_folder_outside_the_scan_or_before_any_scan_is_rejected(tree, tmp_path_factory):
    service = StorageService()
    with pytest.raises(ValueError, match="Nenhuma análise"):
        service.folder(str(tree))

    service.start_scan(str(tree / "Docs"))
    wait_done(service)
    with pytest.raises(ValueError, match="não faz parte"):
        service.folder(str(tree / "Videos"))


def test_drives_report_usage():
    drives = StorageService().drives()

    assert drives, "deve existir ao menos a unidade do sistema"
    assert all(d["total"] >= d["used"] for d in drives)
