"""Read stored series for analysis: closes with their basis/provider, and the risk-free rate."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.core.types import PriceBasis
from quantara.data.models import Instrument, PriceBarDaily, RateObservation

RISK_FREE_SERIES = "DGS3MO"


@dataclass(frozen=True)
class CloseSeries:
    symbol: str
    instrument_type: str
    closes: pd.Series  # indexed by session date (datetime.date), ascending
    basis: PriceBasis
    provider: str
    flagged_days: int  # bars flagged "suspect" by L1 validation (kept, never altered)

    @property
    def last_date(self) -> date | None:
        return self.closes.index[-1] if len(self.closes) else None


def load_closes(
    db: Session, symbols: Sequence[str], start: date | None = None
) -> dict[str, CloseSeries]:
    """Closing prices per symbol. Symbols without stored bars are absent from the result."""
    if not symbols:
        return {}
    types = {
        sym: typ
        for sym, typ in db.execute(
            select(Instrument.symbol, Instrument.type).where(Instrument.symbol.in_(symbols))
        )
    }
    q = select(
        PriceBarDaily.symbol,
        PriceBarDaily.session_date,
        PriceBarDaily.close,
        PriceBarDaily.adj_basis,
        PriceBarDaily.provider,
        PriceBarDaily.quality,
    ).where(PriceBarDaily.symbol.in_(symbols))
    if start:
        q = q.where(PriceBarDaily.session_date >= start)
    rows = db.execute(q.order_by(PriceBarDaily.symbol, PriceBarDaily.session_date)).all()
    grouped: dict[str, list[tuple[date, float, str, str, str]]] = {}
    for sym, d, close, basis, provider, quality in rows:
        grouped.setdefault(sym, []).append((d, close, basis, provider, quality))
    out: dict[str, CloseSeries] = {}
    for sym, items in grouped.items():
        bases = {i[2] for i in items}
        if len(bases) != 1:  # ingestion replaces whole series on basis change; guard anyway
            msg = f"{sym}: stored series mixes bases {sorted(bases)}"
            raise RuntimeError(msg)
        out[sym] = CloseSeries(
            symbol=sym,
            instrument_type=types.get(sym, "EQUITY"),
            closes=pd.Series([i[1] for i in items], index=[i[0] for i in items], dtype=float),
            basis=PriceBasis(items[0][2]),
            # A series continued through the ADR-032 overlap chain names every provider, oldest
            # first ("tiingo+alpaca"), so provenance shows where the history and the latest
            # closes came from.
            provider="+".join(dict.fromkeys(i[3] for i in items)),
            flagged_days=sum(1 for i in items if i[4] != "ok"),
        )
    return out


def load_ohlc(db: Session, symbol: str, start: date | None = None) -> list[PriceBarDaily]:
    q = select(PriceBarDaily).where(PriceBarDaily.symbol == symbol)
    if start:
        q = q.where(PriceBarDaily.session_date >= start)
    return list(db.scalars(q.order_by(PriceBarDaily.session_date)))


def load_risk_free(db: Session, start: date | None = None) -> pd.Series:
    """DGS3MO in percent per annum, indexed by observation date (no fill applied here)."""
    q = select(RateObservation.obs_date, RateObservation.value_pct).where(
        RateObservation.series_id == RISK_FREE_SERIES
    )
    if start:
        q = q.where(RateObservation.obs_date >= start)
    rows = db.execute(q.order_by(RateObservation.obs_date)).all()
    return pd.Series([r[1] for r in rows], index=[r[0] for r in rows], dtype=float)


def latest_rate(db: Session, series_id: str, on_or_before: date) -> tuple[date, float] | None:
    """Latest observation of a rate series (percent per annum) on or before a date."""
    row = db.execute(
        select(RateObservation.obs_date, RateObservation.value_pct)
        .where(RateObservation.series_id == series_id, RateObservation.obs_date <= on_or_before)
        .order_by(RateObservation.obs_date.desc())
        .limit(1)
    ).first()
    return (row[0], float(row[1])) if row else None
