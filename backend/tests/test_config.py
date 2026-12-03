"""Settings parsing that hosted deployments rely on."""

from __future__ import annotations

import pytest

from quantara.core.config import Settings


@pytest.mark.parametrize(
    "given",
    [
        "postgres://user:pw@db.internal:5432/railway",
        "postgresql://user:pw@db.internal:5432/railway",
        "postgresql+psycopg://user:pw@db.internal:5432/railway",
    ],
)
def test_hosted_postgres_urls_use_the_psycopg_driver(given: str) -> None:
    s = Settings(_env_file=None, QUANTARA_DATABASE_URL=given)  # type: ignore[call-arg]
    assert (
        s.database_url.get_secret_value() == "postgresql+psycopg://user:pw@db.internal:5432/railway"
    )


def test_the_lock_wait_defaults_to_failing_at_once() -> None:
    assert Settings(_env_file=None).singleton_wait_seconds == 0  # type: ignore[call-arg]
