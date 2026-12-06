"""App-owned synchronous scheduler; no services, threads or provider imports."""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from threading import RLock
from typing import Protocol

from .models import DEFAULT_CONFIG, ErrorClass, Job, JobsConfig, JobType, Result
from .store import JobStore


class Handler(Protocol):
    def run(self, job: Job) -> Result: ...


class Scheduler:
    def __init__(
        self,
        store: JobStore,
        handlers: Mapping[JobType, Handler],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        config: JobsConfig = DEFAULT_CONFIG,
    ) -> None:
        self.store = store
        self.handlers = dict(handlers)
        self.clock = clock
        self.config = config
        self._started = False
        self._recovered = False
        self._lifecycle = RLock()

    def start(self) -> None:
        with self._lifecycle:
            if not self._recovered:
                self.store.recover(self.clock(), self.config)
                self._recovered = True
            if not self._started:
                self.store.catch_up(self.clock(), self.config, startup=True)
            self._started = True

    def stop(self) -> None:
        with self._lifecycle:
            self._started = False

    def tick(self, *, max_jobs: int = 100) -> int:
        with self._lifecycle:
            if not self._started:
                return 0
            self.store.catch_up(self.clock(), self.config)
        completed = 0
        while completed < max_jobs:
            with self._lifecycle:
                if not self._started:
                    break
                job = self.store.claim(self.clock(), self.config)
            if job is None:
                break
            handler = self.handlers.get(job.kind)
            try:
                result = handler.run(job) if handler else Result(error=ErrorClass.MISSING_HANDLER)
                if not isinstance(result, Result):
                    result = Result(error=ErrorClass.CONTRACT)
            except Exception:
                result = Result(error=ErrorClass.UNEXPECTED)
            self.store.finish(job, result, self.clock(), self.config)
            completed += 1
        return completed
