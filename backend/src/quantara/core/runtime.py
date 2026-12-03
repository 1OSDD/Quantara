"""Single-instance runtime (ADR-029).

v1 runs exactly one app instance. Four *singleton duties* must not be duplicated: the scheduler,
the upstream quote stream, the in-process event bus that feeds SSE, and the job runner. They sit
behind the interfaces below so a future api/worker split can swap implementations without
touching callers.

Enforcement: at startup the process takes a session-level Postgres advisory lock on a dedicated
connection. If another instance holds it, startup fails (non-zero exit). A watchdog checks the
lock connection; if it is lost, every singleton duty is stopped and readiness turns false.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import Future, ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import psycopg
from apscheduler.schedulers.background import BackgroundScheduler

from quantara.core.logging import get_logger

log = get_logger("quantara.runtime")


class SingletonHeldError(RuntimeError):
    """Another Quantara instance already holds the singleton lock (ADR-029)."""


# ── Interfaces ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Event:
    name: str
    payload: dict[str, Any]
    ts: datetime = field(default_factory=lambda: datetime.now(UTC))


class EventBus(Protocol):
    def publish(self, event: Event) -> None: ...
    def subscribe(self, name: str, handler: Callable[[Event], None]) -> Callable[[], None]: ...


class Scheduler(Protocol):
    def add_cron_job(self, job_id: str, func: Callable[[], None], **cron: Any) -> None: ...
    def start(self) -> None: ...
    def shutdown(self) -> None: ...
    @property
    def running(self) -> bool: ...
    def job_ids(self) -> list[str]: ...


class QuoteStream(Protocol):
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def status(self) -> dict[str, Any]: ...


class JobRunner(Protocol):
    def submit(self, func: Callable[..., Any], *args: Any) -> Future[Any]: ...
    def shutdown(self) -> None: ...


# ── In-process implementations (v1) ──────────────────────────────────────────


class InProcessEventBus:
    """Thread-safe synchronous pub/sub. Handler errors are logged, never swallowed silently."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[Callable[[Event], None]]] = defaultdict(list)
        self._lock = threading.Lock()
        self._active = True

    def publish(self, event: Event) -> None:
        if not self._active:
            log.warning("event_dropped_bus_stopped", event_name=event.name)
            return
        with self._lock:
            handlers = list(self._handlers.get(event.name, ())) + list(self._handlers.get("*", ()))
        for handler in handlers:
            try:
                handler(event)
            except Exception:
                log.exception("event_handler_failed", event_name=event.name)

    def subscribe(self, name: str, handler: Callable[[Event], None]) -> Callable[[], None]:
        with self._lock:
            self._handlers[name].append(handler)

        def unsubscribe() -> None:
            with self._lock:
                if handler in self._handlers.get(name, []):
                    self._handlers[name].remove(handler)

        return unsubscribe

    def stop(self) -> None:
        self._active = False


class APSchedulerScheduler:
    def __init__(self) -> None:
        self._sched = BackgroundScheduler(timezone="UTC")

    def add_cron_job(self, job_id: str, func: Callable[[], None], **cron: Any) -> None:
        self._sched.add_job(
            func, "cron", id=job_id, replace_existing=True, coalesce=True, max_instances=1, **cron
        )

    def start(self) -> None:
        if not self._sched.running:
            self._sched.start()

    def shutdown(self) -> None:
        if self._sched.running:
            self._sched.shutdown(wait=False)

    @property
    def running(self) -> bool:
        return bool(self._sched.running)

    def job_ids(self) -> list[str]:
        return sorted(job.id for job in self._sched.get_jobs())


class UnconfiguredQuoteStream:
    """Honest placeholder until P1: no upstream provider is configured, so nothing streams.

    It reports its state; it never emits quotes."""

    def __init__(self, reason: str) -> None:
        self._reason = reason

    def start(self) -> None:
        log.info("quote_stream_not_started", reason=self._reason)

    def stop(self) -> None:
        return None

    def status(self) -> dict[str, Any]:
        return {"state": "not_configured", "reason": self._reason, "symbols": 0}


class LocalJobRunner:
    """Process pool for CPU-heavy engine work (bootstrap, backtests); created lazily."""

    def __init__(self, max_workers: int | None = None) -> None:
        self._max_workers = max_workers
        self._pool: ProcessPoolExecutor | None = None
        self._lock = threading.Lock()
        self._closed = False

    def submit(self, func: Callable[..., Any], *args: Any) -> Future[Any]:
        with self._lock:
            if self._closed:
                msg = "job runner is shut down"
                raise RuntimeError(msg)
            if self._pool is None:
                self._pool = ProcessPoolExecutor(max_workers=self._max_workers)
            return self._pool.submit(func, *args)

    def shutdown(self) -> None:
        with self._lock:
            self._closed = True
            if self._pool is not None:
                self._pool.shutdown(wait=False, cancel_futures=True)
                self._pool = None


# ── Singleton guard ──────────────────────────────────────────────────────────


class SingletonGuard:
    def __init__(
        self,
        dsn: str,
        lock_key: int,
        *,
        watchdog_seconds: float = 5.0,
        on_lost: Callable[[str], None] | None = None,
    ) -> None:
        self._dsn = dsn
        self._key = lock_key
        self._interval = watchdog_seconds
        self._on_lost = on_lost
        self._conn: psycopg.Connection[Any] | None = None
        self._held = False
        self._lost_reason: str | None = None
        self._backend_pid: int | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def held(self) -> bool:
        return self._held

    def set_on_lost(self, callback: Callable[[str], None]) -> None:
        self._on_lost = callback

    @property
    def backend_pid(self) -> int | None:
        return self._backend_pid

    def acquire(self) -> bool:
        conn = psycopg.connect(self._dsn, autocommit=True, application_name="quantara-singleton")
        row = conn.execute(
            "SELECT pg_try_advisory_lock(%s), pg_backend_pid()", (self._key,)
        ).fetchone()
        if row is None or not row[0]:
            conn.close()
            return False
        self._conn = conn
        self._backend_pid = int(row[1])
        self._held = True
        self._lost_reason = None
        self._stop.clear()
        self._thread = threading.Thread(target=self._watch, name="singleton-watchdog", daemon=True)
        self._thread.start()
        log.info("singleton_lock_acquired", lock_key=self._key, backend_pid=self._backend_pid)
        return True

    def _watch(self) -> None:
        while not self._stop.wait(self._interval):
            if not self.check():
                return

    def check(self) -> bool:
        """Verify the lock connection is alive. Session advisory locks live exactly as long
        as their session, so a live session means the lock is still held."""
        with self._lock:
            if not self._held or self._conn is None:
                return False
            try:
                self._conn.execute("SELECT 1").fetchone()
                return True
            except psycopg.Error as exc:
                self._mark_lost(f"lock connection lost: {exc.__class__.__name__}")
                return False

    def _mark_lost(self, reason: str) -> None:
        self._held = False
        self._lost_reason = reason
        log.error("singleton_lock_lost", reason=reason)
        try:
            if self._conn is not None:
                self._conn.close()
        except psycopg.Error:
            log.warning("singleton_conn_close_failed")
        self._conn = None
        if self._on_lost is not None:
            self._on_lost(reason)

    def release(self) -> None:
        self._stop.set()
        with self._lock:
            if self._conn is not None:
                try:
                    if self._held:
                        self._conn.execute("SELECT pg_advisory_unlock(%s)", (self._key,))
                finally:
                    self._conn.close()
                    self._conn = None
            self._held = False
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=self._interval + 1)

    def status(self) -> dict[str, Any]:
        return {
            "held": self._held,
            "lock_key": self._key,
            "backend_pid": self._backend_pid,
            "lost_reason": self._lost_reason,
        }


# ── Runtime container ────────────────────────────────────────────────────────


class Runtime:
    """Owns the singleton duties. ``start`` raises ``SingletonHeldError`` if not the leader."""

    def __init__(
        self,
        guard: SingletonGuard,
        scheduler: Scheduler,
        quote_stream: QuoteStream,
        event_bus: InProcessEventBus,
        jobs: JobRunner,
        *,
        scheduler_enabled: bool = True,
        lock_wait_seconds: float = 0.0,
    ) -> None:
        self.guard = guard
        self._lock_wait = lock_wait_seconds
        self.scheduler = scheduler
        self.quote_stream = quote_stream
        self.event_bus = event_bus
        self.jobs = jobs
        self._scheduler_enabled = scheduler_enabled
        self._duties_running = False
        self.started_at: datetime | None = None
        guard.set_on_lost(self.stop_duties)

    def start(self) -> None:
        deadline = time.monotonic() + self._lock_wait
        acquired = self.guard.acquire()
        while not acquired and time.monotonic() < deadline:
            # A rolling deploy: the previous instance still runs. Its lock is released when it
            # stops (session advisory lock), so wait for it instead of failing straight away.
            log.info("singleton_lock_waiting", seconds_left=round(deadline - time.monotonic()))
            time.sleep(min(2.0, max(0.0, deadline - time.monotonic())))
            acquired = self.guard.acquire()
        if not acquired:
            msg = (
                "Another Quantara instance holds the singleton lock (ADR-029). v1 supports "
                "exactly one instance; stop the other instance first."
            )
            raise SingletonHeldError(msg)
        if self._scheduler_enabled:
            self.scheduler.start()
        self.quote_stream.start()
        self._duties_running = True
        self.started_at = datetime.now(UTC)

    def stop_duties(self, reason: str) -> None:
        if not self._duties_running:
            return
        log.error("singleton_duties_stopping", reason=reason)
        self.scheduler.shutdown()
        self.quote_stream.stop()
        self.event_bus.stop()
        self.jobs.shutdown()
        self._duties_running = False

    def shutdown(self) -> None:
        self.stop_duties("shutdown")
        self.guard.release()

    @property
    def ready(self) -> bool:
        return self.guard.held and self._duties_running

    def status(self) -> dict[str, Any]:
        return {
            "role": "all",
            "ready": self.ready,
            "singleton": self.guard.status(),
            "scheduler": {
                "enabled": self._scheduler_enabled,
                "running": self.scheduler.running,
                "jobs": self.scheduler.job_ids(),
            },
            "quote_stream": self.quote_stream.status(),
            "started_at": self.started_at.isoformat() if self.started_at else None,
        }
