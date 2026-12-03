"""Declared capabilities of the free-tier providers (docs/MARKET_DATA_RESEARCH.md §2).

These are *documentation of researched facts*, each tagged with its evidence level, not market
data. P0/P1 spikes upgrade tags; adapters (P1) must agree with these declarations (contract test).
"""

from __future__ import annotations

from datetime import date

from quantara.core.config import Settings
from quantara.data.contracts import (
    Adjustment,
    InstrumentType,
    LicenceSpec,
    ProviderCapabilities,
    RateLimitSpec,
    Verification,
)

V, S, U = Verification.VERIFIED, Verification.SEARCH_ONLY, Verification.UNKNOWN
RESEARCH_DATE = date(2026, 11, 30)

ALPACA = ProviderCapabilities(
    provider_id="alpaca",
    display_name="Alpaca Markets (Basic, free)",
    instrument_types=frozenset(
        {InstrumentType.EQUITY, InstrumentType.ETF, InstrumentType.CRYPTO_SPOT}
    ),
    daily_bars=True,
    history_start=date(2016, 1, 1),
    adjustments=frozenset({Adjustment.RAW, Adjustment.SPLIT, Adjustment.SPLIT_DIVIDEND}),
    dividends=None,
    live_stream="iex",
    max_stream_symbols=30,
    batch_max_symbols=None,
    rate_limit=RateLimitSpec(per_minute=200),
    licence=LicenceSpec(
        summary=(
            "Display/redistribution terms are in the Market Data Master Services Agreement "
            "(PDF), not yet reviewed; treat as internal use until it is."
        ),
        internal_use_only=None,
        redistribution_allowed=None,
    ),
    requires_credentials=True,
    verification={
        "history_start": V,
        "live_stream": V,
        "max_stream_symbols": V,
        "max_stream_connections": V,  # 1 per endpoint per user (406 "connection limit exceeded")
        "rate_limit": V,
        "adjustments": V,  # documented: raw|split|dividend|spin-off|all, default raw
        "corporate_actions_endpoint": V,  # /v1/corporate-actions returns cash_dividends
        "dividends": U,  # free-plan access to dividend adjustment / corporate actions: needs key
        "crypto_keyless": V,  # daily BTC/USD bars from 2021-01-01, no auth (observed)
        "batch_max_symbols": U,  # not stated in the reference
        "licence": U,
    },
    sources=(
        "https://docs.alpaca.markets/docs/about-market-data-api",
        "https://docs.alpaca.markets/docs/market-data-faq",
        "https://docs.alpaca.markets/docs/historical-stock-data-1",
        "https://docs.alpaca.markets/reference/stockbars",
        "https://docs.alpaca.markets/reference/corporateactions-1",
        "https://docs.alpaca.markets/docs/streaming-market-data",
    ),
    verified_on=RESEARCH_DATE,
)

TIINGO = ProviderCapabilities(
    provider_id="tiingo",
    display_name="Tiingo (Starter, free)",
    instrument_types=frozenset({InstrumentType.EQUITY, InstrumentType.ETF}),
    daily_bars=True,
    history_start=None,  # "30+ years", varies by instrument
    adjustments=frozenset({Adjustment.RAW, Adjustment.SPLIT_DIVIDEND}),
    dividends=True,
    live_stream="none",
    max_stream_symbols=None,
    batch_max_symbols=1,
    rate_limit=RateLimitSpec(per_hour=50, per_day=1000, unique_symbols_per_month=500),
    licence=LicenceSpec(
        summary="Internal Use Only: personal use; may not display or share with others.",
        internal_use_only=True,
        redistribution_allowed=False,
    ),
    requires_credentials=True,
    verification={
        "history": V,
        "adjustments": V,
        "dividends": V,
        "rate_limit": V,
        "licence": V,
        "live_stream": U,
    },
    sources=(
        "https://www.tiingo.com/about/pricing",
        "https://www.tiingo.com/documentation/end-of-day",
    ),
    verified_on=RESEARCH_DATE,
)

FRED = ProviderCapabilities(
    provider_id="fred",
    display_name="FRED (Federal Reserve Bank of St. Louis)",
    instrument_types=frozenset({InstrumentType.RATE, InstrumentType.INDEX}),
    daily_bars=False,
    history_start=None,
    adjustments=frozenset(),
    dividends=False,
    live_stream="none",
    max_stream_symbols=None,
    batch_max_symbols=1,
    rate_limit=RateLimitSpec(documented=False),
    licence=LicenceSpec(
        summary=(
            "Free with attribution notice. Index series are third-party: SP500 and DJIA carry "
            "an S&P Dow Jones Indices notice prohibiting reproduction without written "
            "permission and cover a rolling 10 years only; NASDAQ100 runs from 1986."
        ),
        internal_use_only=None,
        redistribution_allowed=None,
        attribution_text=(
            "Source: Federal Reserve Bank of St. Louis, FRED. This product uses the FRED API "
            "but is not endorsed or certified by the Federal Reserve Bank of St. Louis."
        ),
    ),
    requires_credentials=True,
    verification={"rates": V, "rate_limit": V, "licence": V, "index_series": V},
    sources=(
        "https://fred.stlouisfed.org/docs/api/fred/",
        "https://fred.stlouisfed.org/docs/api/terms_of_use.html",
        "https://fred.stlouisfed.org/series/SP500",
    ),
    verified_on=RESEARCH_DATE,
)

SEC_EDGAR = ProviderCapabilities(
    provider_id="sec_edgar",
    display_name="SEC EDGAR",
    instrument_types=frozenset({InstrumentType.EQUITY}),
    daily_bars=False,
    history_start=None,
    adjustments=frozenset(),
    dividends=None,
    live_stream="none",
    max_stream_symbols=None,
    batch_max_symbols=None,
    rate_limit=RateLimitSpec(per_second=10),
    licence=LicenceSpec(
        summary="U.S. government public data; declared User-Agent required; fair access.",
        internal_use_only=False,
        redistribution_allowed=True,
    ),
    requires_credentials=False,
    verification={"rate_limit": V, "user_agent": V, "sic_field": V, "tickers_exchange": V},
    sources=(
        "https://www.sec.gov/search-filings/edgar-application-programming-interfaces",
        "https://www.sec.gov/os/webmaster-faq#developers",
    ),
    verified_on=RESEARCH_DATE,
)

COINGECKO = ProviderCapabilities(
    provider_id="coingecko",
    display_name="CoinGecko (Demo)",
    instrument_types=frozenset({InstrumentType.CRYPTO_SPOT}),
    daily_bars=True,
    history_start=None,
    adjustments=frozenset({Adjustment.RAW}),
    dividends=False,
    live_stream="none",
    max_stream_symbols=None,
    batch_max_symbols=None,
    rate_limit=RateLimitSpec(per_minute=100),  # Demo: 100/min, 10k call credits/month
    licence=LicenceSpec(
        summary=(
            "Demo plan: attribution required next to displayed data; 1 year of daily/hourly "
            "history. A keyless public API (~5 calls/min, shared) is not for production."
        ),
        internal_use_only=None,
        redistribution_allowed=None,
        attribution_text="Data provided by CoinGecko",
    ),
    requires_credentials=True,
    verification={"rate_limit": V, "history": V, "licence": V, "keyless_ping": V},
    sources=(
        "https://www.coingecko.com/en/api/pricing",
        "https://docs.coingecko.com/docs/common-errors-rate-limit",
        "https://brand.coingecko.com/resources/attribution-guide",
    ),
    verified_on=RESEARCH_DATE,
)

REGISTRY: tuple[ProviderCapabilities, ...] = (ALPACA, TIINGO, FRED, SEC_EDGAR, COINGECKO)


def credentials_configured(provider_id: str, settings: Settings) -> bool:
    """Whether credentials are *present*. Values are never returned or logged."""
    present = {
        "alpaca": bool(
            settings.alpaca_api_key_id.get_secret_value()
            and settings.alpaca_api_secret_key.get_secret_value()
        ),
        "tiingo": bool(settings.tiingo_api_token.get_secret_value()),
        "fred": bool(settings.fred_api_key.get_secret_value()),
        "sec_edgar": bool(settings.sec_edgar_user_agent.strip()),
        "coingecko": False,
    }
    return present.get(provider_id, False)
