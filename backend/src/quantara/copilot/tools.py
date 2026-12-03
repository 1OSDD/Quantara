"""Advisor tool registry, version 2 (docs/AI_COPILOT.md §5).

Every tool wraps a deterministic Quantara engine. Tools are typed (Pydantic), user-scoped (the
backend injects the user and resolves portfolio references; the model never supplies ownership or
ids) and carry a permission class: read, compute or propose. There is no write tool: the two
propose tools only create proposals that wait for the investor's approval in the app.

A result has ``data`` (what the model sees, compact JSON), ``payload`` (what Quantara draws from:
the same numbers, fuller, e.g. series for charts) and evidence metadata (kind, portfolio and
version, symbols, as-of date, a one-line summary). The service stores each result as conversation
evidence (copilot/evidence.py); evidence is the only source of numbers for the grounding verifier
and for visuals.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.analytics import metrics as am
from quantara.analytics import personal_finance as pf
from quantara.copilot.evidence import Conversation, EvidenceKind
from quantara.core.errors import QuantaraError
from quantara.core.types import Metric
from quantara.data.models import Instrument
from quantara.data.series import load_closes
from quantara.governance.auth import AuthContext
from quantara.knowledge.policy import load_policy
from quantara.knowledge.rulebase import load_rulebase
from quantara.portfolio.analytics import portfolio_analytics
from quantara.portfolio.diagnosis import diagnose, portfolio_look_through, profile_for
from quantara.portfolio.models import Portfolio, PortfolioVersion
from quantara.portfolio.optimize import GOALS, OptimizationView, OptimizeIn, optimize
from quantara.portfolio.service import Holding, create_portfolio, current_holdings, propose
from quantara.portfolio.whatif import BacktestIn, ShockIn, backtest, history, shock
from quantara.universe.market import InstrumentSummary, instrument_detail, list_instruments

Permission = Literal["read", "compute", "propose"]
Lookback = Literal["1Y", "3Y", "5Y"]
YEARS = {"1Y": 1, "3Y": 3, "5Y": 5}
NIL = uuid.UUID(int=0)
SERIES_POINTS = 160


class ToolError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class ToolContext:
    db: Session
    ctx: AuthContext
    now: datetime
    refs: dict[str, uuid.UUID]  # "P1" -> portfolio id (the model never sees ids)
    default_ref: str | None
    conv: Conversation | None = None
    proposals_made: int = 0


@dataclass
class ToolResult:
    data: dict[str, Any]
    payload: dict[str, Any] | None = None
    kind: EvidenceKind = "historical"
    portfolio: tuple[str, uuid.UUID, int] | None = None
    symbols: list[str] = field(default_factory=list)
    as_of: str | None = None
    summary: str = ""


@dataclass(frozen=True)
class Tool:
    name: str
    label: str  # investor-facing progress text ("Checking risk rules")
    description: str  # model-facing
    permission: Permission
    input_model: type[BaseModel]
    run: Callable[[ToolContext, Any], ToolResult]

    def schema(self) -> dict[str, Any]:
        params = self.input_model.model_json_schema()
        params.pop("title", None)
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": params},
        }


def _v(m: Metric | None) -> float | None:
    return None if m is None or m.value is None else round(float(m.value), 6)


def _r(x: float | None, n: int = 6) -> float | None:
    return None if x is None or not np.isfinite(x) else round(float(x), n)


def _portfolio(tc: ToolContext, ref: str | None) -> tuple[str, Portfolio]:
    key = (ref or tc.default_ref or "").strip().upper()
    if not key and len(tc.refs) == 1:
        key = next(iter(tc.refs))
    if key not in tc.refs:
        raise ToolError(
            "UNKNOWN_PORTFOLIO",
            "Ask which portfolio: " + ", ".join(tc.refs)
            if tc.refs
            else "The user has no portfolios yet. Offer to draft one with build_portfolio.",
        )
    p = tc.db.get(Portfolio, tc.refs[key])
    if p is None or p.user_id != tc.ctx.user_id:
        raise ToolError("UNKNOWN_PORTFOLIO", "Portfolio not found.")
    return key, p


def _holdings(tc: ToolContext, p: Portfolio) -> list[dict[str, Any]]:
    h = current_holdings(tc.db, p)
    if not h:
        raise ToolError("EMPTY", "This portfolio has no approved holdings yet.")
    return h


def _pref(ref: str, p: Portfolio) -> tuple[str, uuid.UUID, int]:
    return (ref, p.id, p.current_version)


def _downsample(idx: list[Any], values: np.ndarray, n: int = SERIES_POINTS) -> list[list[Any]]:
    if len(idx) == 0:
        return []
    pos = np.unique(np.linspace(0, len(idx) - 1, min(n, len(idx))).round().astype(int))
    return [[str(idx[i]), round(float(values[i]), 6)] for i in pos]


def _names(db: Session, symbols: list[str]) -> dict[str, Instrument]:
    return {
        i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))
    }


# ── Inputs ─────────────────────────────────────────────────────────────


class NoArgs(BaseModel):
    pass


class SearchIn(BaseModel):
    query: str = Field(min_length=1, max_length=60, description="Name or ticker, e.g. 'gold'")


class SymbolIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=24, description="Ticker, e.g. SPY or BTC/USD")


class CompareIn(BaseModel):
    symbols: list[str] = Field(
        min_length=2, max_length=5, description="2-5 tickers, e.g. ['AAPL', 'NVDA']"
    )
    period: Lookback = Field(default="1Y", description="Window for returns, risk and history")


class MoversIn(BaseModel):
    scope: Literal["all", "stocks", "etfs", "bonds", "commodities", "crypto", "sectors"] = Field(
        default="all", description="'sectors' = the 11 S&P sector funds (sector performance)"
    )
    direction: Literal["up", "down"] = "up"
    metric: Literal["change_1d", "return_1y"] = Field(
        default="change_1d", description="change_1d = latest session; return_1y = past year"
    )
    limit: int = Field(default=5, ge=1, le=11)


class PortfolioIn(BaseModel):
    portfolio: str | None = Field(
        default=None, description="Portfolio reference such as P1; omit for the one in view"
    )


class OverviewIn(PortfolioIn):
    lookback: Lookback = "1Y"


class ImproveIn(PortfolioIn):
    goal: Literal["fit", "safer", "efficient"] = Field(
        default="fit",
        description="fit = best for the profile (default); safer = lowest risk; efficient = "
        "best estimated return per unit of risk",
    )
    lookback: Lookback = "3Y"
    exclude: list[str] = Field(default_factory=list, max_length=20, description="Tickers to drop")
    keep: list[str] = Field(
        default_factory=list, max_length=20, description="Keep at current weight"
    )
    add: list[str] = Field(
        default_factory=list, max_length=10, description="Tickers to consider adding"
    )
    max_holdings: int | None = Field(default=None, ge=1, le=25)


class AllocationCompareIn(PortfolioIn):
    alternative_evidence: str | None = Field(
        default=None, description="Evidence ID of a suggest_improvements or build_portfolio result"
    )
    alternative: Literal["fit", "safer", "efficient", "equal", "even_risk"] = Field(
        default="fit",
        description="Which option inside alternative_evidence to use. Without evidence or weights, "
        "'equal' compares against the same holdings held in equal amounts.",
    )
    weights: dict[str, float] | None = Field(
        default=None,
        description="Or a mix the USER described, ticker -> fraction (e.g. {'SPY': 0.6, 'AGG': 0.4})",
    )
    lookback: Lookback = "3Y"


class VersionsIn(PortfolioIn):
    version_a: int | None = Field(default=None, ge=1, description="Older version; default previous")
    version_b: int | None = Field(default=None, ge=1, description="Newer version; default current")


class ScenarioIn(PortfolioIn):
    preset: (
        Literal[
            "stocks_fall", "tech_fall", "bonds_fall", "gold_rises", "bitcoin_falls", "crypto_falls"
        ]
        | None
    ) = Field(
        default=None,
        description="Standard case with a FIXED size: stocks_fall = SPY -20%, tech_fall = QQQ "
        "-30%, bonds_fall = TLT -10%, gold_rises = GLD +15%, bitcoin_falls = BTC/USD -50%, "
        "crypto_falls = BTC/USD and ETH/USD -40%. For any other size or asset use shocks.",
    )
    shocks: dict[str, float] = Field(
        default_factory=dict,
        description="Custom move: ticker -> change as a fraction, e.g. {'AAPL': -0.20} for 'Apple "
        "falls 20%'. The ticker may be outside the portfolio (SPY for US stocks, QQQ for tech, "
        "TLT for long bonds); its knock-on effect is modelled from past co-movement.",
    )
    lookback: Lookback = "3Y"


class BacktestToolIn(PortfolioIn):
    rebalance: Literal["monthly", "quarterly", "never"] = "quarterly"
    years: int | None = Field(
        default=None,
        ge=1,
        le=20,
        description="Most recent N years to evaluate (needs N+1 years of shared history; one year "
        "is used for estimation only). Omit for all available history.",
    )


class BuildIn(BaseModel):
    goal: Literal["growth", "balanced", "income", "preservation"]
    risk_level: Literal["conservative", "cautious", "balanced", "growth", "aggressive"] | None = (
        Field(default=None, description="Omit to use the saved profile, or the goal's default")
    )
    horizon_years: int | None = Field(default=None, ge=1, le=60)
    amount_usd: float | None = Field(default=None, gt=0, le=1e9)
    include: list[str] = Field(default_factory=list, max_length=10, description="Tickers wanted")
    exclude: list[str] = Field(default_factory=list, max_length=20, description="Tickers to avoid")
    exclude_sectors: list[str] = Field(
        default_factory=list, max_length=11, description="Sector names, e.g. 'Energy'"
    )
    allow_crypto: bool = False
    max_holdings: int | None = Field(default=None, ge=2, le=15)


class ProposeIn(PortfolioIn):
    alternative: Literal["fit", "safer", "efficient", "equal", "even_risk"] = Field(
        description="Which suggested mix to propose"
    )
    from_evidence: str | None = Field(
        default=None,
        description="Evidence ID of the suggest_improvements result the user saw (preferred: the "
        "proposal then uses exactly those weights)",
    )


class ProposeNewIn(BaseModel):
    draft_evidence: str = Field(description="Evidence ID of a build_portfolio draft")
    name: str = Field(min_length=1, max_length=60, description="Portfolio name the user chose")


class ExplainIn(BaseModel):
    rule_id: str | None = Field(default=None, description="e.g. RSK-CONC-001 (from check_risk)")
    limit: str | None = Field(
        default=None,
        description="Policy limit name: single_stock_max, single_fund_max, sector_max, "
        "crypto_max, equity_max, commodity_max, growth_min, cash_min, cash_max, vol_max",
    )
    topic: Literal["optimizer", "expected_returns", "look_through", "risk_rules"] | None = None


class CalcIn(BaseModel):
    calc: Literal[
        "compound_growth",
        "savings_goal",
        "loan_payment",
        "debt_payoff",
        "emergency_fund",
        "inflation",
        "rule_of_72",
    ]
    principal: float | None = Field(default=None, ge=0, description="Starting amount or loan size")
    monthly: float | None = Field(default=None, ge=0, description="Monthly saving or payment")
    annual_rate: float | None = Field(
        default=None, description="Yearly rate as a decimal; an assumption the user accepts"
    )
    years: float | None = Field(default=None, gt=0, le=100)
    target: float | None = Field(default=None, gt=0)
    monthly_expenses: float | None = Field(default=None, gt=0)
    inflation: float | None = Field(default=None, description="Yearly inflation as a decimal")


class RecallIn(BaseModel):
    evidence: str = Field(description="Evidence ID, e.g. E3")


class PreferenceIn(BaseModel):
    key: Literal["goal", "horizon", "risk_comfort", "exclusions", "income_need", "ethics", "other"]
    value: str = Field(min_length=1, max_length=160)

    @field_validator("value")
    @classmethod
    def _plain(cls, v: str) -> str:
        return " ".join(v.split())


# ── Market tools ───────────────────────────────────────────────────────


def _list_portfolios(tc: ToolContext, _: NoArgs) -> ToolResult:
    rows = []
    for ref, pid in tc.refs.items():
        p = tc.db.get(Portfolio, pid)
        if p is None:
            continue
        h = current_holdings(tc.db, p)
        rows.append(
            {
                "ref": ref,
                "name": p.name,
                "version": p.current_version,
                "holdings": [{"symbol": x["symbol"], "weight": float(x["weight"])} for x in h],
                "approved": p.current_version > 0,
            }
        )
    return ToolResult(
        {"portfolios": rows},
        kind="reference",
        summary=f"{len(rows)} portfolio(s): " + ", ".join(f"{r['ref']} {r['name']}" for r in rows),
    )


def _search(tc: ToolContext, a: SearchIn) -> ToolResult:
    items = list_instruments(tc.db, tc.now, user_id=tc.ctx.user_id, query=a.query)[:8]
    data: list[dict[str, Any]] = [
        {
            "symbol": i.symbol,
            "name": i.name,
            "kind": i.type_label,
            "group": i.asset_class_label,
            "sector": i.sector,
            "has_prices": i.has_data,
            "return_1y": _v(i.return_1y),
            "risk": i.risk.text,
        }
        for i in items
    ]
    return ToolResult(
        {"results": data},
        kind="market",
        symbols=[d["symbol"] for d in data],
        summary=f"search '{a.query}': " + ", ".join(d["symbol"] for d in data),
    )


def _asset(tc: ToolContext, a: SymbolIn) -> ToolResult:
    d = instrument_detail(tc.db, a.symbol.upper(), tc.now, user_id=tc.ctx.user_id)
    if d is None:
        raise ToolError("NOT_FOUND", f"No investment called {a.symbol}. Try search_investments.")
    data: dict[str, Any] = {
        "symbol": d.symbol,
        "name": d.name,
        "kind": d.type_label,
        "group": d.asset_class_label,
        "sector": d.sector,
        "description": d.description[:300],
        "has_prices": d.has_data,
        "freshness": d.freshness.value,
        "as_of": str(d.last_close.as_of) if d.last_close.as_of else None,
        "last_price_usd": _v(d.last_close),
        "change_1d": _v(d.change_1d),
        "return_1y": _v(d.return_1y),
        "returns": {p.label: _v(p.metric) for p in d.performance},
        "volatility_1y": _v(d.volatility_1y),
        "largest_fall_1y": _v(d.max_drawdown_1y),
        "risk": d.risk.text,
        "unavailable_reason": d.last_close.unavailable_reason,
    }
    payload: dict[str, Any] = {
        **data,
        "metrics": {
            "last_price_usd": d.last_close.model_dump(mode="json"),
            "change_1d": d.change_1d.model_dump(mode="json"),
            "return_1y": d.return_1y.model_dump(mode="json"),
            "volatility_1y": d.volatility_1y.model_dump(mode="json"),
            "largest_fall_1y": d.max_drawdown_1y.model_dump(mode="json"),
        },
    }
    s = load_closes(tc.db, [d.symbol]).get(d.symbol)
    if s is not None and len(s.closes) > 2:
        c = s.closes.iloc[-260:]
        payload["series"] = {d.symbol: _downsample(list(c.index), c.to_numpy() / c.iloc[0])}
    return ToolResult(
        data,
        payload,
        kind="market",
        symbols=[d.symbol],
        as_of=data["as_of"],
        summary=f"{d.symbol} ({d.name}): price, returns, 1y risk",
    )


def _compare(tc: ToolContext, a: CompareIn) -> ToolResult:
    syms = list(dict.fromkeys(s.upper() for s in a.symbols))
    details = []
    for s in syms:
        d = instrument_detail(tc.db, s, tc.now, user_id=tc.ctx.user_id)
        if d is None:
            raise ToolError("NOT_FOUND", f"No investment called {s}. Try search_investments.")
        details.append(d)
    series = load_closes(tc.db, syms)
    rows: list[dict[str, Any]] = []
    window = None
    corr = None
    hist: dict[str, list[list[Any]]] = {}
    priced = [s for s in syms if s in series]
    if priced:
        frame = pd.concat({s: series[s].closes for s in priced}, axis=1, join="inner").sort_index()
        start = (pd.Timestamp(frame.index[-1]) - pd.DateOffset(years=YEARS[a.period])).date()
        frame = frame.loc[frame.index >= start] if len(frame) else frame
        if len(frame) > 20:
            window = f"{frame.index[0]} to {frame.index[-1]}"
            rets = frame.pct_change().dropna()
            for s in priced:
                px = frame[s].to_numpy()
                hist[s] = _downsample(list(frame.index), px / px[0])
            if len(priced) >= 2 and len(rets) >= 60:
                cm = am.correlation(rets.to_numpy())
                corr = {"symbols": priced, "matrix": [[_r(x, 4) for x in row] for row in cm]}
    for d in details:
        row: dict[str, Any] = {
            "symbol": d.symbol,
            "name": d.name,
            "group": d.asset_class_label,
            "has_prices": d.has_data,
            "as_of": str(d.last_close.as_of) if d.last_close.as_of else None,
            "return_1y": _v(d.return_1y),
            "volatility_1y": _v(d.volatility_1y),
            "largest_fall_1y": _v(d.max_drawdown_1y),
            "risk": d.risk.text,
        }
        if d.symbol in hist and window:
            px = np.array([p[1] for p in hist[d.symbol]])
            f = frame[d.symbol].to_numpy()
            r = am.simple_returns(f)
            row.update(
                {
                    "period": a.period,
                    "return_period": _r(am.total_return(f)),
                    "volatility_period": _r(am.volatility(r)),
                    "largest_fall_period": _r(am.max_drawdown(f).max_drawdown),
                }
            )
            del px
        rows.append(row)
    data = {
        "period": a.period,
        "window": window,
        "investments": rows,
        "correlation": corr,
        "note": "Period figures use dates all of them traded. Past results, not forecasts.",
    }
    payload = {**data, "series": hist}
    return ToolResult(
        data,
        payload,
        kind="market",
        symbols=syms,
        as_of=window.split(" to ")[-1] if window else None,
        summary=f"compare {', '.join(syms)} over {a.period}",
    )


SECTOR_FUNDS = ("XLK", "XLF", "XLV", "XLY", "XLP", "XLE", "XLI", "XLB", "XLU", "XLRE", "XLC")


def _movers(tc: ToolContext, a: MoversIn) -> ToolResult:
    rows = list_instruments(tc.db, tc.now, user_id=tc.ctx.user_id)
    picks: dict[str, Callable[[InstrumentSummary], bool]] = {
        "all": lambda r: r.type != "CASH",
        "stocks": lambda r: r.type == "EQUITY",
        "etfs": lambda r: r.type == "ETF" and r.asset_class == "equity",
        "bonds": lambda r: r.asset_class == "bond",
        "commodities": lambda r: r.asset_class == "commodity",
        "crypto": lambda r: r.asset_class == "crypto",
        "sectors": lambda r: r.symbol in SECTOR_FUNDS,
    }
    pick = picks[a.scope]

    def metric(r: InstrumentSummary) -> Metric:
        return r.change_1d if a.metric == "change_1d" else r.return_1y

    usable = [r for r in rows if pick(r) and r.has_data and metric(r).value is not None]
    usable.sort(key=lambda r: float(metric(r).value or 0.0), reverse=a.direction == "up")
    top = usable if a.scope == "sectors" else usable[: a.limit]
    dates = sorted({str(metric(r).as_of) for r in top if metric(r).as_of})
    items: list[dict[str, Any]] = [
        {
            "symbol": r.symbol,
            "name": r.name,
            "sector": r.sector,
            a.metric: _v(metric(r)),
            "freshness": r.freshness.value,
            "as_of": str(metric(r).as_of) if metric(r).as_of else None,
        }
        for r in top
    ]
    data = {
        "scope": a.scope,
        "metric": a.metric,
        "direction": a.direction,
        "ranked_out_of": len(usable),
        "items": items,
        "as_of_dates": dates,
        "note": "Ranked among the investments Quantara tracks, not the whole market. "
        "change_1d is the latest completed session for each.",
    }
    return ToolResult(
        data,
        kind="market",
        symbols=[i["symbol"] for i in items],
        as_of=dates[-1] if dates else None,
        summary=f"{a.scope} by {a.metric} ({a.direction}): "
        + ", ".join(i["symbol"] for i in items[:6]),
    )


# ── Portfolio analysis ─────────────────────────────────────────────────


def _overview(tc: ToolContext, a: OverviewIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    h = _holdings(tc, p)
    an = portfolio_analytics(tc.db, h, lookback=a.lookback)
    hold: list[dict[str, Any]] = [
        {
            "symbol": x.symbol,
            "name": x.name,
            "group": x.asset_class_label,
            "sector": x.sector,
            "weight": round(x.weight, 6),
            "return": _v(x.period_return),
            "volatility": _v(x.volatility),
            "share_of_risk": _v(x.risk_share),
        }
        for x in an.holdings
    ]
    data = {
        "ref": ref,
        "name": p.name,
        "version": p.current_version,
        "lookback": a.lookback,
        "holdings": hold,
        "available": an.available,
        "unavailable_reason": an.unavailable_reason,
        "window": f"{an.start} to {an.end}" if an.start else None,
        "return_over_window": _v(an.period_return),
        "yearly_return": _v(an.annual_return),
        "volatility": _v(an.volatility),
        "sharpe": _v(an.sharpe),
        "sortino": _v(an.sortino),
        "largest_fall": _v(an.max_drawdown),
        "value_at_risk_95_daily": _v(an.var_95),
        "beta_to_sp500": _v(an.beta),
        "effective_number_of_holdings": _v(an.effective_holdings),
        "diversification_ratio": _v(an.diversification_ratio),
        "by_asset_class": [
            {"label": e.label, "weight": round(e.weight, 6)} for e in an.by_asset_class
        ],
        "by_sector_direct": [
            {"label": e.label, "weight": round(e.weight, 6)} for e in an.by_sector
        ],
        "missing_data": an.missing_data,
        "dividends_excluded_for": an.price_only_assets,
    }
    corr = None
    if an.correlation_symbols:
        corr = {
            "symbols": an.correlation_symbols,
            "matrix": [[_r(x, 4) for x in row] for row in an.correlation],
        }
    payload = {
        **data,
        "correlation": corr,
        "growth": [[str(g.date), round(g.value, 6)] for g in an.growth],
        "metrics": {
            k: getattr(an, k).model_dump(mode="json")
            for k in (
                "period_return",
                "annual_return",
                "volatility",
                "sharpe",
                "max_drawdown",
                "beta",
            )
        },
    }
    data["correlation_available"] = corr is not None
    return ToolResult(
        data,
        payload,
        kind="historical",
        portfolio=_pref(ref, p),
        symbols=[x["symbol"] for x in hold],
        as_of=str(an.end) if an.end else None,
        summary=f"{ref} '{p.name}' performance and risk over {a.lookback}",
    )


def _exposures(tc: ToolContext, a: PortfolioIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    h = _holdings(tc, p)
    policy = load_policy("risk_limits")
    insts = _names(tc.db, [x["symbol"] for x in h])
    lt = portfolio_look_through(h, insts, policy)
    cls, assumed = profile_for(tc.db, tc.ctx.user_id, policy)
    prof = policy.data["profiles"][cls]
    min_rep = float((policy.data.get("look_through") or {}).get("min_indirect_report", 0.005))
    companies = [
        {
            "symbol": c.symbol,
            "name": c.name,
            "sector": c.sector,
            "direct": _r(c.direct),
            "through_funds": _r(c.indirect),
            "total_known": _r(c.total),
            "via": list(c.via),
        }
        for c in lt.companies
        if c.direct > 0 or c.indirect >= min_rep
    ][:15]
    data = {
        "ref": ref,
        "by_asset_class": {k: _r(v) for k, v in sorted(lt.by_class.items(), key=lambda kv: -kv[1])},
        "growth_assets": _r(lt.growth_weight),
        "sectors": [
            {
                "sector": s.sector,
                "direct": _r(s.direct),
                "through_funds": _r(s.indirect),
                "total_known": _r(s.total),
            }
            for s in lt.sectors
        ],
        "companies": companies,
        "unknown_contents": [
            {"symbol": u.symbol, "weight": _r(u.weight), "unknown": u.unknown} for u in lt.unknown
        ],
        "unknown_weight": _r(lt.unknown_company_weight),
        "look_through_sources": lt.sources,
        "profile": prof["label"],
        "profile_assumed": assumed,
        "limits": {
            k: prof[k]
            for k in ("single_stock_max", "sector_max", "commodity_max", "crypto_max", "growth_min")
            if k in prof
        },
        "limits_note": "Quantara policy assumptions. Company and sector totals count only funds "
        "with recorded holdings; unknown_contents is not assumed to be zero.",
    }
    return ToolResult(
        data,
        kind="historical",
        portfolio=_pref(ref, p),
        symbols=[x["symbol"] for x in h],
        summary=f"{ref} exposure: asset classes, sectors, companies (look-through)",
    )


def _risk(tc: ToolContext, a: PortfolioIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    h = _holdings(tc, p)
    an = portfolio_analytics(tc.db, h, lookback="1Y")
    d = diagnose(tc.db, h, an, user_id=tc.ctx.user_id, now=tc.now, subject_id=str(p.id))

    def row(i: Any) -> dict[str, Any]:
        return {
            "rule_id": i.rule_id,
            "severity": i.severity,
            "category": i.category_label,
            "title": i.title,
            "explanation": i.text,
            "advice": i.advice,
            "subject": i.subject,
            "evidence": i.evidence,
        }

    data = {
        "ref": ref,
        "profile": d.profile_label,
        "profile_assumed": d.profile_is_default,
        "checks_run": d.checks_run,
        "findings": [row(i) for i in d.insights],
        "data_notes": [row(i) for i in d.data_notes],
        "limited_because": d.limited,
        "rulebase": d.rulebase_ref.split("#")[0],
        "policy": d.policy_ref.split("#")[0],
        "note": d.assumption,
    }
    return ToolResult(
        data,
        kind="policy",
        portfolio=_pref(ref, p),
        symbols=[x["symbol"] for x in h],
        summary=f"{ref} risk checks: {len(d.insights)} finding(s)"
        + (": " + "; ".join(i.title for i in d.insights[:3]) if d.insights else ""),
    )


def _alt_rows(v: OptimizationView) -> list[dict[str, Any]]:
    return [
        {
            "key": x.key,
            "title": x.title,
            "status": x.status,
            "recommended": x.recommended,
            "expected_yearly_return_estimate": _v(x.expected_return),
            "volatility_estimate": _v(x.volatility),
            "sharpe_estimate": _v(x.sharpe),
            "share_moved": x.turnover,
            "weights": {w.symbol: w.weight for w in x.weights if w.weight > 0},
            "reason": x.reason,
        }
        for x in v.alternatives
    ]


def _improve(tc: ToolContext, a: ImproveIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    h = _holdings(tc, p)
    v = optimize(
        tc.db,
        user_id=tc.ctx.user_id,
        portfolio_id=p.id,
        version=p.current_version,
        holdings=h,
        body=OptimizeIn(
            goal=a.goal,
            lookback=a.lookback,
            exclude=[s.upper() for s in a.exclude],
            keep=[s.upper() for s in a.keep],
            add=[s.upper() for s in a.add],
            max_holdings=a.max_holdings,
        ),
        now=tc.now,
    )
    if not v.available:
        return ToolResult(
            {"ref": ref, "available": False, "reason": v.unavailable_reason},
            kind="estimate",
            portfolio=_pref(ref, p),
            summary=f"{ref} optimisation unavailable",
        )
    alts = _alt_rows(v)
    e = v.estimates
    data = {
        "ref": ref,
        "available": True,
        "goal": a.goal,
        "profile": v.profile_label,
        "window": f"{v.start} to {v.end}",
        "limits": [c.label for c in v.constraints],
        "alternatives": alts,
        "conflict": v.conflict.message if v.conflict else None,
        "conflict_fixes": [r.text for r in v.conflict.relaxations] if v.conflict else [],
        "notes": v.notes,
        "risk_check_of_recommended": [i.title for i in v.risk.insights] if v.risk else [],
        "estimates": {
            "method": "class priors blended with history (Bayesian), Ledoit-Wolf risk",
            "cash_rate": _r(e.risk_free) if e else None,
            "cash_rate_source": e.risk_free_source if e else None,
            "assumed_returns": {
                pr.symbol: {
                    "assumption": _r(pr.prior, 4),
                    "history": _r(pr.historical, 4),
                    "used": _r(pr.posterior, 4),
                }
                for pr in (e.priors if e else [])
            },
            "sensitivity": [
                {"case": s.label, "weights": s.weights} for s in (e.sensitivity if e else [])
            ],
        },
        "caution": "Estimates from past prices and stated assumptions, not forecasts; trading "
        "costs and taxes excluded. Not saved: propose_change creates a proposal.",
    }
    payload = {
        **data,
        "frontier": [[pt.volatility, pt.expected_return] for pt in v.frontier],
        "portfolio_id": str(p.id),
    }
    rec = next((x for x in alts if x["recommended"]), None)
    return ToolResult(
        data,
        payload,
        kind="estimate",
        portfolio=_pref(ref, p),
        symbols=sorted({s for x in alts for s in x["weights"]}),
        as_of=str(v.end) if v.end else None,
        summary=f"{ref} optimised alternatives ({a.goal})"
        + (f"; recommended '{rec['title']}'" if rec else "; none recommended"),
    )


def _weights_from_evidence(
    tc: ToolContext, eid: str, key: str
) -> tuple[dict[str, float], str, str | None]:
    """(mix, title, profile the mix was built for: a draft's stated level, else None)."""
    if tc.conv is None:
        raise ToolError("NOT_FOUND", "No earlier evidence in this conversation.")
    ev = tc.conv.get(eid)
    if ev is None:
        raise ToolError("NOT_FOUND", f"There is no evidence {eid} in this conversation.")
    if not ev.valid:
        raise ToolError("STALE", f"{ev.id} is no longer valid ({ev.invalid_reason}); re-run it.")
    if ev.tool == "build_portfolio":
        return dict(ev.data["weights"]), "draft portfolio", ev.data.get("risk_level_key")
    if ev.tool == "suggest_improvements":
        alt = next((x for x in ev.data.get("alternatives", []) if x["key"] == key), None)
        if alt is None or alt["status"] != "OPTIMAL":
            raise ToolError("UNAVAILABLE", f"The '{key}' option is not available in {ev.id}.")
        return dict(alt["weights"]), str(alt["title"]), None
    raise ToolError("INVALID_ARGS", f"{ev.id} does not hold a portfolio mix.")


def _mix_stats(
    tc: ToolContext, mix: dict[str, float], lookback: Lookback, profile: str | None = None
) -> dict[str, Any]:
    rows = [{"symbol": s, "weight": w} for s, w in mix.items() if w > 0]
    an = portfolio_analytics(tc.db, rows, lookback=lookback)
    d = diagnose(
        tc.db, rows, an, user_id=tc.ctx.user_id, now=tc.now, persist=False, profile=profile
    )
    return {
        "weights": {s: round(w, 6) for s, w in mix.items() if w > 0},
        "window": f"{an.start} to {an.end}" if an.start else None,
        "yearly_return": _v(an.annual_return),
        "volatility": _v(an.volatility),
        "sharpe": _v(an.sharpe),
        "largest_fall": _v(an.max_drawdown),
        "effective_number_of_holdings": _v(an.effective_holdings),
        "risk_findings": [i.title for i in d.insights],
        "unavailable_reason": an.unavailable_reason,
    }


def _clean_weights(tc: ToolContext, weights: dict[str, float]) -> dict[str, float]:
    mix = {k.upper(): float(v) for k, v in weights.items() if float(v) > 0}
    total = sum(mix.values())
    if not mix or abs(total - 1.0) > 0.02:
        raise ToolError("INVALID_ARGS", "Weights must be positive fractions that add up to 1.")
    known = _names(tc.db, list(mix))
    unknown = [s for s in mix if s not in known or not known[s].investable]
    if unknown:
        raise ToolError("NOT_FOUND", f"Not investable in Quantara: {', '.join(unknown)}.")
    return {s: w / total for s, w in mix.items()}


def _compare_alloc(tc: ToolContext, a: AllocationCompareIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    h = _holdings(tc, p)
    current = {x["symbol"]: float(x["weight"]) for x in h}
    level: str | None = None
    if a.weights:
        alt, title = _clean_weights(tc, a.weights), "Mix you described"
    elif a.alternative_evidence:
        alt, title, level = _weights_from_evidence(tc, a.alternative_evidence, a.alternative)
    elif a.alternative == "equal":
        held = [s for s, w in current.items() if w > 0]
        alt, title = {s: 1 / len(held) for s in held}, "Same holdings in equal amounts"
    else:
        raise ToolError(
            "INVALID_ARGS",
            "Give alternative_evidence (a suggest_improvements or build_portfolio result), "
            "weights, or alternative='equal'.",
        )
    before, after = _mix_stats(tc, current, a.lookback), _mix_stats(tc, alt, a.lookback, level)
    data = {
        "ref": ref,
        "lookback": a.lookback,
        "current": before,
        "alternative": {"title": title, **after},
        "note": "Both mixes measured on the same past prices (history, not a forecast).",
    }
    return ToolResult(
        data,
        kind="historical",
        portfolio=_pref(ref, p),
        symbols=sorted(set(current) | set(alt)),
        summary=f"{ref} current vs {title} on past {a.lookback}",
    )


def _versions(tc: ToolContext, a: VersionsIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    rows = tc.db.scalars(
        select(PortfolioVersion)
        .where(PortfolioVersion.portfolio_id == p.id)
        .order_by(PortfolioVersion.version)
    ).all()
    if len(rows) < 2:
        raise ToolError("UNAVAILABLE", "This portfolio has only one approved version so far.")
    vb = a.version_b or rows[-1].version
    va = a.version_a or max(r.version for r in rows if r.version < vb)
    by_v = {r.version: r for r in rows}
    if va not in by_v or vb not in by_v:
        raise ToolError(
            "NOT_FOUND", f"Versions available: {', '.join(str(r.version) for r in rows)}."
        )
    ma = {x["symbol"]: float(x["weight"]) for x in by_v[va].holdings}
    mb = {x["symbol"]: float(x["weight"]) for x in by_v[vb].holdings}
    changes = {
        s: round(mb.get(s, 0.0) - ma.get(s, 0.0), 6)
        for s in sorted(set(ma) | set(mb))
        if abs(mb.get(s, 0.0) - ma.get(s, 0.0)) > 1e-6
    }
    data = {
        "ref": ref,
        "version_a": {
            "version": va,
            "approved_on": str(by_v[va].created_at.date()),
            **_mix_stats(tc, ma, "1Y"),
        },
        "version_b": {
            "version": vb,
            "approved_on": str(by_v[vb].created_at.date()),
            **_mix_stats(tc, mb, "1Y"),
        },
        "weight_changes": changes,
        "note": "Both versions measured on the same past year of prices.",
    }
    return ToolResult(
        data,
        kind="historical",
        portfolio=_pref(ref, p),
        symbols=sorted(set(ma) | set(mb)),
        summary=f"{ref} version {va} vs {vb}",
    )


# ── What-ifs and history ───────────────────────────────────────────────


def _scenario(tc: ToolContext, a: ScenarioIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    shocks = {k.upper(): float(v) for k, v in a.shocks.items()}
    if any(not -0.95 <= v <= 3.0 for v in shocks.values()):
        raise ToolError("INVALID_ARGS", "Shocks are fractions between -0.95 and 3.0.")
    try:
        v = shock(
            tc.db, _holdings(tc, p), ShockIn(preset=a.preset, shocks=shocks, lookback=a.lookback)
        )
    except QuantaraError as e:
        raise ToolError("INVALID_ARGS", e.detail) from e
    data: dict[str, Any] = {"ref": ref, "scenario": v.title, "available": v.available}
    if not v.available:
        data["reason"] = v.unavailable_reason
        return ToolResult(
            data, kind="hypothetical", portfolio=_pref(ref, p), summary=f"{ref} what-if unavailable"
        )
    direct = sum(float(r.contribution.value or 0.0) for r in v.rows if r.shocked)
    knock = sum(float(r.contribution.value or 0.0) for r in v.rows if not r.shocked)
    data.update(
        {
            "assumed_moves": v.shocks,
            "horizon_days": v.horizon_days,
            "window": f"{v.start} to {v.end}" if v.start else None,
            "portfolio_change_estimate": _v(v.portfolio),
            "range_low": _v(v.low),
            "range_high": _v(v.high),
            "direct_impact": _r(direct),
            "modelled_knock_on_impact": _r(knock),
            "holdings": [
                {
                    "symbol": r.symbol,
                    "weight": r.weight,
                    "directly_shocked": r.shocked,
                    "change_estimate": _v(r.change),
                    "contribution": _v(r.contribution),
                }
                for r in v.rows
            ],
            "assumptions": v.assumptions,
            "not_a_prediction": True,
        }
    )
    payload = {**data, "portfolio_id": str(p.id), "lookback": a.lookback}
    return ToolResult(
        data,
        payload,
        kind="hypothetical",
        portfolio=_pref(ref, p),
        symbols=[r.symbol for r in v.rows],
        summary=f"{ref} what-if: {v.title} ("
        + ", ".join(f"{s} {m:+.0%}" for s, m in v.shocks.items())
        + ")",
    )


def _crises(tc: ToolContext, a: PortfolioIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    try:
        v = history(tc.db, _holdings(tc, p))
    except QuantaraError as e:
        raise ToolError("INVALID_ARGS", e.detail) from e
    eps = [
        {
            "title": e.title,
            "period": f"{e.start} to {e.end}",
            "available": e.available,
            "reason": e.unavailable_reason,
            "total_return": _v(e.total_return),
            "largest_fall": _v(e.max_drawdown),
        }
        for e in v.episodes
    ]
    return ToolResult(
        {"ref": ref, "episodes": eps, "note": "The current mix replayed on actual past prices."},
        kind="historical",
        portfolio=_pref(ref, p),
        summary=f"{ref} replay of past crises",
    )


def _backtest(tc: ToolContext, a: BacktestToolIn) -> ToolResult:
    ref, p = _portfolio(tc, a.portfolio)
    try:
        v = backtest(tc.db, _holdings(tc, p), BacktestIn(rebalance=a.rebalance, years=a.years))
    except QuantaraError as e:
        raise ToolError("INVALID_ARGS", e.detail) from e
    if not v.available:
        return ToolResult(
            {"ref": ref, "available": False, "reason": v.unavailable_reason},
            kind="historical",
            portfolio=_pref(ref, p),
            summary=f"{ref} backtest unavailable",
        )
    strat = [
        {
            "key": s.key,
            "title": s.title,
            "total_return": _v(s.total_return),
            "yearly_return": _v(s.cagr),
            "volatility": _v(s.volatility),
            "sharpe": _v(s.sharpe),
            "largest_fall": _v(s.max_drawdown),
        }
        for s in v.strategies
    ]
    years_avail = (v.end - v.start).days / 365.25 if v.start and v.end else None
    data = {
        "ref": ref,
        "available": True,
        "period_evaluated": f"{v.start} to {v.end}",
        "years_requested": a.years,
        "years_evaluated": _r(years_avail, 2),
        "rebalance": v.rebalance,
        "cost_bps": v.cost_bps,
        "strategies": strat,
        "assumptions": v.assumptions,
    }
    if a.years and years_avail is not None and years_avail < a.years - 0.1:
        data["shorter_than_requested"] = (
            "Only this much shared price history exists for these investments."
        )
    payload = {
        **data,
        "curves": {s.key: [[str(d), round(x, 6)] for d, x in s.curve] for s in v.strategies},
    }
    return ToolResult(
        data,
        payload,
        kind="historical",
        portfolio=_pref(ref, p),
        as_of=str(v.end),
        summary=f"{ref} backtest {v.start} to {v.end}, {v.rebalance}",
    )


# ── Construction and proposals ─────────────────────────────────────────

BUILD_CANDIDATES = {
    "growth": ["VTI", "QQQ", "VEA", "VWO", "AGG", "GLD", "VNQ"],
    "balanced": ["VTI", "VEA", "AGG", "IEF", "GLD", "VNQ", "SGOV"],
    "income": ["SCHD", "AGG", "LQD", "TIP", "VNQ", "SGOV", "VEA"],
    "preservation": ["SGOV", "SHY", "AGG", "TIP", "IEF", "GLD", "VTI"],
}
GOAL_PROFILE = {
    "growth": "growth",
    "balanced": "balanced",
    "income": "cautious",
    "preservation": "conservative",
}


def _build(tc: ToolContext, a: BuildIn) -> ToolResult:
    policy = load_policy("risk_limits")
    saved, assumed = profile_for(tc.db, tc.ctx.user_id, policy)
    level = a.risk_level or (saved if not assumed else GOAL_PROFILE[a.goal])
    notes: list[str] = []
    cands = list(BUILD_CANDIDATES[a.goal])
    if a.allow_crypto:
        cands.append("IBIT")
    cands += [s.upper() for s in a.include]
    excluded = {s.upper() for s in a.exclude}
    insts = _names(tc.db, list(dict.fromkeys(cands)))
    bad = [s for s in cands if s not in insts or not insts[s].investable]
    if bad:
        raise ToolError("NOT_FOUND", f"Not investable in Quantara: {', '.join(bad)}.")
    sectors = {s.strip().lower() for s in a.exclude_sectors}
    keep = []
    for s in dict.fromkeys(cands):
        inst = insts[s]
        if s in excluded or (inst.sector and inst.sector.lower() in sectors):
            continue
        keep.append(s)
    if sectors:
        notes.append(
            "Sector exclusions remove sector funds and individual stocks in those sectors; broad "
            "funds still hold some companies from every sector."
        )
    if not keep:
        raise ToolError("INVALID_ARGS", "Nothing is left to invest in after those exclusions.")
    v = optimize(
        tc.db,
        user_id=tc.ctx.user_id,
        portfolio_id=NIL,
        version=0,
        holdings=[],
        body=OptimizeIn(goal="fit", lookback="3Y", add=keep, max_holdings=a.max_holdings),
        now=tc.now,
        profile=level,
    )
    if not v.available:
        raise ToolError("UNAVAILABLE", v.unavailable_reason or "Not enough shared price history.")
    fit = next((x for x in v.alternatives if x.key == "fit"), None)
    if fit is None or fit.status != "OPTIMAL":
        raise ToolError(
            "INFEASIBLE",
            (v.conflict.message if v.conflict else "No mix meets all the limits.")
            + " Relax a preference or allow more investment types.",
        )
    weights = {w.symbol: w.weight for w in fit.weights if w.weight > 0}
    data: dict[str, Any] = {
        "status": "draft, not saved",
        "goal": a.goal,
        "risk_level": policy.data["profiles"][level]["label"],
        "risk_level_key": level,
        "risk_level_source": "stated"
        if a.risk_level
        else ("saved profile" if not assumed else "goal default"),
        "horizon_years": a.horizon_years,
        "weights": weights,
        "amounts_usd": {s: round(w * a.amount_usd, 2) for s, w in weights.items()}
        if a.amount_usd
        else None,
        "expected_yearly_return_estimate": _v(fit.expected_return),
        "volatility_estimate": _v(fit.volatility),
        "candidates_considered": keep,
        "limits": [c.label for c in v.constraints],
        "risk_check": [i.title for i in v.risk.insights] if v.risk else [],
        "window": f"{v.start} to {v.end}",
        "notes": notes + v.notes,
        "caution": "A starting point from estimates and policy assumptions, not a recommendation "
        "to buy. propose_new_portfolio saves it as a proposal for approval.",
    }
    if a.horizon_years and a.horizon_years < 3 and a.goal == "growth":
        data["notes"].append(
            "A horizon under 3 years leaves little time to recover from a fall; a safer mix may suit."
        )
    return ToolResult(
        data,
        kind="estimate",
        symbols=list(weights),
        as_of=str(v.end) if v.end else None,
        summary=f"draft {a.goal} portfolio ({data['risk_level']}): "
        + ", ".join(f"{s} {w:.0%}" for s, w in sorted(weights.items(), key=lambda kv: -kv[1])),
    )


def _proposal_guard(tc: ToolContext) -> None:
    if tc.proposals_made >= 1:
        raise ToolError("LIMIT", "Only one proposal can be prepared per answer.")


def _propose(tc: ToolContext, a: ProposeIn) -> ToolResult:
    _proposal_guard(tc)
    ref, p = _portfolio(tc, a.portfolio)
    h = _holdings(tc, p)
    record_id = None
    if a.from_evidence:
        ev = tc.conv.get(a.from_evidence) if tc.conv else None
        if ev is None or ev.portfolio_id != p.id:
            raise ToolError("INVALID_ARGS", "That evidence is not a suggestion for this portfolio.")
        weights, title, _level = _weights_from_evidence(tc, a.from_evidence, a.alternative)
    else:
        v = optimize(
            tc.db,
            user_id=tc.ctx.user_id,
            portfolio_id=p.id,
            version=p.current_version,
            holdings=h,
            body=OptimizeIn(goal="fit"),
            now=tc.now,
        )
        alt = next((x for x in v.alternatives if x.key == a.alternative), None)
        if alt is None or alt.status != "OPTIMAL":
            raise ToolError(
                "UNAVAILABLE", "That suggestion is not available for this portfolio now."
            )
        weights, title, record_id = (
            {w.symbol: w.weight for w in alt.weights if w.weight > 0},
            alt.title,
            v.record_id,
        )
    holdings = [Holding(symbol=s, weight=w) for s, w in weights.items()]
    pr = propose(
        tc.db,
        tc.ctx,
        p,
        holdings,
        source="copilot",
        summary=f"Suggested by Quantara's advisor: {GOALS[a.alternative][0]}.",
        rationale={
            "alternative": a.alternative,
            "record_id": record_id,
            "evidence": a.from_evidence,
        },
    )
    tc.proposals_made += 1
    current = {x["symbol"]: float(x["weight"]) for x in h}
    data = {
        "ref": ref,
        "proposal_created": True,
        "status": "pending",
        "alternative": title,
        "weights": weights,
        "current_weights": current,
        "approval": "Waiting for the user's approval in Quantara; nothing has changed.",
    }
    payload = {**data, "proposal_id": str(pr.id), "portfolio_id": str(p.id)}
    return ToolResult(
        data,
        payload,
        kind="proposal",
        portfolio=_pref(ref, p),
        symbols=list(weights),
        summary=f"pending proposal for {ref}: {title} [status: pending]",
    )


def _propose_new(tc: ToolContext, a: ProposeNewIn) -> ToolResult:
    _proposal_guard(tc)
    weights, _title, _level = _weights_from_evidence(tc, a.draft_evidence, "fit")
    ev = tc.conv.get(a.draft_evidence) if tc.conv else None
    if ev is None or ev.tool != "build_portfolio":
        raise ToolError("INVALID_ARGS", "draft_evidence must be a build_portfolio draft.")
    goal = {"growth": "grow", "balanced": "grow", "income": "income", "preservation": "preserve"}
    p, pr = create_portfolio(
        tc.db,
        tc.ctx,
        name=a.name,
        goal=goal.get(str(ev.data.get("goal")), "grow"),
        notional_usd=None,
        holdings=[Holding(symbol=s, weight=w) for s, w in weights.items()],
        source="copilot",
        rationale={"evidence": ev.id, "window": ev.data.get("window"), "draft": ev.summary},
    )
    tc.proposals_made += 1
    data = {
        "proposal_created": True,
        "status": "pending",
        "name": p.name,
        "weights": weights,
        "approval": "A new, empty portfolio waits for the user to approve these holdings in "
        "Quantara; nothing is invested.",
    }
    payload = {**data, "proposal_id": str(pr.id), "portfolio_id": str(p.id), "current_weights": {}}
    return ToolResult(
        data,
        payload,
        kind="proposal",
        symbols=list(weights),
        summary=f"pending proposal: new portfolio '{p.name}' [status: pending]",
    )


# ── Knowledge, profile, education ──────────────────────────────────────

TOPICS = {
    "optimizer": (
        "Quantara compares several mixes within your profile's limits: best fit (balances the "
        "estimated return against swings using your profile's risk aversion), lowest risk, best "
        "return for the risk, an equal split and evenly spread risk. A constraint solver first "
        "decides which investments to hold when you set a holdings count or minimum size; a "
        "convex optimiser then sets the weights. The suggested mix is checked by the same risk "
        "rules as your portfolio. Nothing is saved until you approve a proposal."
    ),
    "expected_returns": (
        "Expected returns start from a cautious long-run assumption per kind of investment: stocks "
        "earn the cash rate plus their market sensitivity (beta) times an assumed equity premium; "
        "bonds start from the current Treasury yield of a similar maturity; gold and crypto are "
        "assumed to earn no premium over cash. Each is then moved toward its own past average in "
        "proportion to how reliable that average is (longer history and lower volatility count "
        "more). These are estimates, not forecasts."
    ),
    "look_through": (
        "For S&P 500 funds (SPY, IVV, VOO) Quantara knows the holdings from SPY's published daily "
        "holdings file, so it adds the companies and sectors inside them to what you hold "
        "directly. For other funds (QQQ, VTI, VEA, ...) the contents are unknown to Quantara, so "
        "company and sector checks are incomplete for that share and say so."
    ),
    "risk_rules": (
        "The risk check is a rule-based expert system: facts about the portfolio (weights, asset "
        "classes, sectors, correlations, volatility, data freshness) are matched against "
        "versioned production rules by forward chaining; meta-rules suppress conclusions that "
        "stale data would make unreliable. Limits come from a versioned policy file and are "
        "Quantara policy assumptions."
    ),
}


def _explain(tc: ToolContext, a: ExplainIn) -> ToolResult:
    policy = load_policy("risk_limits")
    cls, assumed = profile_for(tc.db, tc.ctx.user_id, policy)
    prof = policy.data["profiles"][cls]
    data: dict[str, Any] = {"profile": prof["label"], "profile_assumed": assumed}
    if a.rule_id:
        rb = load_rulebase("risk")
        rule = next((r for r in rb.rules if r.id == a.rule_id.strip().upper()), None)
        if rule is None:
            raise ToolError("NOT_FOUND", f"No rule {a.rule_id}.")
        conds = " ".join(repr(c) for c in rule.conditions)
        data.update(
            {
                "rule_id": rule.id,
                "title": rule.title or rule.description,
                "description": rule.description,
                "rationale": " ".join(str(rule.rationale or "").split()),
                "category": rule.category,
                "severity": rule.severity,
                "rulebase": rb.ref.split("#")[0],
                "limits_for_profile": {
                    k: prof[k] for k in prof if isinstance(prof[k], int | float) and k in conds
                },
                "general_settings": {k: v for k, v in policy.data["general"].items() if k in conds},
                "note": "Thresholds are Quantara policy assumptions, not regulations.",
            }
        )
        summary = f"rule {rule.id}: {rule.title or rule.description}"
    elif a.limit:
        key = a.limit.strip()
        if key not in prof:
            raise ToolError("NOT_FOUND", f"No limit called {key}.")
        data.update(
            {
                "limit": key,
                "value_for_profile": prof[key],
                "all_profiles": {v["label"]: v.get(key) for v in policy.data["profiles"].values()},
                "policy": f"{policy.policy_id} {policy.version}",
                "note": "Quantara policy assumption, not an industry standard or regulation.",
            }
        )
        summary = f"limit {key} = {prof[key]} for {prof['label']}"
    elif a.topic:
        est = load_policy("estimation")
        data.update({"topic": a.topic, "explanation": TOPICS[a.topic]})
        if a.topic == "expected_returns":
            data["assumptions"] = {
                "equity_risk_premium": est.data["equity_risk_premium"],
                "commodity_premium": est.data["commodity_premium"],
                "crypto_premium": est.data["crypto_premium"],
                "policy": f"{est.policy_id} {est.version} (Quantara policy assumption)",
            }
        summary = f"method: {a.topic}"
    else:
        raise ToolError("INVALID_ARGS", "Give rule_id, limit or topic.")
    return ToolResult(data, kind="policy", summary=summary)


def _profile(tc: ToolContext, _: NoArgs) -> ToolResult:
    policy = load_policy("risk_limits")
    cls, assumed = profile_for(tc.db, tc.ctx.user_id, policy)
    prof = policy.data["profiles"][cls]
    data = {
        "profile": prof["label"],
        "assumed_because_not_completed": assumed,
        "description": prof["text"],
        "limits": {
            k: v for k, v in prof.items() if isinstance(v, int | float) and k != "risk_aversion"
        },
        "limits_note": "Quantara policy assumptions, not industry standards.",
    }
    return ToolResult(data, kind="policy", summary=f"profile {prof['label']}")


def _calc(_tc: ToolContext, a: CalcIn) -> ToolResult:
    def need(*names: str) -> list[float]:
        vals = [getattr(a, n) for n in names]
        missing = [n for n, v in zip(names, vals, strict=True) if v is None]
        if missing:
            raise ToolError("INVALID_ARGS", f"{a.calc} needs: {', '.join(missing)}.")
        return [float(v) for v in vals]

    try:
        match a.calc:
            case "compound_growth":
                principal, rate, years = need("principal", "annual_rate", "years")
                r = pf.compound_growth(principal, float(a.monthly or 0.0), rate, years)
            case "savings_goal":
                target, years, rate = need("target", "years", "annual_rate")
                r = pf.savings_goal(target, years, rate, float(a.principal or 0.0))
            case "loan_payment":
                r = pf.loan_payment(*need("principal", "annual_rate", "years"))
            case "debt_payoff":
                r = pf.debt_payoff(*need("principal", "annual_rate", "monthly"))
            case "emergency_fund":
                r = pf.emergency_fund(*need("monthly_expenses"))
            case "inflation":
                r = pf.inflation(*need("principal", "inflation", "years"))
            case "rule_of_72":
                r = pf.rule_of_72(*need("annual_rate"))
    except pf.CalcError as e:
        raise ToolError("INVALID_ARGS", str(e)) from e
    data = {
        "calculation": r.calc,
        "inputs": r.inputs,
        "results": r.results,
        "notes": [*r.notes, "Hypothetical example from the inputs given; not a forecast."],
    }
    payload = {**data, "path": [[y, v] for y, v in r.path], "path_label": r.path_label}
    return ToolResult(data, payload, kind="hypothetical", summary=f"calculator {r.calc} {r.inputs}")


def _recall(tc: ToolContext, a: RecallIn) -> ToolResult:
    ev = tc.conv.get(a.evidence) if tc.conv else None
    if ev is None:
        raise ToolError("NOT_FOUND", f"There is no evidence {a.evidence} in this conversation.")
    if not ev.valid:
        raise ToolError("STALE", f"{ev.id} is no longer valid ({ev.invalid_reason}); re-run it.")
    return ToolResult(
        {"evidence": ev.id, "data": ev.data}, kind="reference", summary=f"recalled {ev.id}"
    )


def _remember(tc: ToolContext, a: PreferenceIn) -> ToolResult:
    if tc.conv is not None:
        tc.conv.preferences[a.key] = a.value
    return ToolResult(
        {"remembered": {a.key: a.value}, "scope": "this conversation only"},
        kind="preference",
        summary=f"preference {a.key}: {a.value}",
    )


TOOLS: tuple[Tool, ...] = (
    Tool(
        "list_portfolios",
        "Looking up your portfolios",
        "The user's portfolios: references (P1...), names, approved version and holdings.",
        "read",
        NoArgs,
        _list_portfolios,
    ),
    Tool(
        "search_investments",
        "Searching investments",
        "Find investments Quantara tracks by name, ticker or theme (e.g. 'gold', 'Apple').",
        "read",
        SearchIn,
        _search,
    ),
    Tool(
        "get_investment",
        "Looking up the investment",
        "One investment: latest price with date and freshness, past returns (1 day to 5 years), "
        "1-year volatility and largest fall, risk level, description.",
        "read",
        SymbolIn,
        _asset,
    ),
    Tool(
        "compare_investments",
        "Comparing investments",
        "Compare 2-5 investments over 1Y/3Y/5Y on shared dates: return, volatility, largest "
        "fall, price history and correlations. For 'X vs Y' questions (stocks, ETFs, gold, BTC).",
        "compute",
        CompareIn,
        _compare,
    ),
    Tool(
        "market_movers",
        "Checking market movers",
        "Rank tracked investments by the latest session's change or the past year: top or "
        "bottom performers, by category, or the 11 sector funds for sector performance.",
        "read",
        MoversIn,
        _movers,
    ),
    Tool(
        "portfolio_overview",
        "Measuring your portfolio",
        "A portfolio's holdings and past behaviour over 1Y/3Y/5Y: return, yearly return, "
        "volatility, Sharpe, Sortino, largest fall, VaR, beta, effective number of holdings, "
        "diversification ratio, asset-class and direct sector split, each holding's share of "
        "risk, correlations and value history.",
        "compute",
        OverviewIn,
        _overview,
    ),
    Tool(
        "get_exposures",
        "Looking through your funds",
        "Exposure by asset class, sector and company, counting companies inside S&P 500 funds "
        "(verified holdings) and listing funds whose contents are unknown; with profile limits.",
        "compute",
        PortfolioIn,
        _exposures,
    ),
    Tool(
        "check_risk",
        "Checking risk rules",
        "Run Quantara's rule-based risk checks (concentration, look-through, correlation, "
        "diversification, fit with profile, data quality). Findings carry rule IDs.",
        "compute",
        PortfolioIn,
        _risk,
    ),
    Tool(
        "suggest_improvements",
        "Comparing better-fitting mixes",
        "Optimised alternatives within the profile's limits (estimates, not forecasts), with the "
        "assumptions, sensitivity, risk check and any conflict. Options: goal, exclude, keep, "
        "add, max_holdings, lookback. Does not save anything.",
        "compute",
        ImproveIn,
        _improve,
    ),
    Tool(
        "compare_allocations",
        "Comparing the two mixes",
        "Current mix vs an alternative (from earlier evidence, or weights the user described), "
        "both measured on the same past prices, with risk-check findings for each.",
        "compute",
        AllocationCompareIn,
        _compare_alloc,
    ),
    Tool(
        "compare_versions",
        "Comparing portfolio versions",
        "Two approved versions of a portfolio: weight changes and past-year behaviour of each.",
        "compute",
        VersionsIn,
        _versions,
    ),
    Tool(
        "run_scenario",
        "Running the what-if",
        "Hypothetical move in one or more investments (preset or custom size), propagated to "
        "the portfolio through past co-movement; splits direct impact from modelled knock-on "
        "impact, with a 90% range. Not a prediction.",
        "compute",
        ScenarioIn,
        _scenario,
    ),
    Tool(
        "past_crises",
        "Replaying past market falls",
        "How the current mix would have done in named crises (e.g. 2020, 2022) on actual prices.",
        "compute",
        PortfolioIn,
        _crises,
    ),
    Tool(
        "run_backtest",
        "Testing strategies on past prices",
        "Walk-forward backtest of the current mix (kept on target or left alone) vs simple "
        "strategies over the most recent N years (years) or all shared history: return, yearly "
        "return, volatility, Sharpe, largest fall. No look-ahead; costs included.",
        "compute",
        BacktestToolIn,
        _backtest,
    ),
    Tool(
        "build_portfolio",
        "Drafting a portfolio",
        "Draft a new diversified portfolio from goal, risk level, horizon, amount, wanted and "
        "excluded investments or sectors, using the optimiser, constraint solver and risk "
        "rules. Returns a draft only; nothing is saved.",
        "compute",
        BuildIn,
        _build,
    ),
    Tool(
        "propose_change",
        "Preparing a proposal",
        "Create a proposal for an existing portfolio from a suggested mix (prefer from_evidence). "
        "Only when the user asks for it. It waits for the user's approval; nothing changes.",
        "propose",
        ProposeIn,
        _propose,
    ),
    Tool(
        "propose_new_portfolio",
        "Preparing a new-portfolio proposal",
        "Save a build_portfolio draft as a new portfolio proposal awaiting the user's approval. "
        "Only when the user explicitly asks to save or create it.",
        "propose",
        ProposeNewIn,
        _propose_new,
    ),
    Tool(
        "explain_rule",
        "Checking the knowledge base",
        "Explain a risk rule (rule_id), a policy limit (limit) and its value per profile, or a "
        "method (topic: optimizer, expected_returns, look_through, risk_rules).",
        "read",
        ExplainIn,
        _explain,
    ),
    Tool(
        "get_profile",
        "Checking your profile",
        "The user's risk profile and all its limits (Quantara policy assumptions).",
        "read",
        NoArgs,
        _profile,
    ),
    Tool(
        "finance_calculator",
        "Calculating",
        "Deterministic personal-finance example from the inputs given: compound_growth, "
        "savings_goal, loan_payment, debt_payoff, emergency_fund, inflation, rule_of_72. Rates "
        "are decimals the user states or accepts as assumptions.",
        "compute",
        CalcIn,
        _calc,
    ),
    Tool(
        "recall_evidence",
        "Reviewing earlier results",
        "Full data of an earlier evidence item (E#) in this conversation, if still valid.",
        "read",
        RecallIn,
        _recall,
    ),
    Tool(
        "remember_preference",
        "Noting your preference",
        "Remember a preference the user stated (goal, horizon, risk comfort, exclusions...) for "
        "this conversation only.",
        "read",
        PreferenceIn,
        _remember,
    ),
)
TOOL_BY_NAME = {t.name: t for t in TOOLS}


def portfolio_refs(db: Session, user_id: uuid.UUID) -> dict[str, uuid.UUID]:
    rows = db.scalars(
        select(Portfolio)
        .where(Portfolio.user_id == user_id, Portfolio.archived.is_(False))
        .order_by(Portfolio.created_at)
    ).all()
    return {f"P{i + 1}": p.id for i, p in enumerate(rows)}


def call(tc: ToolContext, name: str, args: dict[str, Any]) -> ToolResult:
    """Validate and run one tool. Raises ToolError with a model-readable message."""
    tool = TOOL_BY_NAME.get(name)
    if tool is None:
        raise ToolError("UNKNOWN_TOOL", f"There is no tool called {name}.")
    try:
        parsed = tool.input_model.model_validate(args or {})
    except ValidationError as e:
        err = e.errors(include_url=False)[0]
        where = ".".join(str(x) for x in err.get("loc", ()))
        raise ToolError("INVALID_ARGS", f"{where}: {err['msg']}" if where else err["msg"]) from e
    if isinstance(parsed, ScenarioIn) and parsed.preset is None and not parsed.shocks:
        raise ToolError("INVALID_ARGS", "Give a preset or at least one custom shock.")
    try:
        return tool.run(tc, parsed)
    except QuantaraError as e:
        raise ToolError("FAILED", e.detail) from e
