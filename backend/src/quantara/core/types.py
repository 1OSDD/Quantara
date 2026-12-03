"""Typed financial data contracts shared by every layer.

- ``Freshness``: docs/MARKET_DATA_RESEARCH.md §6 (canonical IDs, AGENTS.md §4).
- ``PriceBasis`` / ``ReturnClass``: ADR-030 (price-return vs total-return distinction).
- ``Metric``: the wrapped value every number travels in (docs/ARCHITECTURE.md §6, FR-GLB-01).

These are contracts, not data: nothing in this module produces a financial number.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Freshness(StrEnum):
    LIVE = "LIVE"
    DELAYED = "DELAYED"
    END_OF_DAY = "END_OF_DAY"
    MARKET_CLOSED = "MARKET_CLOSED"
    STALE = "STALE"
    CACHED = "CACHED"
    UNAVAILABLE = "UNAVAILABLE"
    REPLAY = "REPLAY"


# Severity order used for the top-bar "worst visible state" summary (UI_UX_SPEC §3).
# REPLAY is handled separately: it is never "worse" or "better", it is a mode and must be shown.
_FRESHNESS_SEVERITY: dict[Freshness, int] = {
    Freshness.LIVE: 0,
    Freshness.DELAYED: 1,
    Freshness.END_OF_DAY: 2,
    Freshness.MARKET_CLOSED: 2,
    Freshness.CACHED: 3,
    Freshness.STALE: 4,
    Freshness.UNAVAILABLE: 5,
}


def worst_freshness(states: list[Freshness]) -> Freshness | None:
    """Worst state among ``states``; REPLAY dominates because it must be impossible to miss."""
    if not states:
        return None
    if Freshness.REPLAY in states:
        return Freshness.REPLAY
    return max(states, key=lambda s: _FRESHNESS_SEVERITY[s])


class PriceBasis(StrEnum):
    """How a daily price series is adjusted (ADR-030, docs/FINANCIAL_MODELS.md §1.1)."""

    SPLIT_DIVIDEND = "split_dividend"  # provider total-return adjusted
    RECONSTRUCTED = "reconstructed"  # split-adjusted closes + split-adjusted cash dividends
    SPLIT_ONLY = "split_only"  # price return: dividends excluded

    @property
    def return_class(self) -> ReturnClass:
        if self is PriceBasis.SPLIT_ONLY:
            return ReturnClass.PRICE_RETURN
        return ReturnClass.TOTAL_RETURN

    @property
    def label(self) -> str:
        return {
            PriceBasis.SPLIT_DIVIDEND: "Total return",
            PriceBasis.RECONSTRUCTED: "Total return (reconstructed)",
            PriceBasis.SPLIT_ONLY: "Price return: excludes dividends",
        }[self]


class ReturnClass(StrEnum):
    TOTAL_RETURN = "total_return"
    PRICE_RETURN = "price_return"
    MIXED = "mixed"  # only ever a property of a multi-asset computation, never of a series


class Unit(StrEnum):
    RATIO = "ratio"  # 0.1432 == 14.32 %; the UI formats it
    USD = "usd"
    COUNT = "count"
    DAYS = "days"
    BPS = "bps"
    INDEX = "index"  # rebased value index (e.g. 100 at start)
    YEARS = "years"
    UNITLESS = "unitless"


class WarningCode(StrEnum):
    DATA_BASIS_PRICE_ONLY = "DATA_BASIS_PRICE_ONLY"
    DATA_STALE_INPUT = "DATA_STALE_INPUT"
    DATA_SHORT_HISTORY = "DATA_SHORT_HISTORY"
    MODEL_ESTIMATE_UNSTABLE = "MODEL_ESTIMATE_UNSTABLE"


class MetricWarning(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: WarningCode
    message: str
    assets: tuple[str, ...] = ()


class Source(BaseModel):
    """Provenance of a value (CLAUDE.md rule 6)."""

    model_config = ConfigDict(frozen=True)

    provider: str | None = None
    dataset_snapshot: str | None = None
    basis: PriceBasis | None = None
    method: str | None = None
    window: str | None = None


class Metric(BaseModel):
    """A single wrapped value. A bare number never crosses the API boundary in a metric slot."""

    model_config = ConfigDict(frozen=True)

    value: float | None
    unit: Unit
    as_of: date | datetime | None
    freshness: Freshness
    source: Source
    return_derived: bool = Field(
        default=False, description="True if computed from returns; then source.basis is required"
    )
    warnings: tuple[MetricWarning, ...] = ()
    unavailable_reason: str | None = None

    @model_validator(mode="after")
    def _check_invariants(self) -> Self:
        if self.freshness is Freshness.UNAVAILABLE:
            if self.value is not None:
                msg = "UNAVAILABLE metrics must not carry a value (no fabricated numbers)"
                raise ValueError(msg)
            if not self.unavailable_reason:
                msg = "UNAVAILABLE metrics must state a reason"
                raise ValueError(msg)
        else:
            if self.value is None:
                msg = "a metric without a value must use freshness=UNAVAILABLE with a reason"
                raise ValueError(msg)
            if not math.isfinite(self.value):
                msg = "metric values must be finite"
                raise ValueError(msg)
            if self.as_of is None:
                msg = "a metric with a value must carry as_of"
                raise ValueError(msg)
        if self.return_derived and self.source.basis is None and self.value is not None:
            msg = "return-derived metrics must declare source.basis (ADR-030)"
            raise ValueError(msg)
        return self

    @classmethod
    def unavailable(cls, unit: Unit, reason: str, source: Source | None = None) -> Metric:
        return cls(
            value=None,
            unit=unit,
            as_of=None,
            freshness=Freshness.UNAVAILABLE,
            source=source or Source(),
            unavailable_reason=reason,
        )
