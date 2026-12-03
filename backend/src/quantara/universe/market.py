"""Market Explorer service: instruments, prices and per-instrument statistics.

All numbers come from stored provider bars through the pure analytics engine; each is wrapped
in a ``Metric`` with provenance, freshness and price basis. When history is too short or data
is missing the metric is ``UNAVAILABLE`` with a plain-language reason: nothing is estimated
or filled in.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel
from sqlalchemy import Numeric, cast, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from quantara.analytics import metrics as am
from quantara.core.types import (
    Freshness,
    Metric,
    MetricWarning,
    PriceBasis,
    Source,
    Unit,
    WarningCode,
)
from quantara.data.freshness import CRYPTO_TYPES, classify
from quantara.data.models import (
    IngestionRun,
    Instrument,
    PriceBarDaily,
    RateObservation,
    WatchlistItem,
)
from quantara.data.series import CloseSeries, load_closes, load_ohlc
from quantara.knowledge.policy import load_policy
from quantara.universe.catalog import BENCHMARK_SYMBOL
from quantara.universe.reference import sp500

ASSET_CLASS_LABEL = {
    "equity": "Stocks",
    "bond": "Bonds",
    "commodity": "Commodities",
    "real_estate": "Real estate",
    "crypto": "Crypto",
    "cash": "Cash",
}
TYPE_LABEL = {"EQUITY": "Stock", "ETF": "Fund (ETF)", "CRYPTO_SPOT": "Cryptocurrency"}

Range = Literal["1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y", "MAX"]


class RiskLevel(BaseModel):
    level: str | None
    text: str
    policy: str


class InstrumentSummary(BaseModel):
    symbol: str
    name: str
    type: str
    type_label: str
    asset_class: str
    asset_class_label: str
    sector: str | None
    description: str
    has_data: bool
    freshness: Freshness
    freshness_message: str
    last_close: Metric
    change_1d: Metric
    return_1y: Metric
    risk: RiskLevel
    on_watchlist: bool = False
    # Market-list extras. ``spark`` is the last month of closes, for a shape-only sparkline (the
    # figures shown beside it are the wrapped metrics above).
    sub_industry: str | None = None
    index_weight: Metric | None = None
    weight_rank: int | None = None
    traded_value: Metric | None = None
    spark: list[float] = []


class PeriodReturn(BaseModel):
    period: str
    label: str
    annualized: bool
    metric: Metric


class InstrumentDetail(InstrumentSummary):
    region: str | None
    tracks: str | None
    basis_label: str | None
    provider: str | None
    performance: list[PeriodReturn]
    volatility_1y: Metric
    max_drawdown_1y: Metric
    max_drawdown_all: Metric
    worst_day_95: Metric
    beta_1y: Metric
    history_start: date | None
    sector_source: str | None
    explanations: dict[str, str]


class PricePoint(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float


class PriceHistory(BaseModel):
    symbol: str
    range: str
    basis_label: str | None
    provider: str | None
    freshness: Freshness
    points: list[PricePoint]


EXPLANATIONS = {
    "return": "How much the price changed over the period. Past performance does not "
    "predict future results.",
    "volatility": "How much the price typically swings in a year. Higher means a bumpier ride.",
    "max_drawdown": "The biggest fall from a high point to a later low point.",
    "worst_day_95": "On 95 out of 100 trading days in the last year, the daily loss was "
    "smaller than this.",
    "beta": "How strongly it tends to move with the overall US stock market (S&P 500 = 1).",
    "price_only": "This price history excludes dividends, so returns are understated for "
    "dividend-paying investments.",
}


def _periods(inst_type: str) -> int:
    return am.CALENDAR_DAYS if inst_type in CRYPTO_TYPES else am.TRADING_DAYS


def _source(cs: CloseSeries, method: str, window: str | None = None) -> Source:
    return Source(provider=cs.provider, basis=cs.basis, method=method, window=window)


def _warnings(cs: CloseSeries) -> tuple[MetricWarning, ...]:
    if cs.basis is PriceBasis.SPLIT_ONLY:
        return (
            MetricWarning(
                code=WarningCode.DATA_BASIS_PRICE_ONLY,
                message=EXPLANATIONS["price_only"],
                assets=(cs.symbol,),
            ),
        )
    return ()


def _value_metric(
    cs: CloseSeries,
    fresh: Freshness,
    unit: Unit,
    method: str,
    compute: Callable[[], float],
    *,
    window: str | None = None,
    return_derived: bool = True,
) -> Metric:
    try:
        value = compute()
    except am.InsufficientDataError:
        return Metric.unavailable(
            unit, "Not enough price history yet.", _source(cs, method, window)
        )
    if not np.isfinite(value):
        return Metric.unavailable(unit, "Could not be calculated.", _source(cs, method, window))
    return Metric(
        value=value,
        unit=unit,
        as_of=cs.last_date,
        freshness=fresh,
        source=_source(cs, method, window),
        return_derived=return_derived,
        warnings=_warnings(cs) if return_derived else (),
    )


def _window(closes: pd.Series, start: date) -> pd.Series | None:
    """Closes from the last close at or before ``start`` to the end; None if history is short."""
    before = closes[closes.index <= start]
    if before.empty:
        return None
    return closes[closes.index >= before.index[-1]]


def _range_start(last: date, period: str) -> date | None:
    offsets = {
        "1M": pd.DateOffset(months=1),
        "3M": pd.DateOffset(months=3),
        "6M": pd.DateOffset(months=6),
        "1Y": pd.DateOffset(years=1),
        "3Y": pd.DateOffset(years=3),
        "5Y": pd.DateOffset(years=5),
    }
    if period == "YTD":
        return date(last.year - 1, 12, 31)
    if period == "MAX":
        return None
    start: date = (pd.Timestamp(last) - offsets[period]).date()
    return start


def _period_return(cs: CloseSeries, fresh: Freshness, period: str) -> PeriodReturn:
    labels = {
        "1M": "1 month",
        "3M": "3 months",
        "YTD": "This year",
        "1Y": "1 year",
        "3Y": "3 years (per year)",
        "5Y": "5 years (per year)",
    }
    annualized = period in {"3Y", "5Y"}
    last = cs.last_date
    window = _window(cs.closes, _range_start(last, period) or last) if last else None

    def compute() -> float:
        if window is None or len(window) < 2:
            raise am.InsufficientDataError(period)
        p = window.to_numpy()
        if annualized:
            years = (window.index[-1] - window.index[0]).days / 365.25
            return float((p[-1] / p[0]) ** (1 / years) - 1)
        return am.total_return(p)

    method = "CAGR (calendar years)" if annualized else "price change"
    metric = _value_metric(cs, fresh, Unit.RATIO, method, compute, window=period)
    return PeriodReturn(period=period, label=labels[period], annualized=annualized, metric=metric)


def _risk_level(vol: Metric) -> RiskLevel:
    pol = load_policy("market")
    if vol.value is None:
        return RiskLevel(level=None, text="Not enough history to judge.", policy=pol.ref)
    for band in pol.data["volatility_bands"]:
        if band["max"] is None or vol.value < band["max"]:
            return RiskLevel(level=band["level"], text=band["text"], policy=pol.ref)
    return RiskLevel(level=None, text="Not enough history to judge.", policy=pol.ref)


def _last_year(cs: CloseSeries) -> pd.Series | None:
    last = cs.last_date
    return (
        _window(cs.closes, (pd.Timestamp(last) - pd.DateOffset(years=1)).date()) if last else None
    )


def _summary_parts(
    cs: CloseSeries | None, inst: Instrument, now: datetime
) -> tuple[Freshness, str, Metric, Metric, Metric, Metric]:
    state = classify(inst.type, cs.last_date if cs else None, now)
    if cs is None or cs.last_date is None:
        reason = "No price data has been loaded for this investment yet."
        na = Metric.unavailable(Unit.RATIO, reason)
        return state.freshness, state.message, Metric.unavailable(Unit.USD, reason), na, na, na
    fresh = state.freshness
    closes = cs.closes.to_numpy()
    periods = _periods(inst.type)
    min_vol = int(load_policy("market").data["min_history_sessions"]["volatility"])
    if inst.type in CRYPTO_TYPES:
        min_vol = am.CALENDAR_DAYS
    last_close = _value_metric(
        cs, fresh, Unit.USD, "close", lambda: float(closes[-1]), return_derived=False
    )
    change = _value_metric(
        cs, fresh, Unit.RATIO, "1-day change", lambda: am.total_return(closes[-2:]), window="1D"
    )
    year = _last_year(cs)
    ret_1y = _period_return(cs, fresh, "1Y").metric

    def vol() -> float:
        if year is None or len(year) < min_vol:
            raise am.InsufficientDataError("volatility")
        return am.volatility(am.simple_returns(year.to_numpy()), periods)

    vol_1y = _value_metric(cs, fresh, Unit.RATIO, "annualised volatility", vol, window="1Y")
    return fresh, state.message, last_close, change, ret_1y, vol_1y


SPARK_SESSIONS = 22  # about one month of trading days


def _weight_metric(symbol: str) -> tuple[Metric | None, int | None, str | None]:
    ref = sp500()
    c = ref.companies.get(symbol)
    if c is None:
        return None, None, None
    m = Metric(
        value=c.index_weight,
        unit=Unit.RATIO,
        as_of=date.fromisoformat(ref.weights_as_of),
        freshness=Freshness.END_OF_DAY,
        source=Source(provider=ref.weights_source, method="weight in the S&P 500 via SPY"),
    )
    return m, c.weight_rank, c.sub_industry


def _traded_value(cs: CloseSeries | None, last: tuple[date, float, float] | None) -> Metric | None:
    if cs is None or last is None or last[2] <= 0:
        return None
    return Metric(
        value=last[1] * last[2],
        unit=Unit.USD,
        as_of=last[0],
        freshness=Freshness.END_OF_DAY,
        source=Source(provider=cs.provider, method="close x volume, last session"),
    )


def _summary(
    inst: Instrument,
    cs: CloseSeries | None,
    now: datetime,
    watch: set[str],
    last_bar: tuple[date, float, float] | None = None,
) -> InstrumentSummary:
    fresh, msg, last_close, change, ret_1y, vol_1y = _summary_parts(cs, inst, now)
    if inst.type == "CASH":
        msg = "Cash has no market price; Quantara assumes it earns the 3-month US Treasury rate."
    weight, rank, sub_industry = _weight_metric(inst.symbol)
    spark = [] if cs is None else [float(x) for x in cs.closes.to_numpy()[-SPARK_SESSIONS:]]
    return InstrumentSummary(
        symbol=inst.symbol,
        name=inst.name,
        type=inst.type,
        type_label=TYPE_LABEL.get(inst.type, inst.type),
        asset_class=inst.asset_class,
        asset_class_label=ASSET_CLASS_LABEL.get(inst.asset_class, inst.asset_class),
        sector=inst.sector,
        description=inst.description,
        has_data=cs is not None,
        freshness=fresh,
        freshness_message=msg,
        last_close=last_close,
        change_1d=change,
        return_1y=ret_1y,
        risk=_risk_level(vol_1y),
        on_watchlist=inst.symbol in watch,
        sub_industry=sub_industry,
        index_weight=weight,
        weight_rank=rank,
        traded_value=_traded_value(cs, last_bar),
        spark=spark,
    )


def watchlist_symbols(db: Session, user_id: object) -> set[str]:
    return set(db.scalars(select(WatchlistItem.symbol).where(WatchlistItem.user_id == user_id)))


class _Snapshot:
    """Every instrument's summary, recomputed only when new prices arrive or the clock moves into
    a new hour (freshness depends on the time). One pass over ~420 days of closes for ~550
    instruments takes a couple of seconds; each request then filters and sorts in memory."""

    # The key itself scans the price table (~0.4 s at 850k rows), so it is re-checked at most
    # this often; new prices therefore appear within ``recheck_s`` seconds. Tests set it to 0.
    recheck_s: float = 30.0

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._key: tuple[object, ...] | None = None
        self._rows: list[InstrumentSummary] = []
        self._checked: float = float("-inf")
        self._hour: tuple[date, int] | None = None

    def get(self, db: Session, now: datetime) -> list[InstrumentSummary]:
        with self._lock:
            hour = (now.date(), now.hour)
            if hour == self._hour and time.monotonic() - self._checked < self.recheck_s:
                return self._rows
        # Count, newest write and an exact checksum of closes: any change to stored prices changes
        # it. The sum is taken in NUMERIC: a double-precision sum under parallel aggregation is
        # order-dependent, differs in its last bits between queries and would defeat the cache.
        count, newest, checksum = db.execute(
            select(
                func.count(),
                func.max(PriceBarDaily.ingested_at),
                func.sum(cast(PriceBarDaily.close, Numeric)),
            ).select_from(PriceBarDaily)
        ).one()
        n_inst = db.scalar(select(func.count()).select_from(Instrument))
        key = (count, newest, checksum, n_inst, *hour)
        with self._lock:
            if key == self._key:
                self._checked, self._hour = time.monotonic(), hour
                return self._rows
        rows = _compute_snapshot(db, now)
        with self._lock:
            self._key, self._rows = key, rows
            self._checked, self._hour = time.monotonic(), hour
        return rows


_SNAPSHOT = _Snapshot()


def _last_bars(
    db: Session, symbols: list[str], since: date
) -> dict[str, tuple[date, float, float]]:
    """Latest bar (date, close, volume) per symbol among bars on or after ``since``. The window
    keeps the query to recent rows; an instrument with no recent bar is stale and has no
    meaningful traded value anyway."""
    rows = db.execute(
        select(
            PriceBarDaily.symbol,
            PriceBarDaily.session_date,
            PriceBarDaily.close,
            PriceBarDaily.volume,
        )
        .where(PriceBarDaily.symbol.in_(symbols), PriceBarDaily.session_date >= since)
        .ext(distinct_on(PriceBarDaily.symbol))
        .order_by(PriceBarDaily.symbol, PriceBarDaily.session_date.desc())
    ).all()
    return {r[0]: (r[1], float(r[2]), float(r[3])) for r in rows}


def _compute_snapshot(db: Session, now: datetime) -> list[InstrumentSummary]:
    q = select(Instrument).where(Instrument.active.is_(True), Instrument.investable.is_(True))
    instruments = list(db.scalars(q.order_by(Instrument.tier, Instrument.symbol)))
    symbols = [i.symbol for i in instruments]
    start = (now - timedelta(days=420)).date()
    series = load_closes(db, symbols, start=start)
    last = _last_bars(db, symbols, (now - timedelta(days=14)).date())
    return [_summary(i, series.get(i.symbol), now, set(), last.get(i.symbol)) for i in instruments]


def market_snapshot(db: Session, now: datetime, watch: set[str]) -> list[InstrumentSummary]:
    rows = _SNAPSHOT.get(db, now)
    return [r.model_copy(update={"on_watchlist": True}) if r.symbol in watch else r for r in rows]


def _search_rank(row: InstrumentSummary, q: str) -> int | None:
    """0 = exact ticker, 1 = name starts with, 2 = ticker starts with, 3 = name contains a word
    starting with, 4 = contains anywhere. None = no match."""
    sym, name = row.symbol.lower(), row.name.lower()
    if sym == q or sym.replace("/usd", "") == q:
        return 0
    if name.startswith(q):
        return 1
    if sym.startswith(q):
        return 2
    if any(w.startswith(q) for w in name.replace(",", " ").split()):
        return 3
    if q in name or q in sym:
        return 4
    return None


def search(rows: list[InstrumentSummary], query: str) -> list[InstrumentSummary]:
    q = query.strip().lower()
    ranked = [(r, _search_rank(r, q)) for r in rows]
    hits = [(r, k) for r, k in ranked if k is not None]
    hits.sort(key=lambda x: (x[1], -(x[0].index_weight.value or 0) if x[0].index_weight else 0))
    return [r for r, _ in hits]


def list_instruments(
    db: Session,
    now: datetime,
    *,
    user_id: object,
    query: str | None = None,
    asset_class: str | None = None,
    watchlist_only: bool = False,
) -> list[InstrumentSummary]:
    watch = watchlist_symbols(db, user_id)
    rows = market_snapshot(db, now, watch)
    if asset_class:
        rows = [r for r in rows if r.asset_class == asset_class]
    if watchlist_only:
        rows = [r for r in rows if r.on_watchlist]
    if query and query.strip():
        return search(rows, query)
    return rows


Category = Literal[
    "all", "stocks", "etfs", "bonds", "commodities", "crypto", "real_estate", "cash", "watchlist"
]
Sort = Literal["size", "traded", "name", "change_1d", "return_1y"]


_CATEGORY: dict[str, Callable[[InstrumentSummary], bool]] = {
    "stocks": lambda r: r.type == "EQUITY",
    "etfs": lambda r: r.type == "ETF" and r.asset_class == "equity",
    "bonds": lambda r: r.asset_class == "bond",
    "commodities": lambda r: r.asset_class == "commodity",
    "crypto": lambda r: r.asset_class == "crypto",
    "real_estate": lambda r: (
        r.asset_class == "real_estate" or (r.type == "EQUITY" and r.sector == "Real Estate")
    ),
    "cash": lambda r: r.asset_class == "cash",
    "watchlist": lambda r: r.on_watchlist,
}


def in_category(r: InstrumentSummary, category: Category) -> bool:
    test = _CATEGORY.get(category)
    return True if test is None else test(r)


def _sort_value(r: InstrumentSummary, sort: Sort) -> float | str | None:
    match sort:
        case "name":
            return r.name.lower()
        case "size":
            return r.index_weight.value if r.index_weight else None
        case "traded":
            return r.traded_value.value if r.traded_value else None
        case "change_1d":
            return r.change_1d.value
        case "return_1y":
            return r.return_1y.value


def _traded_or_zero(r: InstrumentSummary) -> float:
    return r.traded_value.value or 0.0 if r.traded_value else 0.0


class MarketPage(BaseModel):
    total: int
    offset: int
    limit: int
    category: str
    sort: str
    sectors: list[str]
    items: list[InstrumentSummary]


def market_page(
    db: Session,
    now: datetime,
    *,
    user_id: object,
    category: Category = "stocks",
    sector: str | None = None,
    query: str | None = None,
    sort: Sort = "size",
    descending: bool = True,
    limit: int = 25,
    offset: int = 0,
) -> MarketPage:
    rows = [
        r
        for r in market_snapshot(db, now, watchlist_symbols(db, user_id))
        if in_category(r, category)
    ]
    sectors = sorted({r.sector for r in rows if r.sector})
    if sector:
        rows = [r for r in rows if r.sector == sector]
    if query and query.strip():
        rows = search(rows, query)  # relevance order when searching
    else:
        with_value = [r for r in rows if _sort_value(r, sort) is not None]
        without = [r for r in rows if _sort_value(r, sort) is None]
        with_value.sort(key=lambda r: _sort_value(r, sort), reverse=descending)  # type: ignore[arg-type, return-value]
        if sort == "size":  # funds and crypto have no index weight: most traded next
            without.sort(key=_traded_or_zero, reverse=True)
        else:
            without.sort(key=lambda r: r.name.lower())
        rows = with_value + without
    return MarketPage(
        total=len(rows),
        offset=offset,
        limit=limit,
        category=category,
        sort=sort,
        sectors=sectors,
        items=rows[offset : offset + limit],
    )


class OverviewTile(BaseModel):
    key: str
    label: str
    via: str | None  # e.g. "SPY, an ETF that tracks the S&P 500": never shown as the index level
    symbol: str | None
    value: Metric
    change: Metric
    spark: list[float]


class SectorMove(BaseModel):
    sector: str
    companies: int
    median_change_1d: Metric


class MarketOverview(BaseModel):
    session: date | None
    indicators: list[OverviewTile]
    gainers: list[InstrumentSummary]
    losers: list[InstrumentSummary]
    most_traded: list[InstrumentSummary]
    largest: list[InstrumentSummary]
    sectors: list[SectorMove]
    notes: list[str]


INDICATORS: tuple[tuple[str, str, str, str | None], ...] = (
    ("sp500", "S&P 500", "SPY", "SPY, an ETF that tracks the S&P 500"),
    ("nasdaq100", "Nasdaq-100", "QQQ", "QQQ, an ETF that tracks the Nasdaq-100"),
    ("dow", "Dow Jones", "DIA", "DIA, an ETF that tracks the Dow Jones Industrial Average"),
    ("russell2000", "Russell 2000", "IWM", "IWM, an ETF that tracks the Russell 2000"),
    ("gold", "Gold", "GLD", "GLD, an ETF that holds gold"),
    ("bitcoin", "Bitcoin", "BTC/USD", None),
)
YIELDS: tuple[tuple[str, str, str], ...] = (
    ("ust10y", "10-year Treasury yield", "DGS10"),
    ("ust2y", "2-year Treasury yield", "DGS2"),
)


def _yield_tile(db: Session, key: str, label: str, series_id: str) -> OverviewTile:
    rows = db.execute(
        select(RateObservation.obs_date, RateObservation.value_pct)
        .where(RateObservation.series_id == series_id)
        .order_by(RateObservation.obs_date.desc())
        .limit(66)
    ).all()[::-1]
    src = Source(provider="fred", method=f"{series_id} (H.15 constant maturity)")
    if len(rows) < 2:
        reason = "This interest rate has not been loaded yet."
        return OverviewTile(
            key=key,
            label=label,
            via=None,
            symbol=None,
            value=Metric.unavailable(Unit.RATIO, reason, src),
            change=Metric.unavailable(Unit.BPS, reason, src),
            spark=[],
        )
    (d1, v1), (_, v0) = rows[-1], rows[-2]
    return OverviewTile(
        key=key,
        label=label,
        via=None,
        symbol=None,
        value=Metric(
            value=v1 / 100, unit=Unit.RATIO, as_of=d1, freshness=Freshness.END_OF_DAY, source=src
        ),
        change=Metric(
            value=round((v1 - v0) * 100, 2),
            unit=Unit.BPS,
            as_of=d1,
            freshness=Freshness.END_OF_DAY,
            source=src,
        ),
        spark=[float(v) for _, v in rows[-SPARK_SESSIONS:]],
    )


def market_overview(db: Session, now: datetime, *, user_id: object) -> MarketOverview:
    rows = market_snapshot(db, now, watchlist_symbols(db, user_id))
    by_symbol = {r.symbol: r for r in rows}
    indicators: list[OverviewTile] = []
    for key, label, sym, via in INDICATORS:
        r = by_symbol.get(sym)
        if r is None:
            continue
        indicators.append(
            OverviewTile(
                key=key,
                label=label,
                via=via,
                symbol=sym,
                value=r.last_close,
                change=r.change_1d,
                spark=r.spark,
            )
        )
    indicators += [_yield_tile(db, *y) for y in YIELDS]

    stocks = [r for r in rows if r.type == "EQUITY" and r.change_1d.value is not None]
    # Movers compare like with like: only companies whose latest close is the latest session.
    session = max((r.last_close.as_of for r in stocks if r.last_close.as_of), default=None)
    current = [r for r in stocks if r.last_close.as_of == session]
    by_change = sorted(current, key=lambda r: r.change_1d.value or 0.0)
    traded = sorted(
        (r for r in current if r.traded_value),
        key=lambda r: -(r.traded_value.value or 0.0),  # type: ignore[union-attr]
    )
    largest = sorted(
        (r for r in rows if r.weight_rank is not None), key=lambda r: r.weight_rank or 0
    )
    sectors: dict[str, list[float]] = {}
    for r in current:
        if r.sector and r.change_1d.value is not None:
            sectors.setdefault(r.sector, []).append(r.change_1d.value)
    sector_moves = [
        SectorMove(
            sector=name,
            companies=len(vals),
            median_change_1d=Metric(
                value=float(np.median(vals)),
                unit=Unit.RATIO,
                as_of=session,
                freshness=Freshness.END_OF_DAY,
                source=Source(method="median 1-day change of the sector's S&P 500 companies"),
                return_derived=False,
            ),
        )
        for name, vals in sorted(sectors.items(), key=lambda kv: -float(np.median(kv[1])))
    ]
    notes = [
        "Index tiles show the price of an ETF that tracks the index, not the index level.",
        f"Company size order: {sp500().weight_label()}.",
        "Movers and sectors use S&P 500 companies with a closing price for the latest session.",
    ]
    return MarketOverview(
        session=session if isinstance(session, date) else None,
        indicators=indicators,
        gainers=[r for r in reversed(by_change) if (r.change_1d.value or 0) > 0][:8],
        losers=[r for r in by_change if (r.change_1d.value or 0) < 0][:8],
        most_traded=traded[:8],
        largest=largest[:10],
        sectors=sector_moves,
        notes=notes,
    )


def instrument_detail(
    db: Session, symbol: str, now: datetime, *, user_id: object
) -> InstrumentDetail | None:
    inst = db.get(Instrument, symbol)
    if inst is None or not inst.active:
        return None
    series = load_closes(db, [symbol, BENCHMARK_SYMBOL])
    cs = series.get(symbol)
    base = _summary(
        inst,
        cs,
        now,
        watchlist_symbols(db, user_id),
        _last_bars(db, [symbol], (now - timedelta(days=14)).date()).get(symbol),
    )
    reason = "No price data has been loaded for this investment yet."

    def na(unit: Unit = Unit.RATIO) -> Metric:
        return Metric.unavailable(unit, reason)

    if cs is None:
        perf: list[PeriodReturn] = []
        vol_1y = mdd_1y = mdd_all = var95 = beta_1y = na()
    else:
        fresh = base.freshness
        perf = [_period_return(cs, fresh, p) for p in ("1M", "3M", "YTD", "1Y", "3Y", "5Y")]
        periods = _periods(inst.type)
        year = _last_year(cs)
        year_r = am.simple_returns(year.to_numpy()) if year is not None and len(year) > 2 else None
        min_n = int(load_policy("market").data["min_history_sessions"]["volatility"])
        if inst.type in CRYPTO_TYPES:
            min_n = am.CALENDAR_DAYS

        def need_year() -> np.ndarray:
            if year_r is None or len(year_r) + 1 < min_n:
                raise am.InsufficientDataError("1y")
            return year_r

        vol_1y = _value_metric(
            cs,
            fresh,
            Unit.RATIO,
            "annualised volatility",
            lambda: am.volatility(need_year(), periods),
            window="1Y",
        )
        mdd_1y = _value_metric(
            cs,
            fresh,
            Unit.RATIO,
            "maximum drawdown",
            lambda: (
                am.max_drawdown(year.to_numpy() if year is not None else np.array([])).max_drawdown
            ),
            window="1Y",
        )
        mdd_all = _value_metric(
            cs,
            fresh,
            Unit.RATIO,
            "maximum drawdown",
            lambda: am.max_drawdown(cs.closes.to_numpy()).max_drawdown,
            window=f"since {cs.closes.index[0]:%Y-%m-%d}",
        )
        var95 = _value_metric(
            cs,
            fresh,
            Unit.RATIO,
            "historical 1-day VaR 95%",
            lambda: am.historical_var(need_year(), 0.95),
            window="1Y",
        )
        bench = series.get(BENCHMARK_SYMBOL)
        if symbol == BENCHMARK_SYMBOL or bench is None or year is None:
            beta_1y = Metric.unavailable(
                Unit.UNITLESS,
                "This is the market benchmark itself."
                if symbol == BENCHMARK_SYMBOL
                else "Market benchmark data is not loaded yet.",
            )
        else:
            joined = pd.concat([year, bench.closes], axis=1, join="inner").dropna()

            def beta() -> float:
                # Counted on the benchmark's calendar: the overlap must cover (almost) every
                # benchmark session of the year. A calendar year has ~250 sessions, and a 24/7
                # asset only overlaps on those, so a fixed 252 (or 365) could never be met.
                bench_year = bench.closes.loc[year.index[0] : year.index[-1]]
                if len(bench_year) < 0.9 * am.TRADING_DAYS or len(joined) < 0.95 * len(bench_year):
                    raise am.InsufficientDataError("beta")
                rets = am.simple_returns(joined.to_numpy())
                return am.beta(rets[:, 0], rets[:, 1])

            beta_1y = _value_metric(
                cs,
                fresh,
                Unit.UNITLESS,
                f"beta vs {BENCHMARK_SYMBOL} (tracking proxy)",
                beta,
                window="1Y",
            )
    return InstrumentDetail(
        **base.model_dump(),
        region=inst.region,
        tracks=inst.tracks,
        basis_label=cs.basis.label if cs else None,
        provider=cs.provider if cs else None,
        performance=perf,
        volatility_1y=vol_1y,
        max_drawdown_1y=mdd_1y,
        max_drawdown_all=mdd_all,
        worst_day_95=var95,
        beta_1y=beta_1y,
        history_start=cs.closes.index[0] if cs else None,
        sector_source=(
            f"GICS sector names (MSCI/S&P DJI) via {sp500().sectors_source}"
            if inst.symbol in sp500().companies
            else "GICS sector names (MSCI/S&P DJI); Quantara reference catalogue"
        )
        if inst.sector
        else None,
        explanations=EXPLANATIONS,
    )


def price_history(db: Session, symbol: str, rng: Range, now: datetime) -> PriceHistory | None:
    inst = db.get(Instrument, symbol)
    if inst is None:
        return None
    last = db.scalar(
        select(func.max(PriceBarDaily.session_date)).where(PriceBarDaily.symbol == symbol)
    )
    start = _range_start(last, rng) if last else None
    bars = load_ohlc(db, symbol, start)
    state = classify(inst.type, last, now)
    basis = PriceBasis(bars[0].adj_basis) if bars else None
    return PriceHistory(
        symbol=symbol,
        range=rng,
        basis_label=basis.label if basis else None,
        provider=bars[-1].provider if bars else None,
        freshness=state.freshness,
        points=[
            PricePoint(
                date=b.session_date,
                open=b.open,
                high=b.high,
                low=b.low,
                close=b.close,
                volume=b.volume,
            )
            for b in bars
        ],
    )


# ── Coverage diagnostics (Intelligence Lab → Data Sources) ─────────────────────────────────


class CoverageRow(BaseModel):
    category: str
    label: str
    total: int
    priced: int
    freshness: dict[str, int]


class CoverageRun(BaseModel):
    started_at: datetime
    finished_at: datetime | None
    trigger: str
    status: str
    rows_written: int
    updated: int
    unavailable: dict[str, str]
    deferred: list[str]
    flagged: dict[str, int]


class DataCoverage(BaseModel):
    """How much of the universe has a validated price, by category and freshness. Shown to the
    technical audience; investors see availability per investment instead."""

    latest_session: date | None
    rows: list[CoverageRow]
    runs: list[CoverageRun]


_COVERAGE_LABELS: tuple[tuple[Category, str], ...] = (
    ("stocks", "Stocks (S&P 500 and curated)"),
    ("etfs", "Stock ETFs"),
    ("bonds", "Bonds"),
    ("commodities", "Gold & commodities"),
    ("real_estate", "Real estate (REIT ETFs and REIT stocks)"),
    ("crypto", "Crypto"),
    ("all", "Whole universe"),
)


def data_coverage(db: Session, now: datetime, runs: int = 5) -> DataCoverage:
    rows = [r for r in market_snapshot(db, now, set()) if r.symbol != "CASH"]
    out: list[CoverageRow] = []
    for cat, label in _COVERAGE_LABELS:
        members = [r for r in rows if in_category(r, cat)]
        counts: dict[str, int] = {}
        for r in members:
            counts[r.freshness] = counts.get(r.freshness, 0) + 1
        out.append(
            CoverageRow(
                category=cat,
                label=label,
                total=len(members),
                priced=sum(1 for r in members if r.has_data),
                freshness=dict(sorted(counts.items())),
            )
        )
    latest = db.scalar(select(func.max(PriceBarDaily.session_date)))
    recent = db.scalars(
        select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(runs)
    ).all()
    return DataCoverage(
        latest_session=latest,
        rows=out,
        runs=[
            CoverageRun(
                started_at=r.started_at,
                finished_at=r.finished_at,
                trigger=r.trigger,
                status=r.status,
                rows_written=r.rows_written,
                updated=len(r.detail.get("updated") or {}),
                unavailable=dict(r.detail.get("unavailable") or {}),
                deferred=list(r.detail.get("deferred") or []),
                flagged=dict(r.detail.get("flagged") or {}),
            )
            for r in recent
        ],
    )
