"""S&P 500 reference metadata (``knowledge/reference/sp500.json``; built by
``scripts/build_sp500_reference.py`` from the SPY holdings file and Wikipedia's constituent list).

Reference data, not market data: names, GICS sectors, sub-industries, headquarters, SEC CIK and
each company's weight in the S&P 500 (via SPY) on the holdings date. No price lives here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

REFERENCE_FILE = Path(__file__).resolve().parents[3] / "knowledge" / "reference" / "sp500.json"


@dataclass(frozen=True)
class Company:
    symbol: str
    name: str
    sector: str
    sub_industry: str
    headquarters: str
    cik: str
    exchange: str
    index_weight: float
    weight_rank: int


@dataclass(frozen=True)
class Sp500Reference:
    companies: dict[str, Company]
    weights_as_of: str
    weights_source: str
    sectors_source: str

    def weight_label(self) -> str:
        return f"Weight in the S&P 500 via SPY holdings, {self.weights_as_of}"


@lru_cache(maxsize=1)
def sp500() -> Sp500Reference:
    doc: dict[str, Any] = json.loads(REFERENCE_FILE.read_text(encoding="utf-8"))
    companies = {
        c["symbol"]: Company(
            symbol=c["symbol"],
            name=c["name"],
            sector=c["sector"],
            sub_industry=c["sub_industry"],
            headquarters=c["headquarters"],
            cik=c["cik"],
            exchange=c["exchange"],
            index_weight=float(c["index_weight"]),
            weight_rank=int(c["weight_rank"]),
        )
        for c in doc["companies"]
    }
    src = doc["sources"]
    return Sp500Reference(
        companies=companies,
        weights_as_of=src["constituents_and_weights"]["as_of"],
        weights_source=src["constituents_and_weights"]["name"],
        sectors_source=src["names_sectors_identifiers"]["name"]
        + " ("
        + src["names_sectors_identifiers"]["licence"]
        + ")",
    )
