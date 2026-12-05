"""Small common boundary for source adapters; persistence stays in services."""

from typing import Protocol

from research.domain import SourceSnapshot


class ProviderClient(Protocol):
    def fetch(
        self, url: str, *, offline: bool = False, snapshots: list[SourceSnapshot] | None = None
    ) -> "ProviderResponse": ...


class ProviderResponse(Protocol):
    @property
    def body(self) -> bytes: ...
    @property
    def snapshot(self) -> SourceSnapshot: ...
