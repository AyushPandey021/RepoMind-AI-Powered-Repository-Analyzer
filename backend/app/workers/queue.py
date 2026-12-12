"""Background job execution.

Thread-pool based: indexing jobs are sync/blocking (HTTP + DB + parsing), so
they run in worker threads instead of blocking the API event loop. The
`submit()` surface is the same one a Celery adapter would expose, so moving to
Redis+Celery later is a configuration change, not a redesign.
"""
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


class JobQueue:
    """Small bounded worker pool with counters for observability."""

    def __init__(self, max_workers: int = 2) -> None:
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="repomind-job")
        self._lock = threading.Lock()
        self.submitted = 0
        self.processed = 0
        self.failed = 0

    def submit(self, job: Callable[[], None]) -> None:
        with self._lock:
            self.submitted += 1

        def _wrapped() -> None:
            try:
                job()
                with self._lock:
                    self.processed += 1
            except Exception:  # noqa: BLE001 - worker must survive job crashes
                with self._lock:
                    self.failed += 1

        self._pool.submit(_wrapped)

    def start(self) -> None:  # kept for API symmetry with a future Celery adapter
        pass

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False)


job_queue = JobQueue()
