"""Provider-independent market-data contracts (docs/MARKET_DATA_RESEARCH.md §5).

Adding a provider means implementing ``MarketDataProvider`` and declaring its
``ProviderCapabilities``; callers never change (upgrade path, ADR-012). Every result carries
provenance, including the adjustment and therefore the price basis (ADR-030).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import date, datetime
from enum import StrEnum
from typing import Literal, Protocol, Self, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from quantara.core.types import Freshness, PriceBasis


class InstrumentType(StrEnum):
    EQUITY = "EQUITY"
    ETF = "ETF"
    CRYPTO_SPOT = "CRYPTO_SPOT"
    INDEX = "INDEX"  # never investable (ADR-014)
    RATE = "RATE"
    CASH = "CASH"


class Adjustment(StrEnum):
    """What the provider applied to the bars it returned."""

    RAW = "raw"  # unadjusted: stored for audit, never used for analytics (ADR-030)
    SPLIT = "split"
    SPLIT_DIVIDEND = "split_dividend"

    def price_basis(self) -> PriceBasis | None:
        """The analytic basis these bars provide *as returned*. Reconstruction from dividends
        (``RECONSTRUCTED``) is a separate pipeline step, never assumed here."""
        return {
            Adjustment.RAW: None,
            Adjustment.SPLIT: PriceBasis.SPLIT_ONLY,
            Adjustment.SPLIT_DIVIDEND: PriceBasis.SPLIT_DIVIDEND,
        }[self]


class Verification(StrEnum):
    """Evidence level for a documented provider capability (docs tags [V]/[S]/[U])."""

    VERIFIED = "V"
    SEARCH_ONLY = "S"
    UNKNOWN = "U"


class RateLimitSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    per_second: int | None = None
    per_minute: int | None = None
    per_hour: int | None = None
    per_day: int | None = None
    unique_symbols_per_month: int | None = None
    documented: bool = True


class LicenceSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    summary: str
    internal_use_only: bool | None
    redistribution_allowed: bool | None
    attribution_text: str | None = None


class ProviderCapabilities(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider_id: str
    display_name: str
    instrument_types: frozenset[InstrumentType]
    daily_bars: bool
    history_start: date | None
    adjustments: frozenset[Adjustment]
    dividends: bool | None  # can supply cash dividends (enables RECONSTRUCTED); None = unknown
    live_stream: Literal["none", "iex", "sip", "crypto"]
    max_stream_symbols: int | None
    batch_max_symbols: int | None
    rate_limit: RateLimitSpec
    licence: LicenceSpec
    requires_credentials: bool
    verification: Mapping[str, Verification] = Field(default_factory=dict)
    sources: tuple[str, ...] = ()
    verified_on: date | None = None


class Provenance(BaseModel):
    model_config = ConfigDict(frozen=True)

    provider_id: str
    endpoint: str
    request_id: str | None = None
    fetched_at: datetime
    as_of: date | datetime | None
    adjustment: Adjustment | None = None
    licence_tag: str
    freshness: Freshness

    @property
    def basis(self) -> PriceBasis | None:
        return self.adjustment.price_basis() if self.adjustment else None


class DailyBar(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_date: date
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: float = Field(ge=0)

    @model_validator(mode="after")
    def _ohlc_consistent(self) -> Self:
        if not (self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high):
            msg = "OHLC inconsistent: require low <= open,close <= high"
            raise ValueError(msg)
        return self


class BarsResult(BaseModel):
    provenance: Provenance
    bars: Mapping[str, Sequence[DailyBar]]
    missing_symbols: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class QuoteEvent(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    price: float = Field(gt=0)
    size: float | None = None
    ts: datetime
    venue: str  # e.g. "IEX": the UI shows "Live · IEX" (ADR-015)
    freshness: Freshness


class QuotesResult(BaseModel):
    provenance: Provenance
    quotes: Mapping[str, QuoteEvent]
    missing_symbols: tuple[str, ...] = ()


class CorporateAction(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    ex_date: date
    kind: Literal["split", "cash_dividend"]
    ratio: float | None = Field(default=None, gt=0)  # new/old shares for splits
    amount: float | None = Field(default=None, ge=0)  # per share, as-declared currency units

    @model_validator(mode="after")
    def _shape(self) -> Self:
        if self.kind == "split" and self.ratio is None:
            msg = "split requires ratio"
            raise ValueError(msg)
        if self.kind == "cash_dividend" and self.amount is None:
            msg = "cash_dividend requires amount"
            raise ValueError(msg)
        return self


class ActionsResult(BaseModel):
    provenance: Provenance
    actions: Sequence[CorporateAction]


class AssetRecord(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    name: str
    type: InstrumentType
    exchange: str | None = None
    tradable: bool | None = None


class AssetsResult(BaseModel):
    provenance: Provenance
    assets: Sequence[AssetRecord]


class ProviderHealth(BaseModel):
    provider_id: str
    status: Literal["ok", "degraded", "down", "not_configured"]
    checked_at: datetime
    latency_ms: float | None = None
    detail: str | None = None


@runtime_checkable
class MarketDataProvider(Protocol):
    capabilities: ProviderCapabilities

    async def get_daily_bars(
        self, symbols: Sequence[str], start: date, end: date, adjustment: Adjustment
    ) -> BarsResult: ...

    async def get_latest(self, symbols: Sequence[str]) -> QuotesResult: ...

    def stream(self, symbols: Sequence[str]) -> AsyncIterator[QuoteEvent]: ...

    async def get_corporate_actions(
        self, symbols: Sequence[str], start: date, end: date
    ) -> ActionsResult: ...

    async def list_assets(self) -> AssetsResult: ...

    async def health(self) -> ProviderHealth: ...
