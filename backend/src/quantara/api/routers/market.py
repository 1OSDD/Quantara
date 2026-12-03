"""Market clock and data-source registry with each provider's adapter status."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request

from quantara.api.deps import AUTHENTICATED, DbSession
from quantara.api.schemas import MarketStatusOut, ProviderOut
from quantara.core.config import Settings
from quantara.data.calendar import market_status
from quantara.data.registry import REGISTRY, credentials_configured
from quantara.universe.market import DataCoverage, data_coverage

router = APIRouter(prefix="/api/v1", tags=["market"])

# Providers with a working adapter in `quantara.data.providers` (used by ingestion).
_ADAPTERS = {"alpaca", "tiingo", "fred"}
# Adapters that still fetch something without keys (Alpaca crypto bars are keyless).
_KEYLESS_PART = {"alpaca": "Crypto only until keys are added"}


def _connection(provider_id: str, configured: bool, requires: bool) -> tuple[str, str]:
    if provider_id not in _ADAPTERS:
        return "not_built", "No adapter yet; no requests are made."
    if configured or not requires:
        return "active", "Adapter active; used by scheduled ingestion."
    if provider_id in _KEYLESS_PART:
        return "partial", _KEYLESS_PART[provider_id]
    return "not_configured", "Adapter ready; add a key to the server's local .env to use it."


_ROLES = {
    "alpaca": "Primary: daily total-return bars for stocks and ETFs since 2021, batched daily "
    "updates chained onto stored history (ADR-032), crypto, IEX live stream",
    "tiingo": "Long total-return history (2016+) for the core universe; cross-provider "
    "reconciliation (ADR-030, ADR-032)",
    "fred": "Risk-free rate and yields; index levels display-only (F-07)",
    "sec_edgar": "Fundamentals, CIK and SIC identifiers",
    "coingecko": "Crypto fallback (1-year history on Demo)",
}


@router.get("/market/status", response_model=MarketStatusOut, dependencies=[Depends(AUTHENTICATED)])
def get_market_status() -> MarketStatusOut:
    return MarketStatusOut(**market_status(datetime.now(UTC)).model_dump())


@router.get(
    "/data-sources", response_model=list[ProviderOut], dependencies=[Depends(AUTHENTICATED)]
)
def data_sources(request: Request) -> list[ProviderOut]:
    settings: Settings = request.app.state.settings
    out: list[ProviderOut] = []
    for cap in REGISTRY:
        configured = credentials_configured(cap.provider_id, settings)
        conn, note = _connection(cap.provider_id, configured, cap.requires_credentials)
        out.append(
            ProviderOut(
                provider_id=cap.provider_id,
                display_name=cap.display_name,
                role=_ROLES.get(cap.provider_id, ""),
                credentials_configured=configured,
                requires_credentials=cap.requires_credentials,
                connection=conn,
                connection_note=note,
                instrument_types=sorted(t.value for t in cap.instrument_types),
                daily_bars=cap.daily_bars,
                history_start=cap.history_start,
                adjustments=sorted(a.value for a in cap.adjustments),
                dividends=cap.dividends,
                live_stream=cap.live_stream,
                max_stream_symbols=cap.max_stream_symbols,
                rate_limit=cap.rate_limit.model_dump(exclude_none=True),
                licence=cap.licence.model_dump(exclude_none=True),
                verification={k: v.value for k, v in cap.verification.items()},
                sources=list(cap.sources),
                verified_on=cap.verified_on,
            )
        )
    return out


@router.get(
    "/data-sources/coverage", response_model=DataCoverage, dependencies=[Depends(AUTHENTICATED)]
)
def coverage(db: DbSession) -> DataCoverage:
    """Priced-versus-listed counts per category, freshness breakdown and recent ingestion runs."""
    return data_coverage(db, datetime.now(UTC))
