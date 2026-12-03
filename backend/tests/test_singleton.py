"""ADR-029 single-instance enforcement."""

from __future__ import annotations

import secrets
import threading
import time

import psycopg
import pytest
from fastapi.testclient import TestClient

from quantara.api.app import build_runtime, create_app
from quantara.core.db import libpq_dsn
from quantara.core.runtime import SingletonGuard, SingletonHeldError
from tests.conftest import TEST_DB_URL, make_test_settings

pytestmark = pytest.mark.db
DSN = libpq_dsn(TEST_DB_URL)


def _key() -> int:
    return secrets.randbelow(2**31 - 1) + 1


def test_second_guard_cannot_acquire() -> None:
    key = _key()
    first = SingletonGuard(DSN, key, watchdog_seconds=0.2)
    second = SingletonGuard(DSN, key, watchdog_seconds=0.2)
    try:
        assert first.acquire()
        assert not second.acquire()
        first.release()
        assert second.acquire()  # released lock can be taken over
    finally:
        first.release()
        second.release()


def test_second_runtime_refuses_to_start(clean_db: object) -> None:
    settings = make_test_settings()
    leader = build_runtime(settings)
    follower = build_runtime(settings)
    leader.start()
    try:
        with pytest.raises(SingletonHeldError):
            follower.start()
        assert not follower.ready
    finally:
        leader.shutdown()


def test_second_app_instance_fails_startup(clean_db: object) -> None:
    settings = make_test_settings()
    with TestClient(create_app(settings)) as first:
        assert first.get("/readyz").json()["ready"] is True
        with pytest.raises(SingletonHeldError), TestClient(create_app(settings)):
            pass


def test_losing_the_lock_stops_duties_and_readiness(clean_db: object) -> None:
    settings = make_test_settings(QUANTARA_SCHEDULER_ENABLED=True)
    runtime = build_runtime(settings)
    runtime.start()
    try:
        assert runtime.ready
        assert runtime.scheduler.running
        pid = runtime.guard.backend_pid
        with psycopg.connect(DSN, autocommit=True) as admin:
            admin.execute("SELECT pg_terminate_backend(%s)", (pid,))
        deadline = time.monotonic() + 5
        while runtime.guard.held and time.monotonic() < deadline:
            time.sleep(0.05)
        assert not runtime.guard.held
        assert not runtime.ready
        assert not runtime.scheduler.running
        assert runtime.guard.status()["lost_reason"]
    finally:
        runtime.shutdown()


def test_a_new_instance_waits_for_the_previous_one_to_stop(clean_db: object) -> None:
    # Railway-style rolling deploy: the new container starts while the old one still runs.
    settings = make_test_settings(QUANTARA_SINGLETON_WAIT_SECONDS=10)
    leader = build_runtime(settings)
    follower = build_runtime(settings)
    leader.start()
    started = threading.Thread(target=follower.start)
    try:
        started.start()
        time.sleep(0.5)
        assert not follower.ready  # still waiting while the leader holds the lock
        leader.shutdown()
        started.join(timeout=10)
        assert follower.ready
    finally:
        leader.shutdown()
        follower.shutdown()


def test_waiting_for_the_lock_gives_up_after_the_limit(clean_db: object) -> None:
    settings = make_test_settings(QUANTARA_SINGLETON_WAIT_SECONDS=1)
    leader = build_runtime(settings)
    follower = build_runtime(settings)
    leader.start()
    try:
        began = time.monotonic()
        with pytest.raises(SingletonHeldError):
            follower.start()
        assert time.monotonic() - began >= 1
    finally:
        leader.shutdown()
