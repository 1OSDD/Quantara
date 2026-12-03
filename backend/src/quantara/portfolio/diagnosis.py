"""Risk diagnosis: portfolio facts -> forward-chaining rule base -> plain-language insights.

The Risk Agent's knowledge-based core (docs/INTELLIGENCE_DESIGN.md §3.4-3.5). Facts come from the
holdings, the instrument catalogue, deterministic analytics and the investor's profile; limits
come from the versioned policy ``risk_limits`` (Quantara policy assumptions). Every run keeps a
full inference trace for the technical area.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quantara.core.types import Freshness
from quantara.data.freshness import classify
from quantara.data.models import Instrument, PriceBarDaily
from quantara.knowledge.engine.core import SEVERITY_RANK, Fact, WorkingMemory, forward_chain
from quantara.knowledge.models import InferenceTrace
from quantara.knowledge.policy import Policy, load_policy
from quantara.knowledge.rulebase import load_rulebase
from quantara.portfolio.analytics import CASH, PortfolioAnalytics
from quantara.portfolio.lookthrough import (
    AssetMeta,
    LookThrough,
    look_through,
    sp500_holdings,
    trackers_from_policy,
)
from quantara.portfolio.models import InvestorProfile

CATEGORY_LABEL = {
    "concentration": "Concentration",
    "diversification": "Diversification",
    "correlation": "Holdings moving together",
    "volatility_mismatch": "Fit with your profile",
    "profile_fit": "Fit with your profile",
    "data_quality": "Data notes",
}


def portfolio_look_through(
    holdings: list[dict[str, Any]], instruments: dict[str, Instrument], policy: Policy
) -> LookThrough:
    """Look-through exposure with the policy's verified trackers (S&P 500 via SPY holdings)."""
    meta = {
        s: AssetMeta(s, i.name, i.type, i.asset_class, i.sector, i.tracks)
        for s, i in instruments.items()
    }
    weights = {h["symbol"]: float(h["weight"]) for h in holdings}
    return look_through(
        weights, meta, {"SP500": sp500_holdings()}, trackers_from_policy(policy.data)
    )


class RiskInsight(BaseModel):
    rule_id: str
    severity: str
    category: str
    category_label: str
    title: str
    text: str
    advice: str
    subject: str | None
    evidence: dict[str, float | str]


class RiskDiagnosis(BaseModel):
    profile_class: str
    profile_label: str
    profile_is_default: bool
    insights: list[RiskInsight]
    data_notes: list[RiskInsight]
    checks_run: int
    limited: list[str]
    trace_id: uuid.UUID | None
    rulebase_ref: str
    policy_ref: str
    # The profile's numeric limits (Quantara policy assumptions), so screens can place a figure
    # against the investor's own limit (e.g. volatility against vol_max) without re-deriving it.
    limits: dict[str, float] = Field(default_factory=dict)
    assumption: str = (
        "Limits used here are Quantara policy assumptions, not industry standards or advice "
        "rules. No finding means none of these checks was triggered, not that the portfolio "
        "is safe."
    )


def profile_for(db: Session, user_id: uuid.UUID | None, policy: Policy) -> tuple[str, bool]:
    row = db.get(InvestorProfile, user_id) if user_id else None
    if row is not None and row.risk_class and row.risk_class in policy.data["profiles"]:
        return row.risk_class, False
    return str(policy.data["default_profile"]), True


def build_facts(  # noqa: PLR0912, PLR0915 (one block per fact family, kept together for traceability)
    holdings: list[dict[str, Any]],
    instruments: dict[str, Instrument],
    analytics: PortfolioAnalytics,
    *,
    profile_class: str,
    policy: Policy,
    stale: set[str],
    lt: LookThrough | None = None,
) -> WorkingMemory:
    wm = WorkingMemory()

    def add(pred: str, *args: Any, source: str) -> None:
        wm.add(Fact(pred, tuple(args)), source)

    prof = policy.data["profiles"][profile_class]
    add("profile", profile_class, source="user")
    add("profile_label", prof["label"], source="user")
    for k, v in prof.items():
        if isinstance(v, int | float) and not isinstance(v, bool):
            add("limit", k, float(v), source="policy")
    for k, v in policy.data["general"].items():
        add("general", k, float(v), source="policy")
    broad = set(policy.data["broad_market_funds"])

    weights = {h["symbol"]: float(h["weight"]) for h in holdings}
    add("holdings_count", len(weights), source="data")
    add("risky_count", sum(1 for s in weights if s != CASH), source="data")
    add("risky_weight", sum(w for s, w in weights.items() if s != CASH), source="data")
    class_w: dict[str, float] = {"cash": 0.0}
    sector_w: dict[str, float] = {}
    broad_w = 0.0
    for sym, w in weights.items():
        inst = instruments.get(sym)
        add("holding", sym, w, source="user")
        if inst is None:
            continue
        add("name", sym, inst.name, source="data")
        add("asset_type", sym, inst.type.lower(), source="data")
        add("asset_class", sym, inst.asset_class, source="data")
        class_w[inst.asset_class] = class_w.get(inst.asset_class, 0.0) + w
        if sym in broad:
            add("broad_fund", sym, source="policy")
            broad_w += w
        if inst.sector and inst.asset_class == "equity":
            sector_w[inst.sector] = sector_w.get(inst.sector, 0.0) + w
    add("broad_weight", broad_w, source="data")
    for c, w in class_w.items():
        add("class_weight", c, w, source="data")
    growth = sum(w for c, w in class_w.items() if c in {"equity", "real_estate", "crypto"})
    add("growth_weight", growth, source="data")
    if lt is None:
        for s, w in sector_w.items():
            add("sector_weight", s, w, source="data")
    else:
        # Industry weight = direct holdings and sector funds + companies held through funds whose
        # contents are recorded (verified look-through). Unknown fund contents are reported, not 0.
        for se in lt.sectors:
            add("sector_weight", se.sector, se.total, source="lookthrough")
        for co in lt.companies:
            if co.indirect > 0:
                add(
                    "company_exposure",
                    co.symbol,
                    co.name,
                    co.total,
                    co.direct,
                    co.indirect,
                    source="lookthrough",
                )
        if lt.unknown:
            funds = ", ".join(u.symbol for u in lt.unknown)
            add("lookthrough_unknown", lt.unknown_company_weight, funds, source="lookthrough")

    for sym in analytics.missing_data:
        add("missing_data", sym, source="data")
    for sym in analytics.price_only_assets:
        add("price_only", sym, source="data")
    for sym in sorted(stale & set(weights)):
        add("stale", sym, source="data")
    if not analytics.available and not analytics.missing_data and analytics.observations > 0:
        add("short_history", analytics.observations, analytics.min_observations, source="data")

    if analytics.available:
        for name, metric in (
            ("volatility", analytics.volatility),
            ("effective_holdings", analytics.effective_holdings),
            ("diversification_ratio", analytics.diversification_ratio),
        ):
            if metric.value is not None:
                add("metric", name, float(metric.value), source="analytics")
        syms = analytics.correlation_symbols
        for i, a in enumerate(syms):
            for j in range(i + 1, len(syms)):
                if CASH not in (a, syms[j]):
                    add("corr", a, syms[j], float(analytics.correlation[i][j]), source="analytics")
    elif analytics.effective_holdings.value is not None:
        add(
            "metric",
            "effective_holdings",
            float(analytics.effective_holdings.value),
            source="analytics",
        )
    return wm


def stale_symbols(
    db: Session, symbols: list[str], now: datetime, *, min_lag: int | None = None
) -> set[str]:
    """Holdings whose prices are materially out of date: at least ``min_lag`` expected sessions
    (crypto: days) missing, by default the policy's ``stale_material_sessions`` (Quantara policy
    assumption). A smaller lag is still reported by the freshness state and the as-of date."""
    if min_lag is None:
        min_lag = int(load_policy("risk_limits").data["general"]["stale_material_sessions"])
    rows = db.execute(
        select(Instrument.symbol, Instrument.type, func.max(PriceBarDaily.session_date))
        .join(PriceBarDaily, PriceBarDaily.symbol == Instrument.symbol)
        .where(Instrument.symbol.in_(symbols))
        .group_by(Instrument.symbol, Instrument.type)
    )
    out: set[str] = set()
    for s, t, last in rows:
        st = classify(t, last, now)
        if st.freshness is Freshness.STALE and st.lag >= min_lag:
            out.add(s)
    return out


def diagnose(
    db: Session,
    holdings: list[dict[str, Any]],
    analytics: PortfolioAnalytics,
    *,
    user_id: uuid.UUID | None,
    now: datetime,
    subject_id: str | None = None,
    persist: bool = True,
    profile: str | None = None,
) -> RiskDiagnosis:
    """``profile`` checks against a stated profile (a draft built for a chosen risk level) instead
    of the investor's saved one, so a suggestion is judged by the limits it was built under."""
    policy = load_policy("risk_limits")
    rulebase = load_rulebase("risk")
    profile_class, is_default = profile_for(db, user_id, policy)
    if profile is not None and profile in policy.data["profiles"]:
        profile_class, is_default = profile, False
    symbols = [h["symbol"] for h in holdings]
    instruments = {
        i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))
    }
    wm = build_facts(
        holdings,
        instruments,
        analytics,
        profile_class=profile_class,
        policy=policy,
        stale=stale_symbols(db, symbols, now),
        lt=portfolio_look_through(holdings, instruments, policy),
    )
    result = forward_chain(rulebase.rules, wm)

    insights: list[RiskInsight] = []
    notes: list[RiskInsight] = []
    for c in result.conclusions:
        if c.superseded_by is not None:
            continue
        item = RiskInsight(
            rule_id=c.rule.id,
            severity=c.rule.severity,
            category=c.rule.category,
            category_label=CATEGORY_LABEL.get(c.rule.category, c.rule.category),
            title=c.rule.title or c.rule.description,
            text=c.text,
            advice=c.advice,
            subject=str(c.bindings[c.rule.subject]) if c.rule.subject else None,
            evidence={k[1:]: v if isinstance(v, str) else float(v) for k, v in c.evidence.items()},
        )
        (notes if c.rule.category == "data_quality" else insights).append(item)
    insights.sort(key=lambda i: -SEVERITY_RANK[i.severity])
    limited = []
    if result.suppressed:
        limited.append(
            "Some checks were skipped because a price is out of date; they will run again "
            "after the next data update."
        )

    trace_id = None
    if persist:
        row = InferenceTrace(
            user_id=user_id,
            subject_type="portfolio",
            subject_id=subject_id,
            engine="forward",
            rulebase_ref=rulebase.ref,
            policy_ref=policy.ref,
            summary={
                "profile": profile_class,
                "profile_is_default": is_default,
                "findings": [i.rule_id for i in insights + notes],
                "suppressed": len(result.suppressed),
            },
            trace={**result.trace, "rulebase": rulebase.ref, "policy": policy.ref},
        )
        db.add(row)
        db.flush()
        trace_id = row.id

    prof = policy.data["profiles"][profile_class]
    return RiskDiagnosis(
        profile_class=profile_class,
        profile_label=str(prof["label"]),
        profile_is_default=is_default,
        insights=insights,
        data_notes=notes,
        checks_run=sum(1 for r in rulebase.rules if r.type != "meta"),
        limited=limited,
        trace_id=trace_id,
        rulebase_ref=rulebase.ref,
        policy_ref=policy.ref,
        limits={
            k: float(v)
            for k, v in prof.items()
            if isinstance(v, int | float) and not isinstance(v, bool) and k != "risk_aversion"
        },
    )
