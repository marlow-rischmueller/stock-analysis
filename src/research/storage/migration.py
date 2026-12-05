"""Trusted, packaged SQL only; migration history and DDL commit together."""

import hashlib
import re
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from .errors import MigrationError


def migrate(connection: duckdb.DuckDBPyConnection, directory: Path | None = None) -> None:
    directory = directory if directory is not None else Path(__file__).parent / "migrations"
    try:
        scripts = []
        for path in sorted(directory.glob("*.sql")):
            match = re.fullmatch(r"([0-9]{4})_[a-zA-Z0-9_]+\.sql", path.name)
            if match is None:
                raise MigrationError("invalid migration name")
            # A checkout's line endings must not change migration identity.
            content = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            scripts.append(
                (
                    int(match[1]),
                    path.name,
                    hashlib.sha256(content).hexdigest(),
                    content.decode("utf-8"),
                )
            )
        if not scripts or [s[0] for s in scripts] != list(range(1, len(scripts) + 1)):
            raise MigrationError("migration versions must be contiguous starting at 1")
        connection.execute("BEGIN TRANSACTION")
        try:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY, name VARCHAR NOT NULL,
                    checksum VARCHAR NOT NULL, applied_at TIMESTAMPTZ NOT NULL
                )
            """)
            applied = connection.execute(
                "SELECT version, name, checksum FROM schema_migrations ORDER BY version"
            ).fetchall()
            if applied and applied[-1][0] > scripts[-1][0]:
                raise MigrationError("database version is newer than code")
            if [r[0] for r in applied] != list(range(1, len(applied) + 1)):
                raise MigrationError("migration history has gaps")
            for row, script in zip(applied, scripts, strict=False):
                if tuple(row) != script[:3]:
                    raise MigrationError("applied migration name/checksum mismatch")
            for version, name, checksum, sql in scripts[len(applied) :]:
                connection.execute(sql)
                connection.execute(
                    "INSERT INTO schema_migrations VALUES (?, ?, ?, ?)",
                    [version, name, checksum, datetime.now(UTC)],
                )
            connection.execute("COMMIT")
        except Exception:
            connection.execute("ROLLBACK")
            raise
    except MigrationError:
        raise
    except Exception:
        pass
    else:
        return
    raise MigrationError("migration failed; transaction rolled back")
