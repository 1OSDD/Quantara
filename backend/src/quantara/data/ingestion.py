"""Daily ingestion: route each instrument to a provider, fetch, validate (L1), store.

Routing (ADR-030 source order, applied to what is configured):
- crypto spot: Alpaca crypto bars (keyless; raw = total return for spot crypto);
- stocks/ETFs: Tiingo adjusted closes (total return) when TIINGO_API_TOKEN is set, else Alpaca
  split-adjusted bars (price return, labelled) when Alpaca keys are set, else unavailable.
- risk-free rate: FRED DGS3MO.

A series never mixes bases: when the route's basis differs from what is stored, the series is
re-fetched in full and replaced. Rate budgets are persistent (``provider_request``). A single
run at a time is enforced with a PostgreSQL advisory lock.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import structlog
from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session, sessionmaker

from quantara.core.config import Settings
from quantara.core.types import PriceBasis
from quantara.data.calendar import sessions_between
from quantara.data.contracts import DailyBar
from quantara.data.freshness import CRYPTO_TYPES, expected_latest
from quantara.data.models import (
    IngestionRun,
    Instrument,
    PriceBarDaily,
    ProviderRequest,
    RateObservation,
)
from quantara.data.providers import (
    AlpacaProvider,
    BudgetExhaustedError,
    FetchedSeries,
    FredProvider,
    ProviderError,
    ProviderNotConfiguredError,
    TiingoProvider,
    make_client,
)

log = structlog.get_logger(__name__)

INGEST_LOCK_KEY = 487_000_101
EQUITY_HISTORY_START = date(2016, 1, 4)  # Tiingo history used for the Tier C core
# Alpaca total-return bars are accepted from 2021 only: earlier bars disagree with Tiingo and with
# published index moves (12-19 March 2020). ADR-032, artifacts/experiments/recon_alpaca_tiingo.json
ALPACA_TR_HISTORY_START = date(2021, 1, 4)
ALPACA_HISTORY_CHUNK = 25  # symbols per history request: bounds memory on small machines
ALPACA_UPDATE_CHUNK = 200  # symbols per incremental request
CRYPTO_HISTORY_START = date(2021, 1, 1)  # earliest Alpaca crypto daily bar (P0 spike)
RATE_HISTORY_START = date(2015, 1, 1)
RISK_FREE_SERIES = "DGS3MO"
# Treasury constant-maturity yields shown in the market overview (FRED H.15, public domain).
RATE_SERIES = (RISK_FREE_SERIES, "DGS2", "DGS10")
SUSPECT_DAILY_MOVE = 0.5  # |close/prev - 1| above this is flagged for review, never altered

# Documented limits with a safety margin (docs/MARKET_DATA_RESEARCH.md §2; Quantara policy).
BUDGETS: dict[str, list[tuple[timedelta, int]]] = {
    "tiingo": [(timedelta(hours=1), 45), (timedelta(days=1), 900)],
    "alpaca": [(timedelta(minutes=1), 150)],
    "fred": [(timedelta(minutes=1), 60)],
}
TIINGO_UNIQUE_SYMBOLS_30D = 460  # 500 per month on Starter, keeping 40 in reserve (ADR-030)


class DbRequestGate:
    """Persistent request budget backed by ``provider_request`` (survives restarts)."""

    def __init__(self, factory: sessionmaker[Session], now: datetime | None = None) -> None:
        self._factory = factory
        self._now = now

    def _ts(self) -> datetime:
        return self._now or datetime.now(UTC)

    def acquire(self, provider: str, symbol: str | None) -> None:
        now = self._ts()
        with self._factory() as db:
            for window, limit in BUDGETS.get(provider, []):
                used = db.scalar(
                    select(func.count())
                    .select_from(ProviderRequest)
                    .where(ProviderRequest.provider == provider, ProviderRequest.ts > now - window)
                )
                if (used or 0) >= limit:
                    msg = f"{provider}: {limit} requests per {window} used"
                    raise BudgetExhaustedError(msg)
            if provider == "tiingo" and symbol:
                seen = set(
                    db.scalars(
                        select(ProviderRequest.symbol)
                        .where(
                            ProviderRequest.provider == "tiingo",
                            ProviderRequest.ts > now - timedelta(days=30),
                        )
                        .distinct()
                    )
                )
                if symbol not in seen and len(seen) >= TIINGO_UNIQUE_SYMBOLS_30D:
                    msg = "tiingo: monthly unique-symbol allowance reached"
                    raise BudgetExhaustedError(msg)

    def record(self, provider: str, symbol: str | None, status: int) -> None:
        with self._factory() as db:
            db.add(ProviderRequest(provider=provider, ts=self._ts(), symbol=symbol, status=status))
            db.commit()


@dataclass
class IngestionSummary:
    status: str  # ok | partial | failed | skipped
    rows_written: int = 0
    updated: dict[str, int] = field(default_factory=dict)
    up_to_date: list[str] = field(default_factory=list)
    unavailable: dict[str, str] = field(default_factory=dict)
    deferred: list[str] = field(default_factory=list)
    flagged: dict[str, int] = field(default_factory=dict)
    rejected: dict[str, int] = field(default_factory=dict)
    rates: dict[str, int] = field(default_factory=dict)
    run_id: str | None = None

    def detail(self) -> dict[str, Any]:
        return {
            "updated": self.updated,
            "up_to_date": len(self.up_to_date),
            "unavailable": self.unavailable,
            "deferred": self.deferred,
            "flagged": self.flagged,
            "rejected": self.rejected,
            "rates": self.rates,
        }


def validate_series(
    fs: FetchedSeries, instrument_type: str, prev_close: float | None, today: date
) -> tuple[list[DailyBar], dict[date, str]]:
    """L1 checks beyond the ``DailyBar`` contract: de-duplicate, keep only exchange sessions for
    exchange-traded instruments, and flag implausible moves. Returns bars and quality flags."""
    by_date: dict[date, DailyBar] = {}
    for b in fs.bars:
        by_date[b.session_date] = b  # duplicates: the provider's last value wins
    bars = sorted(by_date.values(), key=lambda b: b.session_date)
    if bars and instrument_type not in CRYPTO_TYPES:
        sessions = set(sessions_between(bars[0].session_date, bars[-1].session_date, today=today))
        dropped = [b.session_date for b in bars if b.session_date not in sessions]
        if dropped:
            fs.notes.append(f"dropped {len(dropped)} non-session bars")
        bars = [b for b in bars if b.session_date in sessions]
    flags: dict[date, str] = {}
    prev = prev_close
    for b in bars:
        if prev and abs(b.close / prev - 1) > SUSPECT_DAILY_MOVE:
            flags[b.session_date] = "suspect"
        prev = b.close
    return bars, flags


def _store(
    db: Session, fs: FetchedSeries, bars: list[DailyBar], flags: dict[date, str], now: datetime
) -> int:
    if not bars:
        return 0
    rows = [
        {
            "symbol": fs.symbol,
            "session_date": b.session_date,
            "open": b.open,
            "high": b.high,
            "low": b.low,
            "close": b.close,
            "volume": b.volume,
            "adj_basis": fs.basis.value,
            "provider": fs.provider,
            "quality": flags.get(b.session_date, "ok"),
            "ingested_at": now,
        }
        for b in bars
    ]
    stmt = insert(PriceBarDaily).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["symbol", "session_date"],
        set_={c: stmt.excluded[c] for c in rows[0] if c not in {"symbol", "session_date"}},
    )
    db.execute(stmt)
    return len(rows)


@dataclass
class _Plan:
    instrument: Instrument
    route: str  # "alpaca_crypto" | "tiingo" | "alpaca_stock"
    basis: PriceBasis
    start: date
    end: date
    replace: bool
    prev_close: float | None
    overlap: date | None = None  # last stored session, fetched again to chain the update


def chain_at_overlap(
    bars: list[DailyBar], overlap: date, stored_close: float
) -> list[DailyBar] | None:
    """Scale an incremental fetch so it continues the stored series (ADR-032).

    Adjusted closes are anchored to the day the provider computed them, so a later fetch of the
    same series sits on a different scale whenever a dividend or split happened in between. Both
    fetches are total-return series, so they differ by one constant factor; scaling the new bars by
    ``stored_close / provider_close(overlap)`` keeps every return exactly as the provider reports
    it, including a distribution on the first new day. Returns ``None`` when the provider has no
    bar for the overlap day (nothing is written; never guessed)."""
    ref = next((b for b in bars if b.session_date == overlap), None)
    if ref is None or ref.close <= 0:
        return None
    k = stored_close / ref.close
    return [
        DailyBar(
            session_date=b.session_date,
            open=b.open * k,
            high=b.high * k,
            low=b.low * k,
            close=b.close * k,
            volume=b.volume,
        )
        for b in bars
        if b.session_date > overlap
    ]


def _plan(
    db: Session, instruments: Iterable[Instrument], tiingo: bool, alpaca: bool, now: datetime
) -> tuple[list[_Plan], dict[str, str], list[str]]:
    latest = {
        row.symbol: row
        for row in db.execute(
            select(
                PriceBarDaily.symbol,
                PriceBarDaily.session_date,
                PriceBarDaily.close,
                PriceBarDaily.adj_basis,
            )
            .ext(distinct_on(PriceBarDaily.symbol))
            .order_by(PriceBarDaily.symbol, PriceBarDaily.session_date.desc())
        )
    }
    plans: list[_Plan] = []
    unavailable: dict[str, str] = {}
    up_to_date: list[str] = []
    for inst in instruments:
        last = latest.get(inst.symbol)
        if inst.type in CRYPTO_TYPES:
            route, basis, hist = "alpaca_crypto", PriceBasis.SPLIT_DIVIDEND, CRYPTO_HISTORY_START
        elif alpaca:
            # One batched request covers many symbols, so daily updates never hit Tiingo's hourly
            # limit; series first loaded from Tiingo continue through the overlap chain.
            route, basis, hist = "alpaca_stock", PriceBasis.SPLIT_DIVIDEND, ALPACA_TR_HISTORY_START
        elif tiingo:
            route, basis, hist = "tiingo", PriceBasis.SPLIT_DIVIDEND, EQUITY_HISTORY_START
        else:
            unavailable[inst.symbol] = "needs Tiingo or Alpaca credentials"
            continue
        end = expected_latest(inst.type, now)
        replace = last is not None and last.adj_basis != basis.value
        if last is None or replace:
            start, prev, overlap = hist, None, None
        else:
            if last.session_date >= end:
                up_to_date.append(inst.symbol)
                continue
            # Re-fetch the last stored day to chain the update (crypto bars are unadjusted, so
            # the factor is 1 there; the check still catches a provider revising history).
            start, prev, overlap = last.session_date, last.close, last.session_date
        if start > end:
            up_to_date.append(inst.symbol)
            continue
        plans.append(_Plan(inst, route, basis, start, end, replace, prev, overlap))
    return plans, unavailable, up_to_date


def run_ingestion(
    factory: sessionmaker[Session],
    settings: Settings,
    *,
    trigger: str,
    symbols: list[str] | None = None,
    now: datetime | None = None,
    client: httpx.Client | None = None,
) -> IngestionSummary:
    now = now or datetime.now(UTC)
    own_client = client is None
    http = client or make_client()
    gate = DbRequestGate(factory)
    alpaca = AlpacaProvider(settings, http, gate)
    tiingo = TiingoProvider(settings, http, gate)
    fred = FredProvider(settings, http, gate)
    summary = IngestionSummary(status="ok")

    lock_db = factory()
    try:
        got = lock_db.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": INGEST_LOCK_KEY})
        if not got.scalar():
            return IngestionSummary(status="skipped")
        with factory() as db:
            run = IngestionRun(started_at=now, trigger=trigger, status="running")
            db.add(run)
            db.commit()
            run_id = run.id
        summary.run_id = str(run_id)
        try:
            _ingest_bars(factory, summary, alpaca=alpaca, tiingo=tiingo, symbols=symbols, now=now)
            _ingest_rates(factory, summary, fred, now)
        except Exception as exc:  # recorded, then re-raised for the caller's error handling
            summary.status = "failed"
            summary.unavailable["_run"] = type(exc).__name__
            log.exception("ingestion.failed")
            raise
        finally:
            if summary.status == "ok" and (summary.deferred or summary.unavailable):
                summary.status = "partial"
            with factory() as db:
                run_row = db.get(IngestionRun, run_id)
                if run_row is not None:
                    run_row.finished_at = datetime.now(UTC)
                    run_row.status = summary.status
                    run_row.rows_written = summary.rows_written
                    run_row.detail = summary.detail()
                    db.commit()
        return summary
    finally:
        lock_db.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": INGEST_LOCK_KEY})
        lock_db.close()
        if own_client:
            http.close()


def _ingest_bars(
    factory: sessionmaker[Session],
    summary: IngestionSummary,
    *,
    alpaca: AlpacaProvider,
    tiingo: TiingoProvider,
    symbols: list[str] | None,
    now: datetime,
) -> None:
    with factory() as db:
        q = select(Instrument).where(
            Instrument.active.is_(True), Instrument.type.notin_(("INDEX", "RATE", "CASH"))
        )
        if symbols:
            q = q.where(Instrument.symbol.in_(symbols))
        instruments = list(db.scalars(q))
        plans, unavailable, up_to_date = _plan(
            db, instruments, tiingo.configured, alpaca.stocks_configured, now
        )
    summary.unavailable.update(unavailable)
    summary.up_to_date.extend(up_to_date)

    grouped: dict[tuple[str, date, date], list[_Plan]] = defaultdict(list)
    for p in plans:
        key = (
            (p.route, p.start, p.end)
            if p.route != "tiingo"
            else (p.instrument.symbol, p.start, p.end)
        )
        grouped[key].append(p)
    batches: list[list[_Plan]] = []
    for group in grouped.values():
        size = ALPACA_UPDATE_CHUNK if group[0].overlap else ALPACA_HISTORY_CHUNK
        batches.extend(group[i : i + size] for i in range(0, len(group), size))

    exhausted = False
    for group in batches:
        if exhausted:
            summary.deferred.extend(p.instrument.symbol for p in group)
            continue
        first = group[0]
        syms = [p.instrument.symbol for p in group]
        try:
            if first.route == "tiingo":
                result = tiingo.daily_bars(syms[0], first.start, first.end)
            else:
                result = alpaca.daily_bars(
                    syms,
                    first.start,
                    first.end,
                    crypto=first.route == "alpaca_crypto",
                    total_return=first.route == "alpaca_stock",
                    now=now,
                )
        except BudgetExhaustedError:
            exhausted = True
            summary.deferred.extend(syms)
            continue
        except (ProviderError, ProviderNotConfiguredError, httpx.HTTPError) as exc:
            for s in syms:
                summary.unavailable[s] = f"provider error: {type(exc).__name__}"
            continue
        for p in group:
            _apply(factory, summary, p, result.series.get(p.instrument.symbol), now)


def _apply(
    factory: sessionmaker[Session],
    summary: IngestionSummary,
    p: _Plan,
    fs: FetchedSeries | None,
    now: datetime,
) -> None:
    """Chain, validate and store one fetched series (or record why nothing was written)."""
    if fs is None or not fs.bars:
        if p.replace or p.prev_close is None:
            summary.unavailable[p.instrument.symbol] = "provider returned no bars"
        else:
            summary.up_to_date.append(p.instrument.symbol)
        return
    if p.overlap is not None and p.prev_close is not None:
        chained = chain_at_overlap(fs.bars, p.overlap, p.prev_close)
        if chained is None:
            summary.unavailable[p.instrument.symbol] = "provider has no bar for the overlap day"
            return
        if not chained:
            summary.up_to_date.append(p.instrument.symbol)
            return
        fs.bars = chained
    bars, flags = validate_series(fs, p.instrument.type, p.prev_close, now.date())
    with factory() as db:
        if p.replace:
            db.execute(delete(PriceBarDaily).where(PriceBarDaily.symbol == fs.symbol))
        n = _store(db, fs, bars, flags, now)
        db.commit()
    summary.rows_written += n
    summary.updated[fs.symbol] = n
    if flags:
        summary.flagged[fs.symbol] = len(flags)
    if fs.rejected:
        summary.rejected[fs.symbol] = fs.rejected


def _ingest_rates(
    factory: sessionmaker[Session], summary: IngestionSummary, fred: FredProvider, now: datetime
) -> None:
    for series_id in RATE_SERIES:
        _ingest_rate(factory, summary, fred, now, series_id)


def _ingest_rate(
    factory: sessionmaker[Session],
    summary: IngestionSummary,
    fred: FredProvider,
    now: datetime,
    series_id: str,
) -> None:
    with factory() as db:
        last = db.scalar(
            select(func.max(RateObservation.obs_date)).where(RateObservation.series_id == series_id)
        )
    start = (last + timedelta(days=1)) if last else RATE_HISTORY_START
    # H.15 publishes the previous business day's yield; skip the request when that is stored.
    if start > now.date() or (last is not None and last >= _previous_weekday(now.date())):
        return
    try:
        series = fred.observations(series_id, start)
    except BudgetExhaustedError:
        summary.deferred.append(series_id)
        return
    except (ProviderError, httpx.HTTPError) as exc:
        summary.unavailable[series_id] = f"provider error: {type(exc).__name__}"
        return
    if not series.observations:
        return
    rows = [
        {
            "series_id": series_id,
            "obs_date": d,
            "value_pct": v,
            "provider": "fred",
            "ingested_at": now,
        }
        for d, v in series.observations
    ]
    with factory() as db:
        stmt = insert(RateObservation).values(rows)
        db.execute(
            stmt.on_conflict_do_update(
                index_elements=["series_id", "obs_date"],
                set_={"value_pct": stmt.excluded.value_pct, "ingested_at": now},
            )
        )
        db.commit()
    summary.rates[series_id] = len(rows)
    summary.rows_written += len(rows)


def _previous_weekday(d: date) -> date:
    d -= timedelta(days=1)
    while d.weekday() >= 5:  # Saturday, Sunday
        d -= timedelta(days=1)
    return d
