"""NYSE (XNYS) market clock from ``exchange_calendars`` (docs/MARKET_DATA_RESEARCH.md §2.11).

This computes market *state* from the published exchange schedule; it is not market data.
Holiday rules are community-maintained; the P0 spike cross-checks them against NYSE's own list.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd
from pydantic import BaseModel

ET = ZoneInfo("America/New_York")
CALENDAR_SOURCE = "exchange_calendars XNYS"


class MarketStatus(BaseModel):
    exchange: Literal["XNYS"] = "XNYS"
    state: Literal["open", "closed"]
    reason: Literal["session", "pre_open", "after_close", "weekend", "holiday"]
    now_et: datetime
    session_date: date | None  # the session in progress, if open
    is_early_close: bool
    next_open_et: datetime
    next_close_et: datetime
    source: str = CALENDAR_SOURCE
    library_version: str


@lru_cache(maxsize=1)
def _calendar() -> xcals.ExchangeCalendar:
    today = pd.Timestamp.now(tz="UTC").normalize().tz_localize(None)
    return xcals.get_calendar(
        "XNYS", start=today - pd.Timedelta(days=400), end=today + pd.Timedelta(days=400)
    )


def _to_et(ts: pd.Timestamp) -> datetime:
    out: datetime = ts.tz_convert(ET).to_pydatetime()
    return out


def market_status(now: datetime) -> MarketStatus:
    if now.tzinfo is None:
        msg = "now must be timezone-aware"
        raise ValueError(msg)
    cal = _calendar()
    ts = pd.Timestamp(now).tz_convert("UTC")
    minute = ts.floor("min")
    is_open = bool(cal.is_open_on_minute(minute, ignore_breaks=True))
    next_open = cal.next_open(minute)
    next_close = cal.next_close(minute)
    local_date = now.astimezone(ET).date()
    session_label = pd.Timestamp(local_date)
    is_session_day = bool(cal.is_session(session_label))

    if is_open:
        session = cal.minute_to_session(minute)
        session_close = cal.session_close(session)
        regular_close_hour = 16
        early = _to_et(session_close).hour < regular_close_hour
        return MarketStatus(
            state="open",
            reason="session",
            now_et=now.astimezone(ET),
            session_date=session.date(),
            is_early_close=early,
            next_open_et=_to_et(next_open),
            next_close_et=_to_et(next_close),
            library_version=xcals.__version__,
        )

    if local_date.weekday() >= 5:
        reason: Literal["pre_open", "after_close", "weekend", "holiday"] = "weekend"
    elif not is_session_day:
        reason = "holiday"
    else:
        open_today = cal.session_open(session_label)
        reason = "pre_open" if ts < open_today else "after_close"
    return MarketStatus(
        state="closed",
        reason=reason,
        now_et=now.astimezone(ET),
        session_date=None,
        is_early_close=False,
        next_open_et=_to_et(next_open),
        next_close_et=_to_et(next_close),
        library_version=xcals.__version__,
    )


def holidays_between(start: date, end: date) -> list[date]:
    """Weekdays in [start, end] that are not XNYS sessions (full-day closures)."""
    cal = xcals.get_calendar("XNYS", start=pd.Timestamp(start), end=pd.Timestamp(end))
    sessions = {d.date() for d in cal.sessions}
    out: list[date] = []
    d = start
    while d <= end:
        if d.weekday() < 5 and d not in sessions:
            out.append(d)
        d += timedelta(days=1)
    return out


@lru_cache(maxsize=2)
def _history_calendar(today: date) -> xcals.ExchangeCalendar:
    return xcals.get_calendar(
        "XNYS", start=pd.Timestamp("2015-01-02"), end=pd.Timestamp(today) + pd.Timedelta(days=30)
    )


def sessions_between(start: date, end: date, *, today: date | None = None) -> list[date]:
    """XNYS session dates in [start, end] (2015 onwards)."""
    cal = _history_calendar(today or datetime.now(ET).date())
    labels = cal.sessions_in_range(pd.Timestamp(max(start, date(2015, 1, 2))), pd.Timestamp(end))
    return [d.date() for d in labels]


@lru_cache(maxsize=64)
def last_completed_session(now: datetime, *, settle_hours: float = 3.0) -> date:
    """Most recent session whose close was at least ``settle_hours`` ago: the latest daily bar a
    provider can be expected to have published (end-of-day data settles after the close)."""
    if now.tzinfo is None:
        msg = "now must be timezone-aware"
        raise ValueError(msg)
    local = now.astimezone(ET).date()
    cal = _history_calendar(local)
    ts = pd.Timestamp(now).tz_convert("UTC")
    for label in reversed(
        cal.sessions_in_range(pd.Timestamp(local) - pd.Timedelta(days=15), pd.Timestamp(local))
    ):
        if cal.session_close(label) + pd.Timedelta(hours=settle_hours) <= ts:
            session: date = label.date()
            return session
    msg = "no completed session in the last 15 days"
    raise RuntimeError(msg)


def sessions_after(last: date, expected: date, *, today: date | None = None) -> int:
    """Number of sessions in (last, expected]: how many daily bars are missing."""
    if last >= expected:
        return 0
    return len([d for d in sessions_between(last, expected, today=today) if d > last])
