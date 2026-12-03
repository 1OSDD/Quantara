"""Quantara's curated instrument catalogue (Tier C core plus a starter set of large US stocks).

This is *reference metadata* (names, asset classes, plain-language descriptions), not market
data: no price, return or statistic lives here. Sector names for stocks follow the GICS sector
taxonomy, which is owned by MSCI and S&P DJI (ADR-013; disclosed in the UI). Descriptions are
written for non-expert investors.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.data.contracts import InstrumentType
from quantara.data.models import Instrument
from quantara.universe.reference import sp500

REFERENCE_SOURCE = "Quantara reference catalogue v1 (2026-11-30)"


@dataclass(frozen=True)
class CatalogEntry:
    symbol: str
    name: str
    type: InstrumentType
    asset_class: str  # equity | bond | commodity | real_estate | crypto | cash | index | rate
    description: str
    tier: str = "C"
    sector: str | None = None
    region: str | None = "US"
    tracks: str | None = None
    investable: bool = True


E, ETF, C = InstrumentType.EQUITY, InstrumentType.ETF, InstrumentType.CRYPTO_SPOT


def _etf(
    symbol: str, name: str, asset_class: str, description: str, **kw: str | None
) -> CatalogEntry:
    return CatalogEntry(symbol, name, ETF, asset_class, description, **kw)  # type: ignore[arg-type]


def _stock(symbol: str, name: str, sector: str, description: str) -> CatalogEntry:
    return CatalogEntry(symbol, name, E, "equity", description, tier="S", sector=sector)


CATALOG: tuple[CatalogEntry, ...] = (
    # Broad stock-market funds
    _etf(
        "SPY",
        "SPDR S&P 500 ETF Trust",
        "equity",
        "Holds the 500 largest US companies in one fund.",
        tracks="SP500",
    ),
    _etf(
        "IVV",
        "iShares Core S&P 500 ETF",
        "equity",
        "A low-cost fund holding the 500 largest US companies.",
        tracks="SP500",
    ),
    _etf(
        "VOO",
        "Vanguard S&P 500 ETF",
        "equity",
        "A low-cost fund holding the 500 largest US companies.",
        tracks="SP500",
    ),
    _etf(
        "VTI",
        "Vanguard Total Stock Market ETF",
        "equity",
        "Owns almost every listed US company, large and small.",
    ),
    _etf(
        "QQQ",
        "Invesco QQQ Trust",
        "equity",
        "The 100 largest non-financial companies on the Nasdaq, tech-heavy.",
        tracks="NASDAQ100",
    ),
    _etf(
        "DIA",
        "SPDR Dow Jones Industrial Average ETF Trust",
        "equity",
        "The 30 well-known US companies in the Dow Jones average.",
        tracks="DJIA",
    ),
    _etf("IWM", "iShares Russell 2000 ETF", "equity", "About 2,000 smaller US companies."),
    _etf(
        "SCHD",
        "Schwab U.S. Dividend Equity ETF",
        "equity",
        "US companies with a record of paying steady dividends.",
    ),
    _etf(
        "VEA",
        "Vanguard FTSE Developed Markets ETF",
        "equity",
        "Companies in developed countries outside the US, such as Europe and Japan.",
        region="International",
    ),
    _etf(
        "VWO",
        "Vanguard FTSE Emerging Markets ETF",
        "equity",
        "Companies in emerging economies such as China, India and Brazil.",
        region="Emerging",
    ),
    # US sector funds
    _etf(
        "XLK",
        "Technology Select Sector SPDR Fund",
        "equity",
        "Large US technology companies.",
        sector="Information Technology",
    ),
    _etf(
        "XLF",
        "Financial Select Sector SPDR Fund",
        "equity",
        "Large US banks, insurers and other financial firms.",
        sector="Financials",
    ),
    _etf(
        "XLV",
        "Health Care Select Sector SPDR Fund",
        "equity",
        "Large US health care and pharmaceutical companies.",
        sector="Health Care",
    ),
    _etf(
        "XLY",
        "Consumer Discretionary Select Sector SPDR Fund",
        "equity",
        "Companies selling non-essential goods: retail, cars, travel.",
        sector="Consumer Discretionary",
    ),
    _etf(
        "XLP",
        "Consumer Staples Select Sector SPDR Fund",
        "equity",
        "Companies selling everyday essentials: food, drinks, household goods.",
        sector="Consumer Staples",
    ),
    _etf(
        "XLE",
        "Energy Select Sector SPDR Fund",
        "equity",
        "Large US oil and gas companies.",
        sector="Energy",
    ),
    _etf(
        "XLI",
        "Industrial Select Sector SPDR Fund",
        "equity",
        "Manufacturers, airlines, railroads and defence companies.",
        sector="Industrials",
    ),
    _etf(
        "XLB",
        "Materials Select Sector SPDR Fund",
        "equity",
        "Chemical, mining and packaging companies.",
        sector="Materials",
    ),
    _etf(
        "XLU",
        "Utilities Select Sector SPDR Fund",
        "equity",
        "Electricity, gas and water utilities.",
        sector="Utilities",
    ),
    _etf(
        "XLRE",
        "Real Estate Select Sector SPDR Fund",
        "real_estate",
        "Companies that own or manage property.",
        sector="Real Estate",
    ),
    _etf(
        "XLC",
        "Communication Services Select Sector SPDR Fund",
        "equity",
        "Media, entertainment and telecom companies.",
        sector="Communication Services",
    ),
    # Bonds and cash-like funds
    _etf(
        "SGOV",
        "iShares 0-3 Month Treasury Bond ETF",
        "bond",
        "Very short-term US government debt; behaves almost like cash.",
    ),
    _etf(
        "BIL",
        "SPDR Bloomberg 1-3 Month T-Bill ETF",
        "bond",
        "Very short-term US government debt; behaves almost like cash.",
    ),
    _etf(
        "SHY",
        "iShares 1-3 Year Treasury Bond ETF",
        "bond",
        "Short-term US government bonds; small price swings.",
    ),
    _etf("IEF", "iShares 7-10 Year Treasury Bond ETF", "bond", "Medium-term US government bonds."),
    _etf(
        "TLT",
        "iShares 20+ Year Treasury Bond ETF",
        "bond",
        "Long-term US government bonds; prices move a lot when interest rates change.",
    ),
    _etf(
        "AGG",
        "iShares Core U.S. Aggregate Bond ETF",
        "bond",
        "A broad mix of high-quality US bonds.",
    ),
    _etf("BND", "Vanguard Total Bond Market ETF", "bond", "A broad mix of high-quality US bonds."),
    _etf(
        "TIP",
        "iShares TIPS Bond ETF",
        "bond",
        "US government bonds whose value rises with inflation.",
    ),
    _etf(
        "LQD",
        "iShares iBoxx $ Investment Grade Corporate Bond ETF",
        "bond",
        "Bonds issued by financially strong US companies.",
    ),
    _etf(
        "HYG",
        "iShares iBoxx $ High Yield Corporate Bond ETF",
        "bond",
        "Higher-interest bonds from less financially strong companies; riskier.",
    ),
    # Real assets
    _etf(
        "VNQ",
        "Vanguard Real Estate ETF",
        "real_estate",
        "US property companies (REITs) that pay out rental income.",
        sector="Real Estate",
    ),
    _etf("GLD", "SPDR Gold Shares", "commodity", "Tracks the price of physical gold."),
    _etf("IAU", "iShares Gold Trust", "commodity", "Tracks the price of physical gold."),
    _etf(
        "DBC",
        "Invesco DB Commodity Index Tracking Fund",
        "commodity",
        "A mix of commodities such as oil, metals and crops.",
    ),
    # Crypto funds and spot
    _etf(
        "IBIT", "iShares Bitcoin Trust ETF", "crypto", "A fund that holds bitcoin; very volatile."
    ),
    _etf("ETHA", "iShares Ethereum Trust ETF", "crypto", "A fund that holds ether; very volatile."),
    CatalogEntry(
        "BTC/USD",
        "Bitcoin",
        C,
        "crypto",
        "The largest cryptocurrency; trades every day and is very volatile.",
        region=None,
    ),
    CatalogEntry(
        "ETH/USD",
        "Ether",
        C,
        "crypto",
        "The second-largest cryptocurrency; trades every day and is very volatile.",
        region=None,
    ),
    # Cash: modelled from the 3-month Treasury yield (FRED DGS3MO); no price bars are stored
    CatalogEntry(
        "CASH",
        "Cash",
        InstrumentType.CASH,
        "cash",
        "Money kept in cash, earning about the 3-month US Treasury interest rate.",
        region=None,
    ),
    # Large US companies (starter set; the full S&P 500 can be added from the IVV holdings file)
    _stock(
        "AAPL",
        "Apple Inc.",
        "Information Technology",
        "Maker of the iPhone, Mac and related services.",
    ),
    _stock(
        "MSFT",
        "Microsoft Corporation",
        "Information Technology",
        "Software and cloud computing (Windows, Office, Azure).",
    ),
    _stock(
        "NVDA",
        "NVIDIA Corporation",
        "Information Technology",
        "Designs chips used for graphics and artificial intelligence.",
    ),
    _stock(
        "AMZN",
        "Amazon.com, Inc.",
        "Consumer Discretionary",
        "Online retail and cloud computing (AWS).",
    ),
    _stock(
        "GOOGL",
        "Alphabet Inc. (Class A)",
        "Communication Services",
        "Google search, YouTube and cloud services.",
    ),
    _stock(
        "META",
        "Meta Platforms, Inc.",
        "Communication Services",
        "Facebook, Instagram and WhatsApp.",
    ),
    _stock("TSLA", "Tesla, Inc.", "Consumer Discretionary", "Electric cars and energy storage."),
    _stock(
        "BRK.B",
        "Berkshire Hathaway Inc. (Class B)",
        "Financials",
        "A conglomerate owning insurance, railroads and many other businesses.",
    ),
    _stock("JPM", "JPMorgan Chase & Co.", "Financials", "The largest US bank."),
    _stock("V", "Visa Inc.", "Financials", "Runs a global card-payments network."),
    _stock("JNJ", "Johnson & Johnson", "Health Care", "Pharmaceuticals and medical devices."),
    _stock(
        "PG",
        "The Procter & Gamble Company",
        "Consumer Staples",
        "Household and personal-care brands.",
    ),
    _stock("KO", "The Coca-Cola Company", "Consumer Staples", "Soft drinks and beverages."),
    _stock("XOM", "Exxon Mobil Corporation", "Energy", "Oil and natural gas."),
    _stock(
        "O",
        "Realty Income Corporation",
        "Real Estate",
        "Owns commercial properties and pays monthly dividends.",
    ),
)

CURATED = frozenset(e.symbol for e in CATALOG)
SP500_SOURCE = "S&P 500 reference: SPY holdings + Wikipedia (knowledge/reference/sp500.json)"

BENCHMARK_SYMBOL = "SPY"  # tracking proxy for the S&P 500 (ADR-014, F-07)
RISK_FREE_SERIES = "DGS3MO"  # 3-month Treasury constant-maturity yield (FRED, H.15)


def sp500_entries() -> tuple[CatalogEntry, ...]:
    """Every S&P 500 constituent not already curated above (Tier S). The description is built
    only from reference facts (industry and headquarters); nothing is invented."""
    curated = {e.symbol for e in CATALOG}
    ref = sp500()
    return tuple(
        CatalogEntry(
            c.symbol,
            c.name,
            E,
            "equity",
            f"An S&P 500 company in {c.sub_industry.lower()}, based in {c.headquarters}.",
            tier="S",
            sector=c.sector,
        )
        for c in sorted(ref.companies.values(), key=lambda c: c.weight_rank)
        if c.symbol not in curated
    )


def full_catalog() -> tuple[CatalogEntry, ...]:
    return CATALOG + sp500_entries()


def sync_catalog(db: Session) -> int:
    """Insert or update catalogue entries. Returns the number of instruments written."""
    existing = {i.symbol: i for i in db.scalars(select(Instrument))}
    entries = full_catalog()
    for entry in entries:
        row = existing.get(entry.symbol) or Instrument(symbol=entry.symbol)
        row.name = entry.name
        row.type = entry.type.value
        row.asset_class = entry.asset_class
        row.sector = entry.sector
        row.region = entry.region
        row.description = entry.description
        row.tier = entry.tier
        row.investable = entry.investable
        row.tracks = entry.tracks
        row.reference_source = (
            REFERENCE_SOURCE if entry.tier != "S" or entry.symbol in CURATED else SP500_SOURCE
        )
        row.active = True
        db.add(row)
    db.flush()
    return len(entries)
