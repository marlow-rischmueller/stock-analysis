"""One owning connection, serialized batches, independent reader cursors."""

import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import BinaryIO, Self

import duckdb

from research.config import Settings

from .errors import StorageError, WriterBusyError
from .migration import migrate

_OWNERS: set[Path] = set()
_OWNERS_LOCK = threading.Lock()


class WriterService:
    """Owns the file until close; all repository writes share its batch lock.

    The persistent sidecar is an OS byte/file lock, not a stale PID sentinel.
    Reader cursors are separate connections within DuckDB's owning instance;
    opening read_only=True alongside a writer is unsupported by DuckDB.
    """

    def __init__(
        self,
        path: str | Path | None = None,
        *,
        settings: Settings | None = None,
        migrations_dir: Path | None = None,
    ) -> None:
        if path is None:
            settings = settings if settings is not None else Settings()
            path = settings.data_dir / "db/research.duckdb"
        self.path = Path(os.path.normcase(Path(path).resolve()))
        self._batch_lock = threading.Lock()
        self._lifecycle = threading.Lock()
        self._connection: duckdb.DuckDBPyConnection | None = None
        self._lock_file: BinaryIO | None = None
        self._closed = False
        with _OWNERS_LOCK:
            if self.path in _OWNERS:
                raise WriterBusyError("database already has a writer")
            _OWNERS.add(self.path)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._lock_file = open(str(self.path) + ".writer.lock", "a+b")
            self._lock_file.seek(0, os.SEEK_END)
            if self._lock_file.tell() == 0:
                self._lock_file.write(b"\0")
                self._lock_file.flush()
            self._lock_file.seek(0)
            try:
                if sys.platform == "win32":
                    import msvcrt

                    msvcrt.locking(self._lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(self._lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise WriterBusyError("database already has a writer") from None
            try:
                self._connection = duckdb.connect(str(self.path))
            except duckdb.IOException:
                raise WriterBusyError("database file cannot be acquired by this writer") from None
            self._connection.execute("SET TimeZone = 'UTC'")
            migrate(self._connection, migrations_dir)
        except BaseException:
            self.close()
            raise

    def _cursor(self) -> duckdb.DuckDBPyConnection:
        with self._lifecycle:
            if self._closed or self._connection is None:
                raise StorageError("writer is closed")
            cursor = self._connection.cursor()
            cursor.execute("SET TimeZone = 'UTC'")
            return cursor

    def _write(self, operation: Callable[[duckdb.DuckDBPyConnection], None]) -> None:
        with self._batch_lock:
            with self._lifecycle:
                if self._closed or self._connection is None:
                    raise StorageError("writer is closed")
                connection = self._connection
            try:
                connection.execute("BEGIN TRANSACTION")
                try:
                    operation(connection)
                    connection.execute("COMMIT")
                except BaseException:
                    connection.execute("ROLLBACK")
                    raise
            except Exception:
                pass
            else:
                return
        raise StorageError("batch failed; transaction rolled back")

    def close(self) -> None:
        with self._batch_lock, self._lifecycle:
            if self._closed:
                return
            self._closed = True
            try:
                if self._connection is not None:
                    self._connection.close()
                    self._connection = None
            finally:
                if self._lock_file is not None:
                    # Closing releases flock / the Windows byte-range lock.
                    self._lock_file.close()
                    self._lock_file = None
                with _OWNERS_LOCK:
                    _OWNERS.discard(self.path)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()
