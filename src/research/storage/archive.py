"""Content-addressed raw bytes, with no request headers or transport client."""

import hashlib
import os
import stat
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from research.config import Settings
from research.domain import Provider, SnapshotStatus, SourceSnapshot

from .errors import ArchiveError


def _check_chain(path: Path) -> None:
    """lstat every existing component, including root ancestors and junctions."""
    for component in (*reversed(path.parents), path):
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ArchiveError("archive links and reparse points are forbidden")
        if component != path and not stat.S_ISDIR(info.st_mode):
            raise ArchiveError("archive parent must be a directory")


class RawArchive:
    """Explicit root or Settings.data_dir; construction never creates files."""

    def __init__(self, root: Path | None = None, *, settings: Settings | None = None) -> None:
        if root is None:
            settings = settings if settings is not None else Settings()
            root = settings.data_dir
        root = Path(root)
        if ".." in root.parts:
            raise ArchiveError("archive root cannot contain parent traversal")
        # Do not resolve(): doing so would hide a forbidden symlink/junction.
        self.root = Path(os.path.abspath(root))
        self._lock = threading.Lock()
        try:
            _check_chain(self.root)
        except ArchiveError:
            raise
        except OSError:
            raise ArchiveError("archive root cannot be inspected") from None

    @staticmethod
    def _relative(digest: str) -> str:
        return f"raw/{digest[:2]}/{digest[2:4]}/{digest}"

    def _path(self, snapshot: SourceSnapshot) -> Path:
        relative = snapshot.raw_path
        digest = snapshot.sha256.lower()
        if relative != self._relative(digest):
            raise ArchiveError("snapshot path does not match content address")
        path = self.root / relative
        if not path.is_relative_to(self.root):
            raise ArchiveError("archive path escapes root")
        _check_chain(path)
        return path

    @staticmethod
    def _verify(path: Path, snapshot: SourceSnapshot) -> bytes:
        _check_chain(path)
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != snapshot.sha256.lower():
            raise ArchiveError("archive hash mismatch")
        if len(content) != snapshot.byte_count:
            raise ArchiveError("archive byte count mismatch")
        return content

    def store(
        self,
        data: bytes,
        *,
        id: str,
        provider: Provider,
        endpoint: str,
        fetched_at: datetime,
        status: SnapshotStatus = SnapshotStatus.SUCCESS,
        library_version: str | None = None,
        http_status: int | None = None,
    ) -> SourceSnapshot:
        """Validate metadata before IO; atomically publish complete content."""
        try:
            if not isinstance(data, bytes):
                raise ArchiveError("archive content must be bytes")
            digest = hashlib.sha256(data).hexdigest()
            snapshot = SourceSnapshot(
                id=id,
                provider=provider,
                endpoint=endpoint,
                fetched_at=fetched_at,
                sha256=digest,
                byte_count=len(data),
                raw_path=self._relative(digest),
                status=status,
                library_version=library_version,
                http_status=http_status,
            )
            with self._lock:
                path = self._path(snapshot)
                for directory in (*reversed(path.parent.parents), path.parent):
                    _check_chain(directory)
                    directory.mkdir(exist_ok=True)
                    _check_chain(directory)
                if path.exists():
                    self._verify(path, snapshot)
                    return snapshot
                temporary: Path | None = None
                try:
                    _check_chain(path)
                    with tempfile.NamedTemporaryFile(
                        dir=path.parent, prefix=".raw-", delete=False
                    ) as f:
                        temporary = Path(f.name)
                        f.write(data)
                        f.flush()
                        os.fsync(f.fileno())
                    _check_chain(path)
                    os.replace(temporary, path)
                    temporary = None
                finally:
                    if temporary is not None:
                        _check_chain(temporary)
                        temporary.unlink(missing_ok=True)
                self._verify(path, snapshot)
                return snapshot
        except ArchiveError:
            raise
        except Exception:
            pass
        raise ArchiveError("archive write failed")

    def read(self, snapshot: SourceSnapshot) -> bytes:
        try:
            snapshot = SourceSnapshot.model_validate(snapshot.model_dump(warnings="error"))
            return self._verify(self._path(snapshot), snapshot)
        except ArchiveError:
            raise
        except Exception:
            pass
        raise ArchiveError("archive read failed")
