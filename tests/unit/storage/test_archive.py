"""Content-addressed files, integrity and local path boundaries."""

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor

import pytest

from research.config import Settings
from research.storage import ArchiveError, RawArchive

from .conftest import STAMP


def store(archive, data=b"abc", **changes):
    return archive.store(
        data,
        **(
            dict(
                id="snapshot",
                provider="sec",
                endpoint="https://example.invalid/facts",
                fetched_at=STAMP,
            )
            | changes
        ),
    )


def test_known_hash_dedupe_metadata_and_settings(tmp_path):
    archive = RawArchive(settings=Settings(data_dir=tmp_path, _env_file=None))
    first = store(archive)
    digest = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert first.sha256 == digest
    assert first.raw_path == f"raw/ba/78/{digest}"
    assert first.byte_count == 3
    assert archive.read(first) == b"abc"
    assert set(first.model_dump()) == {
        "id",
        "provider",
        "endpoint",
        "fetched_at",
        "sha256",
        "byte_count",
        "raw_path",
        "status",
        "library_version",
        "http_status",
    }
    path = tmp_path / first.raw_path
    stamp = path.stat().st_mtime_ns
    second = store(archive, id="another", status="http_error", http_status=403)
    assert second.raw_path == first.raw_path
    assert second.status == "http_error"
    assert path.stat().st_mtime_ns == stamp
    assert [p for p in (tmp_path / "raw").rglob("*") if p.is_file()] == [path]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest


def test_corrupt_content_never_silently_read_or_replaced(tmp_path):
    archive = RawArchive(tmp_path)
    snapshot = store(archive)
    (tmp_path / snapshot.raw_path).write_bytes(b"corrupt")
    with pytest.raises(ArchiveError, match="hash"):
        archive.read(snapshot)
    with pytest.raises(ArchiveError, match="hash"):
        store(archive)


@pytest.mark.parametrize("path", ["../escape", "/absolute", "C:/escape", "raw/../escape", "a\\b"])
def test_forged_snapshot_path_escape_rejected(tmp_path, path):
    archive = RawArchive(tmp_path)
    forged = store(archive).model_copy(update={"raw_path": path})
    with pytest.raises(ArchiveError):
        archive.read(forged)


def test_content_address_and_size_must_match(tmp_path):
    archive = RawArchive(tmp_path)
    snapshot = store(archive)
    for changed in [{"sha256": "0" * 64}, {"byte_count": 999}, {"raw_path": "other/file"}]:
        with pytest.raises(ArchiveError):
            archive.read(snapshot.model_copy(update=changed))


def directory_link(link, target):
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.mark.parametrize("component", ["root", "raw", "prefix", "ancestor"])
def test_symlink_or_junction_rejected_without_writing_outside(tmp_path, component):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "archive"
    root.mkdir()
    if component == "root":
        link = tmp_path / "alias"
        directory_link(link, outside)
        root = link
    elif component == "raw":
        directory_link(root / "raw", outside)
    elif component == "prefix":
        (root / "raw").mkdir()
        directory_link(root / "raw/ba", outside)
    else:
        directory_link(root / "alias", outside)
        root = root / "alias/nested"
    with pytest.raises(ArchiveError):
        store(RawArchive(root))
    assert list(outside.iterdir()) == []


def test_read_rechecks_links_and_root_parent_traversal(tmp_path):
    archive = RawArchive(tmp_path / "archive")
    snapshot = store(archive)
    parent = tmp_path / "archive/raw/ba/78"
    moved = tmp_path / "moved"
    parent.rename(moved)
    directory_link(parent, moved)
    with pytest.raises(ArchiveError):
        archive.read(snapshot)
    with pytest.raises(ArchiveError):
        RawArchive(tmp_path / "sub/../escape")


def test_atomic_replace_failure_cleans_temp(tmp_path, monkeypatch):
    archive = RawArchive(tmp_path)

    def fail(*args, **kwargs):
        raise OSError("synthetic rename failure")

    monkeypatch.setattr("research.storage.archive.os.replace", fail)
    with pytest.raises(ArchiveError):
        store(archive)
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_parallel_deduplication_and_empty_body(tmp_path):
    archive = RawArchive(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        snapshots = list(pool.map(lambda _: store(archive), range(12)))
    assert all(archive.read(snapshot) == b"abc" for snapshot in snapshots)
    empty = store(archive, b"", id="empty")
    assert empty.byte_count == 0
    assert archive.read(empty) == b""


def test_invalid_metadata_or_headers_create_no_files(tmp_path):
    archive = RawArchive(tmp_path)
    with pytest.raises(ArchiveError):
        store(archive, endpoint="https://example.invalid/?token=synthetic")
    with pytest.raises(TypeError):
        store(archive, headers={"User-Agent": "synthetic"})
    assert list(tmp_path.iterdir()) == []


def test_missing_root_ancestors_are_created_safely(tmp_path):
    root = tmp_path / "new/parents/archive"
    archive = RawArchive(root)
    snapshot = store(archive)
    assert archive.read(snapshot) == b"abc"
    assert (root / snapshot.raw_path).is_file()
