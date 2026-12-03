"""ETF look-through: direct, verified-indirect and unknown-indirect exposure. Pure given its inputs.

A fund's contents are *verified* only when Quantara holds a recorded holdings file for it. Today
that is the S&P 500 (``knowledge/reference/sp500.json``, built from SPY's published daily holdings),
used for the trackers listed under ``look_through.SP500`` in ``risk_limits.yaml``. Every other
equity fund (QQQ, VTI, VEA, ...) has *unknown* contents: its weight is reported as unknown-indirect
exposure and is never treated as zero exposure, so a company or industry limit is never claimed
to be met on a share Quantara cannot see (docs/FINANCIAL_MODELS.md §9.3).

Sector funds (XLK, ...) carry their industry by mandate (catalogue sector), so their industry
exposure is direct-by-mandate while their company contents are unknown.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

CASH = "CASH"
GROWTH_CLASSES = frozenset({"equity", "real_estate", "crypto"})


@dataclass(frozen=True)
class AssetMeta:
    symbol: str
    name: str
    type: str  # EQUITY | ETF | CRYPTO_SPOT | CASH | ...
    asset_class: str
    sector: str | None = None
    tracks: str | None = None


@dataclass(frozen=True)
class IndexMember:
    weight: float
    name: str
    sector: str


@dataclass(frozen=True)
class IndexHoldings:
    key: str  # e.g. SP500
    members: Mapping[str, IndexMember]
    source: str  # human-readable provenance with its as-of date


@dataclass(frozen=True)
class CompanyExposure:
    symbol: str
    name: str
    sector: str | None
    direct: float
    indirect: float
    via: tuple[str, ...]

    @property
    def total(self) -> float:
        return self.direct + self.indirect


@dataclass(frozen=True)
class SectorExposure:
    sector: str
    direct: float
    indirect: float

    @property
    def total(self) -> float:
        return self.direct + self.indirect


@dataclass(frozen=True)
class UnknownFund:
    symbol: str
    weight: float
    unknown: str  # "companies" (sector known by mandate) or "companies and industries"


@dataclass(frozen=True)
class LookThrough:
    companies: list[CompanyExposure]
    sectors: list[SectorExposure]
    by_class: dict[str, float]
    growth_weight: float
    unknown: list[UnknownFund]
    sources: list[str] = field(default_factory=list)

    @property
    def unknown_company_weight(self) -> float:
        return sum(u.weight for u in self.unknown)

    @property
    def unknown_sector_weight(self) -> float:
        return sum(u.weight for u in self.unknown if u.unknown != "companies")

    def company(self, symbol: str) -> CompanyExposure | None:
        return next((c for c in self.companies if c.symbol == symbol), None)


def look_through(
    weights: Mapping[str, float],
    meta: Mapping[str, AssetMeta],
    indexes: Mapping[str, IndexHoldings],
    trackers: Mapping[str, set[str]],
) -> LookThrough:
    """Exposure of a portfolio (weights sum to about 1) through the funds it holds.

    ``trackers`` maps an index key to the fund symbols whose contents follow that index.
    """
    direct_co: dict[str, float] = {}
    indirect_co: dict[str, float] = {}
    via: dict[str, list[str]] = {}
    names: dict[str, str] = {}
    co_sector: dict[str, str | None] = {}
    sec_direct: dict[str, float] = {}
    sec_indirect: dict[str, float] = {}
    by_class: dict[str, float] = {}
    unknown: list[UnknownFund] = []
    sources: list[str] = []
    fund_index = {s: k for k, syms in trackers.items() for s in syms}

    for sym, w in weights.items():
        if w <= 0:
            continue
        m = meta.get(sym)
        cls = "cash" if sym == CASH else (m.asset_class if m else "unknown")
        by_class[cls] = by_class.get(cls, 0.0) + w
        if m is None or m.asset_class != "equity":
            continue
        if m.type.upper() == "EQUITY":
            direct_co[sym] = direct_co.get(sym, 0.0) + w
            names[sym], co_sector[sym] = m.name, m.sector
            if m.sector:
                sec_direct[m.sector] = sec_direct.get(m.sector, 0.0) + w
            continue
        key = fund_index.get(sym)
        idx = indexes.get(key) if key else None
        if idx is not None:
            if idx.source not in sources:
                sources.append(idx.source)
            for c, mem in idx.members.items():
                x = w * mem.weight
                indirect_co[c] = indirect_co.get(c, 0.0) + x
                via.setdefault(c, []).append(sym)
                names.setdefault(c, mem.name)
                co_sector.setdefault(c, mem.sector)
                sec_indirect[mem.sector] = sec_indirect.get(mem.sector, 0.0) + x
        elif m.sector:
            sec_direct[m.sector] = sec_direct.get(m.sector, 0.0) + w
            unknown.append(UnknownFund(sym, w, "companies"))
        else:
            unknown.append(UnknownFund(sym, w, "companies and industries"))

    companies = [
        CompanyExposure(
            symbol=c,
            name=names.get(c, c),
            sector=co_sector.get(c),
            direct=direct_co.get(c, 0.0),
            indirect=indirect_co.get(c, 0.0),
            via=tuple(dict.fromkeys(via.get(c, []))),
        )
        for c in set(direct_co) | set(indirect_co)
    ]
    companies.sort(key=lambda e: (-e.total, e.symbol))
    sectors = [
        SectorExposure(s, sec_direct.get(s, 0.0), sec_indirect.get(s, 0.0))
        for s in set(sec_direct) | set(sec_indirect)
    ]
    sectors.sort(key=lambda e: (-e.total, e.sector))
    growth = sum(w for c, w in by_class.items() if c in GROWTH_CLASSES)
    return LookThrough(
        companies=companies,
        sectors=sectors,
        by_class=by_class,
        growth_weight=growth,
        unknown=sorted(unknown, key=lambda u: -u.weight),
        sources=sources,
    )


def sp500_holdings() -> IndexHoldings:
    """The S&P 500 members and weights from the recorded reference file."""
    from quantara.universe.reference import sp500  # noqa: PLC0415 - reference data, cached

    ref = sp500()
    members = {
        c.symbol: IndexMember(c.index_weight, c.name, c.sector) for c in ref.companies.values()
    }
    return IndexHoldings("SP500", members, ref.weight_label())


def trackers_from_policy(policy_data: Mapping[str, object]) -> dict[str, set[str]]:
    raw = policy_data.get("look_through") or {}
    if not isinstance(raw, Mapping):
        return {}
    return {
        str(k): {str(s) for s in v}
        for k, v in raw.items()
        if isinstance(v, list)  # skip scalar settings such as min_indirect_report
    }
