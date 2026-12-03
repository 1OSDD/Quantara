"""Freshness classification of stored daily data (docs/MARKET_DATA_RESEARCH.md §6).

The state is derived from the date of the latest stored bar versus the latest bar a provider can
be expected to have published. It never upgrades data that is missing: no stored bar means
``UNAVAILABLE``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from quantara.core.types import Freshness
from quantara.data.calendar import last_completed_session, sessions_after

CRYPTO_TYPES = frozenset({"CRYPTO_SPOT"})


@dataclass(frozen=True)
class FreshnessState:
    freshness: Freshness
    as_of: date | None
    expected: date
    lag: int  # sessions (equities) or days (crypto) behind the expected bar
    message: str  # plain language, shown to investors


def expected_latest(instrument_type: str, now: datetime) -> date:
    if instrument_type in CRYPTO_TYPES:
        # Daily crypto bars are UTC days; the last complete one is yesterday (UTC).
        return (now.astimezone(UTC) - timedelta(days=1)).date()
    return last_completed_session(now)


def classify(instrument_type: str, last_bar: date | None, now: datetime) -> FreshnessState:
    expected = expected_latest(instrument_type, now)
    if last_bar is None:
        return FreshnessState(
            Freshness.UNAVAILABLE, None, expected, -1, "No price data has been loaded yet."
        )
    if instrument_type in CRYPTO_TYPES:
        lag = max(0, (expected - last_bar).days)
    else:
        lag = sessions_after(last_bar, expected, today=now.date())
    if lag == 0:
        return FreshnessState(
            Freshness.END_OF_DAY,
            last_bar,
            expected,
            0,
            f"Closing prices as of {last_bar:%b %d, %Y}.",
        )
    return FreshnessState(
        Freshness.STALE,
        last_bar,
        expected,
        lag,
        f"Prices last updated {last_bar:%b %d, %Y}; newer data has not been loaded yet.",
    )
