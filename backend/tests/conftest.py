"""Shared fixtures. DB tests run against the dedicated test database (never the dev DB)."""

from __future__ import annotations

import os
import secrets
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from quantara.core.config import REPO_ROOT, Settings
from quantara.core.db import make_engine, make_session_factory
from quantara.universe.market import _SNAPSHOT

TEST_DB_URL = os.environ.get(
    "QUANTARA_TEST_DATABASE_URL",
    "postgresql+psycopg://quantara:quantara_dev@127.0.0.1:5433/quantara_test",
)
TABLES = (
    "decision_record",
    "audit_event",
    "session",
    "app_user",
    "instrument",
    "rate_observation",
    "ingestion_run",
    "provider_request",
    "inference_trace",
    "alert",
    "monitor_threshold",
)
APPEND_ONLY = ("decision_record", "audit_event")


def make_test_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "QUANTARA_ENV": "test",
        "QUANTARA_DATABASE_URL": TEST_DB_URL,
        "QUANTARA_SECRET_KEY": "test-secret-key-" + "x" * 32,
        "QUANTARA_SCHEDULER_ENABLED": False,
        # Random key: never collides with a dev server holding the real lock.
        "QUANTARA_SINGLETON_LOCK_KEY": secrets.randbelow(2**31 - 1) + 1,
        "QUANTARA_SINGLETON_WATCHDOG_SECONDS": 0.2,
        # Tests send many advisor turns quickly; the guard's own tests set limits explicitly.
        "ADVISOR_REQUESTS_PER_MINUTE": 0,
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    cfg = Config(str(REPO_ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "backend" / "migrations"))
    cfg.cmd_opts = type("Opts", (), {"x": [f"url={TEST_DB_URL}"]})()  # type: ignore[assignment]
    command.upgrade(cfg, "head")
    eng = make_engine(TEST_DB_URL)
    yield eng
    eng.dispose()


def _reset(eng: Engine) -> None:
    _SNAPSHOT.recheck_s = 0.0  # every request re-checks the stored prices in tests
    with eng.begin() as conn:
        for t in APPEND_ONLY:
            conn.execute(text(f"ALTER TABLE {t} DISABLE TRIGGER USER"))
        conn.execute(text(f"TRUNCATE {', '.join(TABLES)} CASCADE"))
        for t in APPEND_ONLY:
            conn.execute(text(f"ALTER TABLE {t} ENABLE TRIGGER USER"))


@pytest.fixture
def clean_db(engine: Engine) -> Iterator[Engine]:
    _reset(engine)
    yield engine
    _reset(engine)


@pytest.fixture
def session_factory(clean_db: Engine) -> sessionmaker[Session]:
    return make_session_factory(clean_db)


@pytest.fixture
def db(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    s = session_factory()
    try:
        yield s
    finally:
        s.rollback()
        s.close()


@pytest.fixture
def settings() -> Settings:
    return make_test_settings()


@pytest.fixture
def client(clean_db: Engine, settings: Settings) -> Iterator[TestClient]:
    from quantara.api.app import create_app

    app = create_app(settings, spa_dist=None)
    with TestClient(app, base_url="http://testserver") as c:
        yield c


@pytest.fixture
def market(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    """Multi-asset synthetic market (see tests/test_advisor.py::seed_market)."""
    from tests.test_advisor import seed_market

    return seed_market(session_factory)
