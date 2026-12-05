"""Storage failures without raw records or configuration values in diagnostics."""


class StorageError(RuntimeError):
    """A storage operation failed; the batch was rolled back."""


class WriterBusyError(StorageError):
    """The database already has a writer in this or another process."""


class MigrationError(StorageError):
    """The migration history is incompatible or a migration failed."""


class ArchiveError(StorageError):
    """The archive path, metadata or content failed validation."""
