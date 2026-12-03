"""Portfolio optimisation service: data -> estimates -> CSP Stage A -> CVXPY Stage B -> risk check.

Pipeline (ADR-017, docs/INTELLIGENCE_DESIGN.md §5.3):
1. Aligned daily returns for the candidates (current holdings, any additions, and cash).
2. Estimates: James-Stein means and Ledoit-Wolf covariance (docs/FINANCIAL_MODELS.md §3). These
   describe the past and are not forecasts (FR-OPT-12).
3. Constraints: the profile's policy limits (the same Quantara policy assumptions the risk check
   uses), plus the investor's own choices (exclude, keep, number of holdings, minimum size,
   turnover).
4. Stage A (only when there is a holdings count or minimum size): the allocation CSP decides which
   investments to hold, preferring the ones the continuous optimiser favours (branch and bound).
5. Stage B: CVXPY problems on that support; alternatives side by side with the current mix and an
   equal split.
6. The suggested mix is checked by the risk rule base, and the run is recorded in the hash chain.
Nothing is saved to the portfolio: the investor turns a suggestion into a proposal and approves it.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.analytics import metrics as am
from quantara.analytics.estimation import Estimates, estimate
from quantara.analytics.priors import (
    PriorSpec,
    bayes_blend,
    capm_betas,
    class_prior,
    tau_for,
)
from quantara.core.basis import BasisInput, OutputKind, assess
from quantara.core.errors import ErrorCode, QuantaraError
from quantara.core.types import Freshness, Metric, MetricWarning, PriceBasis, Source, Unit
from quantara.csp.allocation import (
    AllocationSpec,
    Group,
    build_csp,
    quickxplain,
    relaxations,
    solve_allocation,
    user_constraints,
)
from quantara.csp.core import SearchOptions, solve
from quantara.data.freshness import CRYPTO_TYPES
from quantara.data.models import Instrument
from quantara.data.series import latest_rate, load_closes, load_risk_free
from quantara.governance.chain import DecisionRecordType, append_record
from quantara.knowledge.policy import load_policy
from quantara.optimization import problems as op
from quantara.portfolio.analytics import CASH, LOOKBACK_YEARS, MIN_OBSERVATIONS, portfolio_analytics
from quantara.portfolio.diagnosis import RiskDiagnosis, diagnose, profile_for
from quantara.portfolio.lookthrough import GROWTH_CLASSES, sp500_holdings, trackers_from_policy

Goal = Literal["fit", "safer", "efficient"]
MAX_CANDIDATES = 25
ENGINE_VERSION = "optimize-2.0.0"  # 2.0.0: class priors, new limits, look-through

GOALS: dict[str, tuple[str, str]] = {
    "fit": (
        "Best fit for your profile",
        "Balances expected return against ups and downs using your risk profile, "
        "within its limits.",
    ),
    "safer": (
        "Lowest risk",
        "The mix that swung the least in the period analysed, within your limits.",
    ),
    "efficient": (
        "Best return for the risk",
        "The mix with the highest past return per unit of risk above cash.",
    ),
    "equal": ("Equal split", "The same share in every allowed investment: a simple baseline."),
    "even_risk": (
        "Evenly spread risk",
        "Each investment adds about the same amount of ups and downs.",
    ),
    "current": ("Your current mix", "What you hold now, measured the same way."),
}

ASSUMPTIONS = [
    "Expected returns and risk are estimates from past prices; they are not forecasts.",
    # Investor-facing wording; the methods (class priors with a Bayesian blend, Ledoit-Wolf
    # covariance) are shown to the technical team in the estimates section.
    "Expected returns start from a cautious long-run assumption for each kind of investment "
    "(stocks, bonds, gold, crypto) and are adjusted by how it actually behaved, so a recent "
    "lucky or unlucky stretch does not dominate.",
    "Limits from your profile are Quantara policy assumptions, not industry standards.",
    "Cash is assumed to earn the 3-month US Treasury rate.",
    "Weights are rounded to 0.01%. Trading costs and taxes are not included.",
    "Nothing changes until you review and approve a proposal; Quantara never places trades.",
]


class OptimizeIn(BaseModel):
    goal: Goal = "fit"
    lookback: Literal["1Y", "3Y", "5Y"] = "3Y"
    add: list[str] = Field(default_factory=list, max_length=20)
    exclude: list[str] = Field(default_factory=list, max_length=25)
    keep: list[str] = Field(
        default_factory=list, max_length=25, description="Keep at the current weight"
    )
    max_holdings: int | None = Field(default=None, ge=1, le=MAX_CANDIDATES)
    min_position: float | None = Field(default=None, gt=0, le=0.5)
    max_turnover: float | None = Field(
        default=None, gt=0, le=1, description="Largest share of the portfolio to move (one-way)"
    )


VOL_CAP_MARGIN = 0.995


def riskless_aware_sample_cov(r: np.ndarray, names: list[str], periods: int) -> np.ndarray:
    """Annualised sample covariance with cash's row and column set to zero (riskless)."""
    cov = np.atleast_2d(np.cov(np.asarray(r, dtype=np.float64), rowvar=False, ddof=1)) * periods
    for i, s in enumerate(names):
        if s == CASH:
            cov[i, :] = 0.0
            cov[:, i] = 0.0
    out: np.ndarray = cov
    return out


class WeightRow(BaseModel):
    symbol: str
    name: str
    type: str = ""
    asset_class: str = ""
    sector: str | None = None
    weight: float
    current: float
    change: float


class AlternativeOut(BaseModel):
    key: str
    title: str
    text: str
    status: Literal["OPTIMAL", "INFEASIBLE", "FAILED", "UNAVAILABLE"]
    reason: str | None
    expected_return: Metric
    volatility: Metric
    sharpe: Metric
    weights: list[WeightRow]
    turnover: float | None = Field(
        description="Share of the portfolio that would be moved (one-way)"
    )
    recommended: bool


class PointOut(BaseModel):
    volatility: float
    expected_return: float


class CmlOut(BaseModel):
    rf: float
    slope: float
    start: PointOut
    end: PointOut
    tangency: PointOut
    leverage: bool


class ConstraintOut(BaseModel):
    id: str
    label: str
    source: Literal["profile", "you", "system"]


class RelaxationOut(BaseModel):
    constraint_id: str
    text: str
    sufficient: bool
    source: Literal["profile", "you", "system"]


class ConflictOut(BaseModel):
    message: str
    quick: list[str]
    conflict: list[ConstraintOut]
    relaxations: list[RelaxationOut]


class ActiveOut(BaseModel):
    id: str
    label: str
    shadow_price: float


class SolverOut(BaseModel):
    key: str
    problem: str
    status: str
    solver: str
    solve_time_ms: float | None
    iterations: int | None
    objective: float | None
    condition_number: float
    active: list[ActiveOut]


class StageAOut(BaseModel):
    algorithm: str
    status: str
    message: str
    grid: float
    counters: dict[str, float]
    support: list[str]
    optimal: bool | None


class PriorOut(BaseModel):
    symbol: str
    asset_class: str
    method: str
    prior: float
    historical: float
    posterior: float
    history_weight: float
    beta: float | None
    source: str


class SensitivityOut(BaseModel):
    key: str
    label: str
    status: str
    expected_return: float | None
    volatility: float | None
    weights: dict[str, float]


class EstimatesOut(BaseModel):
    mean_method: str
    cov_method: str
    shrinkage_mean: float | None
    shrinkage_cov: float | None
    clipped_eigenvalues: int
    observations: int
    periods_per_year: int
    risk_free: float
    notes: list[str]
    risk_free_source: str = ""
    priors: list[PriorOut] = Field(default_factory=list)
    sensitivity: list[SensitivityOut] = Field(default_factory=list)


class SkippedOut(BaseModel):
    symbol: str
    reason: str


class OptimizationView(BaseModel):
    available: bool
    unavailable_reason: str | None = None
    portfolio_id: str
    version: int
    goal: Goal
    start: date | None = None
    end: date | None = None
    observations: int = 0
    profile_label: str
    profile_assumed: bool
    constraints: list[ConstraintOut] = Field(default_factory=list)
    alternatives: list[AlternativeOut] = Field(default_factory=list)
    recommended: str | None = None
    frontier: list[PointOut] = Field(default_factory=list)
    cml: CmlOut | None = None
    tangency_share: float | None = None
    conflict: ConflictOut | None = None
    risk: RiskDiagnosis | None = None
    skipped: list[SkippedOut] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    warnings: list[MetricWarning] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=lambda: list(ASSUMPTIONS))
    estimates: EstimatesOut | None = None
    solvers: list[SolverOut] = Field(default_factory=list)
    stage_a: StageAOut | None = None
    record_id: str | None = None


def _bad(msg: str) -> QuantaraError:
    return QuantaraError(ErrorCode.VALIDATION_FAILED, msg, status=400)


def round_weights(names: list[str], w: np.ndarray) -> dict[str, float]:
    """Round to 0.01%, drop dust, and give the remainder to the largest weight (sum exactly 1)."""
    raw = {n: float(x) for n, x in zip(names, w, strict=True) if x >= 0.00005}
    out = {n: round(x, 4) for n, x in raw.items()}
    out = {n: x for n, x in out.items() if x > 0}
    if not out:
        return {}
    top = max(out, key=lambda n: out[n])
    out[top] = round(out[top] + (1.0 - sum(out.values())), 4)
    return out


# ── Data ──────────────────────────────────────────────────────────────


class _Returns:
    def __init__(  # noqa: PLR0917
        self,
        names: list[str],
        dates: list[date],
        r: np.ndarray,
        rf: np.ndarray,
        periods: int,
        bases: dict[str, PriceBasis],
    ) -> None:
        self.names, self.dates, self.r, self.rf, self.periods, self.bases = (
            names,
            dates,
            r,
            rf,
            periods,
            bases,
        )


def load_returns(
    db: Session, symbols: list[str], insts: dict[str, Instrument], years: int
) -> tuple[_Returns | None, list[str], str | None]:
    """Aligned simple returns over the window; returns (data, symbols without data, reason)."""
    priced = [s for s in symbols if s != CASH]
    series = load_closes(db, priced)
    rf_pct = load_risk_free(db)
    missing = [s for s in priced if s not in series]
    if CASH in symbols and rf_pct.empty:
        missing.append(CASH)
    if missing:
        return None, missing, None
    usable = [s for s in symbols if s == CASH or s in series]
    crypto_only = bool(priced) and all(insts[s].type in CRYPTO_TYPES for s in priced)
    periods = am.CALENDAR_DAYS if crypto_only else am.TRADING_DAYS
    if priced:
        frame = pd.concat({s: series[s].closes for s in priced}, axis=1, join="inner").sort_index()
    else:
        frame = pd.DataFrame(index=pd.Index(sorted(rf_pct.index)))
    if frame.empty:
        return None, [], "These investments have no price history in common."
    end = frame.index[-1]
    start_target = (pd.Timestamp(end) - pd.DateOffset(years=years)).date()
    before = frame.index[frame.index <= start_target]
    frame = frame.loc[frame.index >= (before[-1] if len(before) else frame.index[0])]
    obs = len(frame) - 1
    if obs < MIN_OBSERVATIONS:
        return (
            None,
            [],
            (
                f"These investments share only {max(obs, 0)} days of price history; "
                f"at least {MIN_OBSERVATIONS} are needed."
            ),
        )
    dates = list(frame.index)
    rf_on = rf_pct.reindex(sorted(set(rf_pct.index) | set(dates))).ffill().reindex(dates)
    rf = np.nan_to_num((rf_on / 100.0 / periods).to_numpy()[1:])
    cols = []
    for s in usable:
        cols.append(rf if s == CASH else am.simple_returns(frame[s].to_numpy()))
    bases = {s: series[s].basis for s in priced}
    if CASH in usable:
        bases[CASH] = PriceBasis.SPLIT_DIVIDEND
    return _Returns(usable, dates, np.column_stack(cols), rf, periods, bases), [], None


# ── Constraints ───────────────────────────────────────────────────────


class _Constraints:
    """One description, rendered both for CVXPY (FeasibleSet) and for the CSP (AllocationSpec)."""

    def __init__(self, names: list[str]) -> None:
        self.names = names
        self.upper: dict[str, float] = {}
        self.lower: dict[str, float] = {}
        self.locked: dict[str, float] = {}
        self.excluded: set[str] = set()
        self.groups: list[Group] = []
        self.sources: dict[str, Literal["profile", "you", "system"]] = {}
        self.max_vol: float | None = None
        # Realised (sample) covariance for the volatility cap, already divided by the margin².
        self.realised_cov: np.ndarray | None = None
        self.max_holdings: int | None = None
        self.min_position: float | None = None
        self.max_turnover: float | None = None
        # Look-through limits: (id, label, {symbol: coefficient}, upper bound). CVXPY only; the
        # CSP (Stage A) sees the direct parts of these limits.
        self.weighted: list[tuple[str, str, dict[str, float], float]] = []
        # Least share in growth assets; applied to "best fit" and "best return for the risk" only.
        self.growth_floor: Group | None = None

    def cap(self, sym: str, value: float, source: Literal["profile", "you"]) -> None:
        if value < self.upper.get(sym, 1.0):
            self.upper[sym] = value
            self.sources[f"max:{sym}"] = source

    def spec(self, grid: float = 0.05) -> AllocationSpec:
        return AllocationSpec(
            assets=tuple(self.names),
            grid=grid,
            upper=dict(self.upper),
            lower=dict(self.lower),
            min_position=self.min_position,
            locked=dict(self.locked),
            excluded=frozenset(self.excluded),
            groups=tuple(self.groups),
            min_holdings=None,
            max_holdings=self.max_holdings,
        )

    def feasible(
        self,
        cov: np.ndarray,
        *,
        w0: np.ndarray,
        vol_cap: bool,
        support: set[str] | None = None,
        growth: bool = False,
    ) -> op.FeasibleSet:
        idx = {n: i for i, n in enumerate(self.names)}
        lo, hi = [], []
        for n in self.names:
            u = 0.0 if n in self.excluded else self.upper.get(n, 1.0)
            low = self.lower.get(n, 0.0)
            if support is not None:
                if n not in support:
                    u = 0.0
                elif self.min_position:
                    low = max(low, self.min_position)
            lo.append(min(low, u))
            hi.append(u)
        plain = [*self.groups, *([self.growth_floor] if growth and self.growth_floor else [])]
        groups = tuple(
            op.GroupBound(g.id, g.label, tuple(idx[m] for m in g.members), g.lo, g.hi)
            for g in plain
        ) + tuple(
            op.GroupBound(
                gid,
                label,
                tuple(idx[s] for s in coefs),
                None,
                hi,
                coef=tuple(coefs.values()),
            )
            for gid, label, coefs, hi in self.weighted
        )
        return op.FeasibleSet(
            tuple(self.names),
            tuple(lo),
            tuple(hi),
            groups=groups,
            locked=tuple((idx[s], v) for s, v in self.locked.items()),
            w0=tuple(float(x) for x in w0),
            max_turnover=2 * self.max_turnover if self.max_turnover is not None else None,
            max_vol=self.max_vol if vol_cap else None,
            cov=tuple(tuple(float(x) for x in row) for row in cov)
            if vol_cap and self.max_vol
            else None,
            cov_realised=tuple(tuple(float(x) for x in row) for row in self.realised_cov)
            if vol_cap and self.max_vol and self.realised_cov is not None
            else None,
        )

    def with_minimal_cash(self, fs: op.FeasibleSet) -> op.FeasibleSet:
        """The same set with cash capped at the least the limits allow (two-fund separation).

        Frontier portfolios (lowest risk, best return for the risk, equal split, even risk) are
        portfolios of *risky* assets. With a riskless asset in the set, minimum variance would be
        all cash and the maximum Sharpe ratio would be degenerate (any cash dilution keeps it).
        Cash is therefore held at max(policy or user minimum, the share forced because the other
        limits cannot add up to 100%); the second term is found exactly by a linear programme.
        Locked or excluded cash is left as the user set it."""
        if CASH not in self.names or CASH in self.locked or CASH in self.excluded:
            return fs
        i = self.names.index(CASH)
        risky = np.array([0.0 if n == CASH else 1.0 for n in self.names])
        most_risky = op.max_return(risky, fs)
        if most_risky is None:
            return fs  # infeasible anyway; the solver reports the conflict
        floor = max(
            [fs.lower[i]] + [g.lo or 0.0 for g in fs.groups if g.members == (i,)],
        )
        cap = min(fs.upper[i], max(floor, 1.0 - min(most_risky, 1.0)) + 1e-9)
        upper = list(fs.upper)
        upper[i] = cap
        return replace(fs, upper=tuple(upper))

    def listing(self) -> list[ConstraintOut]:
        out = [
            ConstraintOut(
                id="budget",
                label="Fully invested (100%), no borrowing or short positions",
                source="system",
            )
        ]
        for c in user_constraints(self.spec()):
            out.append(ConstraintOut(id=c.id, label=c.label, source=self.sources.get(c.id, "you")))
        for gid, label, _coefs, hi in self.weighted:
            out.append(ConstraintOut(id=gid, label=f"{label} at most {hi:.0%}", source="profile"))
        if self.growth_floor is not None and self.growth_floor.lo:
            out.append(
                ConstraintOut(
                    id="growth_min",
                    label=(
                        f"Growth investments at least {self.growth_floor.lo:.0%} "
                        "(best fit and best return only)"
                    ),
                    source="profile",
                )
            )
        if self.max_vol is not None:
            out.append(
                ConstraintOut(
                    id="max_vol", label=f"Yearly swing at most {self.max_vol:.0%}", source="profile"
                )
            )
        if self.max_turnover is not None:
            out.append(
                ConstraintOut(
                    id="turnover",
                    label=f"Move at most {self.max_turnover:.0%} of the portfolio",
                    source="you",
                )
            )
        return out


def _reach(c: _Constraints, members: list[str]) -> float | None:
    """Largest share these investments can take together under every linear limit set so far
    (own caps, locks, exclusions, class and industry groups, look-through limits): an LP.

    The volatility ceiling and turnover are left out; they are not policy limits on the mix.
    None when those limits already conflict (the conflict is then explained, not adapted)."""
    n = len(c.names)
    fs = replace(c.feasible(np.zeros((n, n)), w0=np.zeros(n), vol_cap=False), max_turnover=None)
    share = np.array([1.0 if s in members else 0.0 for s in c.names])
    got = op.max_return(share, fs)
    return None if got is None else float(min(got, 1.0))


def _policy_constraints(  # noqa: PLR0912, PLR0915 - one block per policy limit
    c: _Constraints,
    insts: dict[str, Instrument],
    prof: dict[str, Any],
    broad: set[str],
    trackers: dict[str, set[str]] | None = None,
    *,
    cash_floor: bool = True,
) -> list[str]:
    """Translate the profile's policy limits (risk_limits.yaml) into optimiser constraints.

    Cash is a candidate only when the investor holds it or adds it (1.5.0); its profile minimum
    and maximum then apply as written. ``cash_floor`` is False when the investor excludes it.
    Returns plain-language notes about limits that had to be adapted to the candidates."""
    notes: list[str] = []
    by_class: dict[str, list[str]] = {}
    by_sector: dict[str, list[str]] = {}
    for s in c.names:
        inst = insts[s]
        by_class.setdefault(inst.asset_class, []).append(s)
        if inst.type.upper() == "EQUITY":
            c.cap(s, float(prof["single_stock_max"]), "profile")
        elif inst.type.upper() == "ETF" and s not in broad:
            c.cap(s, float(prof["single_fund_max"]), "profile")
        if inst.sector and inst.asset_class == "equity":
            by_sector.setdefault(inst.sector, []).append(s)
    for cls, key, label in (
        ("crypto", "crypto_max", "Crypto"),
        ("equity", "equity_max", "Stocks and stock funds"),
        ("commodity", "commodity_max", "Gold and other commodities"),
    ):
        members = tuple(by_class.get(cls, []))
        if members and key in prof and float(prof[key]) < 1.0:
            c.groups.append(Group(cls, label, members, hi=float(prof[key]), source="policy"))
            c.sources[f"group_max:{cls}"] = "profile"

    # Look-through: S&P 500 trackers among the candidates add their companies and industries.
    sp_funds = [s for s in c.names if s in (trackers or {}).get("SP500", set())]
    index = sp500_holdings() if sp_funds else None
    sector_coef: dict[str, dict[str, float]] = {
        sec: dict.fromkeys(m, 1.0) for sec, m in by_sector.items()
    }
    if index is not None:
        sec_share: dict[str, float] = {}
        for mem in index.members.values():
            sec_share[mem.sector] = sec_share.get(mem.sector, 0.0) + mem.weight
        for sec, share in sec_share.items():
            for f in sp_funds:
                sector_coef.setdefault(sec, {})[f] = share
        for s in c.names:
            held = index.members.get(s)
            if held is not None and insts[s].type.upper() == "EQUITY":
                coefs = {s: 1.0, **dict.fromkeys(sp_funds, held.weight)}
                c.weighted.append(
                    (
                        f"company:{s}",
                        f"{s} including what S&P 500 funds hold",
                        coefs,
                        float(prof["single_stock_max"]),
                    )
                )
    for sector, coefs in sorted(sector_coef.items()):
        gid = f"sector:{sector}"
        if index is None:
            c.groups.append(
                Group(gid, sector, tuple(coefs), hi=float(prof["sector_max"]), source="policy")
            )
            c.sources[f"group_max:{gid}"] = "profile"
        else:
            c.weighted.append(
                (gid, f"{sector} (with fund contents)", coefs, float(prof["sector_max"]))
            )

    if CASH in c.names:
        if cash_floor and float(prof["cash_min"]) > 0:
            c.groups.append(
                Group("cash", "Cash", (CASH,), lo=float(prof["cash_min"]), source="policy")
            )
            c.sources["group_min:cash"] = "profile"
        if "cash_max" in prof and float(prof["cash_max"]) < 1.0:
            # Never raised to absorb what the other limits leave over (1.5.0): when the
            # investments cannot add up to 100%, broad funds are considered instead (optimize).
            c.cap(CASH, float(prof["cash_max"]), "profile")

    # Growth floor (best fit / best return only), reduced to what the candidates can reach.
    floor = float(prof.get("growth_min", 0.0))
    if floor > 0:
        growth = [s for s in c.names if insts[s].asset_class in GROWTH_CLASSES]
        reach = _reach(c, growth)
        if not growth:
            notes.append(
                f"Your profile aims for at least {floor:.0%} in growth investments (stocks, real "
                "estate, crypto), but none are among the investments considered; adding a broad "
                "stock fund would make that possible."
            )
        else:
            lo = floor if reach is None else min(floor, round(reach - 0.005, 4))
            if lo < floor:
                notes.append(
                    f"Your profile aims for at least {floor:.0%} in growth investments; with "
                    f"these investments and limits at most about {reach:.0%} is possible, so "
                    f"{max(lo, 0):.0%} is used."
                )
            if lo > 0:
                c.growth_floor = Group(
                    "growth", "Growth investments", tuple(growth), lo=lo, source="policy"
                )
    c.max_vol = float(prof["vol_max"])
    return notes


# ── Metrics ───────────────────────────────────────────────────────────


def _metric(  # noqa: PLR0917
    value: float | None,
    unit: Unit,
    method: str,
    end: date,
    window: str,
    basis: PriceBasis,
    reason: str = "Not available for this option.",
) -> Metric:
    if value is None or not np.isfinite(value):
        return Metric.unavailable(unit, reason)
    return Metric(
        value=float(value),
        unit=unit,
        as_of=end,
        freshness=Freshness.END_OF_DAY,
        source=Source(provider="quantara-optimizer", basis=basis, method=method, window=window),
        return_derived=True,
    )


# ── Main entry point ──────────────────────────────────────────────────


def _meets_limits(view: OptimizationView) -> bool:
    return view.available and view.conflict is None and view.recommended is not None


def optimize(
    db: Session,
    *,
    user_id: uuid.UUID,
    portfolio_id: uuid.UUID,
    version: int,
    holdings: list[dict[str, Any]],
    body: OptimizeIn,
    now: datetime | None = None,
    profile: str | None = None,
) -> OptimizationView:
    """Suggested mixes for these holdings under the profile's limits.

    Cash is never added on the investor's behalf: it is considered only when it is held or added
    (and may then move within the cash limits). When the investments considered cannot meet the
    limits, the policy's broad diversifier funds are considered too and the suggestion says so;
    if that does not help either, the original explanation of the conflict is returned.

    ``profile`` overrides the investor's saved profile (portfolio drafts for a stated risk
    level); it must be one of the policy's profiles."""
    now = now or datetime.now(UTC)
    policy = load_policy("risk_limits")
    considered = {*(h["symbol"] for h in holdings), *body.add}
    diversifiers = [str(s) for s in policy.data.get("diversifiers", [])]
    # An exclusion of a diversifier that is not otherwise considered only shapes the second pass.
    first_body = body.model_copy(
        update={"exclude": [s for s in body.exclude if s in considered or s not in diversifiers]}
    )
    kw: dict[str, Any] = {
        "user_id": user_id,
        "portfolio_id": portfolio_id,
        "version": version,
        "holdings": holdings,
        "now": now,
        "profile": profile,
    }
    view = _optimize_once(db, body=first_body, **kw)
    used_body = first_body
    only_cash = not (considered - {CASH})  # nothing priced to build on
    if (view.available and not _meets_limits(view)) or only_cash:
        extra = [
            s
            for s in diversifiers
            if s not in considered and s not in body.exclude and s not in body.keep
        ][: max(0, MAX_CANDIDATES - len(considered))]
        tried = _usable(db, extra)
        if tried:
            wider_body = body.model_copy(update={"add": [*body.add, *tried]})
            wider = _optimize_once(db, body=wider_body, **kw)
            if _meets_limits(wider):
                rec = next(a for a in wider.alternatives if a.key == wider.recommended)
                used = [w.symbol for w in rec.weights if w.symbol in tried and w.weight > 0]
                wider.notes.insert(
                    0,
                    "Your current investments alone cannot meet your profile's limits, so broad "
                    f"funds were considered as well ({', '.join(tried)}). The suggestion uses "
                    + (", ".join(used) if used else "none of them")
                    + ". Cash is never added unless you hold it or choose it.",
                )
                view, used_body = wider, wider_body
            else:
                # The wider run's conflict names what really blocks a suggestion (not the lack of
                # other investments), so it is the one explained.
                if wider.available:
                    view, used_body = wider, wider_body
                view.notes.insert(
                    0,
                    "Your current investments cannot meet your profile's limits, and adding broad "
                    f"funds ({', '.join(tried)}) did not make it possible either. The limits "
                    "below explain what conflicts; cash is not added to fill the gap.",
                )
    if view.available:
        view.record_id = _record(db, user_id, now, view, used_body, policy.ref)
    return view


def _usable(db: Session, symbols: list[str]) -> list[str]:
    """Investable diversifiers that have prices in the database."""
    if not symbols:
        return []
    insts = {
        i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))
    }
    ok = [s for s in symbols if s in insts and insts[s].investable]
    series = load_closes(db, ok)
    return [s for s in ok if s in series]


def _optimize_once(  # noqa: PLR0912, PLR0915 - one orchestration pass, sections commented
    db: Session,
    *,
    user_id: uuid.UUID,
    portfolio_id: uuid.UUID,
    version: int,
    holdings: list[dict[str, Any]],
    body: OptimizeIn,
    now: datetime,
    profile: str | None = None,
) -> OptimizationView:
    policy = load_policy("risk_limits")
    profile_class, assumed = profile_for(db, user_id, policy)
    if profile is not None:
        if profile not in policy.data["profiles"]:
            raise _bad(f"Unknown risk level: {profile}.")
        profile_class, assumed = profile, False
    prof = policy.data["profiles"][profile_class]
    view = OptimizationView(
        available=False,
        portfolio_id=str(portfolio_id),
        version=version,
        goal=body.goal,
        profile_label=str(prof["label"]),
        profile_assumed=assumed,
    )
    current = {h["symbol"]: float(h["weight"]) for h in holdings}

    # 1. Candidates: the holdings and what the investor added. Cash only when held or added.
    wanted = list(dict.fromkeys([*current, *body.add]))
    insts = {
        i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(wanted)))
    }
    unknown = [s for s in wanted if s not in insts or not insts[s].investable]
    if unknown:
        raise _bad(f"These can't be held in a portfolio: {', '.join(unknown)}.")
    for name, syms in (("exclude", body.exclude), ("keep", body.keep)):
        stray = [s for s in syms if s not in wanted]
        if stray:
            raise _bad(
                f"Can only {name} investments that are being considered: {', '.join(stray)}."
            )
    if set(body.exclude) & set(body.keep):
        raise _bad("An investment cannot be both excluded and kept.")
    if len(wanted) > MAX_CANDIDATES:
        raise _bad(f"At most {MAX_CANDIDATES} investments can be considered at once.")

    years = LOOKBACK_YEARS[body.lookback]
    data, missing, reason = load_returns(db, wanted, insts, years)
    dropped = [s for s in missing if s in body.add or (s == CASH and s not in current)]
    if missing and len(dropped) == len(missing):  # only optional candidates lack data: drop them
        for s in dropped:
            view.skipped.append(SkippedOut(symbol=s, reason="No price history yet."))
        wanted = [s for s in wanted if s not in dropped]
        data, missing, reason = load_returns(db, wanted, insts, years)
    if data is None:
        view.unavailable_reason = reason or (
            "Price data is not available yet for: " + ", ".join(missing) + "."
        )
        return view

    names = data.names
    w0 = np.array([current.get(s, 0.0) for s in names])
    est_view, mu, cov, rf, prior_parts = _estimates(db, data, names, insts)
    start, end = data.dates[0], data.dates[-1]
    window = f"{start:%Y-%m-%d} to {end:%Y-%m-%d}"
    view.start, view.end, view.observations = start, end, len(data.dates) - 1
    view.estimates = est_view
    # Estimator notes are technical; they stay in view.estimates (technical team only).

    basis_check = assess(
        OutputKind.RETURN_OPTIMIZATION,
        [BasisInput(asset=s, basis=data.bases[s], weight=None) for s in names],
    )
    view.warnings = list(basis_check.warnings)
    return_ok = basis_check.allowed
    basis = PriceBasis.SPLIT_DIVIDEND if return_ok else PriceBasis.SPLIT_ONLY

    # 2. Constraints
    cons = _Constraints(names)
    view.notes.extend(
        _policy_constraints(
            cons,
            insts,
            prof,
            set(policy.data["broad_market_funds"]),
            trackers_from_policy(policy.data),
            cash_floor=CASH not in body.exclude,
        )
    )
    for s in body.exclude:
        cons.excluded.add(s)
        cons.sources[f"exclude:{s}"] = "you"
    for s in body.keep:
        cons.locked[s] = current.get(s, 0.0)
        cons.sources[f"lock:{s}"] = "you"
    cons.max_holdings = body.max_holdings
    cons.min_position = body.min_position
    if body.max_holdings:
        cons.sources["holdings_max"] = "you"
    if body.min_position:
        cons.sources["min_position"] = "you"
    cons.max_turnover = body.max_turnover
    # The profile's volatility cap must also hold on realised past returns (what the risk check
    # measures), with a 0.5% margin for its rounding and window alignment (ADR-033).
    cons.realised_cov = riskless_aware_sample_cov(data.r, names, data.periods) / VOL_CAP_MARGIN**2
    view.constraints = cons.listing()

    # 3. Stage A: which investments to hold (only when the structure is constrained)
    support: set[str] | None = None
    goal_for_ref = body.goal if return_ok else "safer"
    if body.max_holdings or body.min_position:
        fs_ref = cons.feasible(
            cov, w0=w0, vol_cap=goal_for_ref == "fit", growth=goal_for_ref != "safer"
        )
        ref = _solve_goal(
            goal_for_ref,
            mu,
            cov,
            fs_ref if goal_for_ref == "fit" else cons.with_minimal_cash(fs_ref),
            rf,
            profile_class,
            policy,
        )
        pref = (
            {s: float(x) for s, x in zip(names, ref.weights, strict=True)}
            if ref.weights is not None
            else {}
        )
        support, view.stage_a, conflict = _stage_a(cons, pref)
        if conflict is not None:
            view.conflict = conflict
            view.available = True
            view.alternatives = [
                _current_alt(names, insts, w0, mu, cov, rf, end, window, basis, return_ok)
            ]
            return view

    # 4. Stage B: alternatives on the same feasible set
    fs_plain = cons.feasible(cov, w0=w0, vol_cap=False, support=support)
    fs_fit = cons.feasible(cov, w0=w0, vol_cap=True, support=support, growth=True)
    fs_growth = cons.with_minimal_cash(
        cons.feasible(cov, w0=w0, vol_cap=False, support=support, growth=True)
    )
    sols: dict[str, op.Solution] = {}
    # Frontier portfolios hold the least cash the limits allow; "fit" chooses its own cash share
    # from the profile's risk aversion (the capital-allocation decision, FINANCIAL_MODELS §4).
    fs_risky = cons.with_minimal_cash(fs_plain)
    sols["safer"] = op.min_variance(mu, cov, fs_risky, rf)
    if return_ok:
        sols["fit"] = _solve_goal("fit", mu, cov, fs_fit, rf, profile_class, policy)
        sols["efficient"] = op.max_sharpe(mu, cov, fs_growth, rf)
    sols["equal"] = op.equal_weight(mu, cov, fs_risky, rf)
    sols["even_risk"] = op.risk_parity(mu, cov, fs_risky, rf)

    if cons.growth_floor is not None and cons.growth_floor.lo:
        view.notes.append(
            f"The lowest-risk option does not apply your profile's {cons.growth_floor.lo:.0%} "
            "minimum in growth investments: it gives up expected growth for smaller swings."
        )
    if return_ok:
        est_view.sensitivity = _sensitivity(
            prior_parts, mu, cov, fs_fit, rf, profile_class, policy, names
        )
    recommended = body.goal if body.goal in sols else "safer"
    if body.goal != recommended:
        view.notes.append(
            basis_check.refusal_reason or "Return-based goals are unavailable for this mix."
        )
    view.alternatives.append(
        _current_alt(names, insts, w0, mu, cov, rf, end, window, basis, return_ok)
    )
    for key in ("fit", "safer", "efficient", "equal", "even_risk"):
        if key not in sols:
            title, text = GOALS[key]
            na = Metric.unavailable(Unit.RATIO, basis_check.refusal_reason or "Unavailable.")
            view.alternatives.append(
                AlternativeOut(
                    key=key,
                    title=title,
                    text=text,
                    status="UNAVAILABLE",
                    reason=basis_check.refusal_reason,
                    expected_return=na,
                    volatility=na,
                    sharpe=Metric.unavailable(
                        Unit.UNITLESS, basis_check.refusal_reason or "Unavailable."
                    ),
                    weights=[],
                    turnover=None,
                    recommended=False,
                )
            )
            continue
        view.alternatives.append(
            _alt(
                key, sols[key], names, insts, w0, end, window, basis, return_ok, recommended == key
            )
        )
        d = sols[key].diagnostics
        if d is not None:
            view.solvers.append(
                SolverOut(
                    key=key,
                    problem=sols[key].problem,
                    status=d.status,
                    solver=d.solver,
                    solve_time_ms=d.solve_time_ms,
                    iterations=d.iterations,
                    objective=d.objective,
                    condition_number=d.condition_number,
                    active=[
                        ActiveOut(id=a.id, label=a.label, shadow_price=a.shadow_price)
                        for a in d.active
                    ],
                )
            )
    view.recommended = recommended if sols[recommended].status == "OPTIMAL" else None

    # 5. Frontier, CML and the share of the tangency portfolio for this profile (lab view)
    if return_ok:
        pts = op.frontier(mu, cov, fs_risky, points=20, rf=rf)
        view.frontier = [
            PointOut(volatility=p.volatility, expected_return=p.expected_return) for p in pts
        ]
        cml = op.capital_market_line(sols["efficient"], rf)
        if cml is not None:
            (v0, r0), (v1, r1) = cml.segment()
            view.cml = CmlOut(
                rf=rf,
                slope=cml.slope,
                start=PointOut(volatility=v0, expected_return=r0),
                end=PointOut(volatility=v1, expected_return=r1),
                tangency=PointOut(volatility=cml.tangency_vol, expected_return=cml.tangency_return),
                leverage=False,
            )
            view.tangency_share = op.two_fund_split(
                sols["efficient"], rf, _risk_aversion(policy, profile_class)
            )

    # 6. Infeasible goal: explain with the CSP's conflict analysis
    chosen = sols[recommended]
    if chosen.status == "INFEASIBLE":
        view.conflict = _explain(
            cons, chosen.reason or op.CONFLICT, w0, growth=recommended != "safer"
        )

    # 7. Risk check of the suggestion
    if chosen.status == "OPTIMAL" and chosen.weights is not None:
        mix = round_weights(names, chosen.weights)
        rows = [{"symbol": s, "weight": w} for s, w in mix.items()]
        a = portfolio_analytics(db, rows, lookback=body.lookback)
        view.risk = diagnose(
            db, rows, a, user_id=user_id, now=now, persist=False, profile=profile_class
        )

    view.available = True
    return view


def returns_with_gaps(prices: np.ndarray) -> np.ndarray:
    """Simple returns on a calendar that may start before the series does.

    A crypto-only window follows the 7-day calendar, so when it opens on a weekend the
    benchmark has no close yet and forward-filling cannot help. Steps without a price at
    either end are NaN (left out by the caller) instead of failing the whole request.
    """
    p = np.asarray(prices, dtype=np.float64)
    out = np.full(max(p.shape[0] - 1, 0), np.nan)
    has = np.isfinite(p) & (p > 0)
    step = has[1:] & has[:-1]
    out[step] = p[1:][step] / p[:-1][step] - 1.0
    return out


def _estimates(  # noqa: PLR0915 - one estimation pass, sections commented
    db: Session, data: _Returns, names: list[str], insts: dict[str, Instrument]
) -> tuple[EstimatesOut, np.ndarray, np.ndarray, float, dict[str, Any]]:
    """Ledoit-Wolf covariance and class-prior expected returns (docs/FINANCIAL_MODELS.md §3.4)."""
    spec_doc = load_policy("estimation")
    sd = spec_doc.data
    spec = PriorSpec(
        equity_risk_premium=float(sd["equity_risk_premium"]),
        commodity_premium=float(sd["commodity_premium"]),
        crypto_premium=float(sd["crypto_premium"]),
        tau={k: float(v) for k, v in sd["tau"].items()},
        tau_default=float(sd["tau_default"]),
    )
    end = data.dates[-1]
    max_age = int(sd["max_yield_age_days"])
    rf_window = float(np.mean(data.rf) * data.periods)
    notes: list[str] = []

    def fresh_rate(series: str) -> tuple[date, float] | None:
        got = latest_rate(db, series, end)
        if got is None or (end - got[0]).days > max_age:
            return None
        return got[0], got[1] / 100.0

    now_rf = fresh_rate("DGS3MO")
    if now_rf is not None:
        rf = now_rf[1]
        rf_source = f"3-month Treasury yield (FRED DGS3MO) on {now_rf[0]:%Y-%m-%d}"
    else:
        rf = rf_window
        rf_source = "Average 3-month Treasury yield over the window (no recent observation)"
        notes.append("No recent 3-month Treasury yield; the window average is used for cash.")
    cash_i = [i for i, s in enumerate(names) if s == CASH]
    risky = [i for i, s in enumerate(names) if s != CASH]
    base: Estimates = estimate(
        data.r, periods=data.periods, mean_method="historical", riskless=cash_i, risk_free=rf
    )
    mu = base.mu.copy()
    hist = base.mu.copy()
    years = base.observations / data.periods
    lines: list[PriorOut] = []
    parts: dict[str, Any] = {"risky": risky, "hist": hist, "prior": None, "tau": None}
    if risky:
        rsk = [names[i] for i in risky]
        classes = [insts[s].asset_class for s in rsk]
        proxy = str(sd["market_proxy"])
        betas: list[float | None] = [None] * len(rsk)
        mkt = load_closes(db, [proxy]).get(proxy)
        if mkt is not None:
            closes = mkt.closes.reindex(pd.Index(data.dates)).ffill()
            m_r = returns_with_gaps(closes.to_numpy())
            ok = np.isfinite(m_r)
            if int(ok.sum()) >= MIN_OBSERVATIONS:
                b = capm_betas(data.r[ok][:, risky], m_r[ok])
                betas = [float(x) for x in b]
        if betas and betas[0] is None:
            notes.append(f"No {proxy} history for this window; equity betas are assumed to be 1.")
        yields: dict[str, float | None] = {}
        for s in rsk:
            series = sd["bond_yield_series"].get(s)
            got = fresh_rate(str(series)) if series else None
            yields[s] = got[1] if got else None
        prior, how = class_prior(rsk, classes, betas, rf, yields, spec)
        sd_r = np.sqrt(np.diag(base.cov))[risky]
        tau = tau_for(classes, spec)
        post, w_hist = bayes_blend(hist[risky], prior, sd_r, years, tau)
        mu[risky] = post
        parts.update(prior=prior, tau=tau, sd=sd_r, years=years)
        for k, s in enumerate(rsk):
            lines.append(
                PriorOut(
                    symbol=s,
                    asset_class=classes[k],
                    method=how[k][0],
                    prior=float(prior[k]),
                    historical=float(hist[risky][k]),
                    posterior=float(post[k]),
                    history_weight=float(w_hist[k]),
                    beta=betas[k],
                    source=how[k][1],
                )
            )
    if cash_i:
        mu[cash_i] = rf
    out = EstimatesOut(
        mean_method=str(sd["mean_method"]),
        cov_method=base.cov_method,
        shrinkage_mean=None,
        shrinkage_cov=base.shrinkage_cov,
        clipped_eigenvalues=base.clipped_eigenvalues,
        observations=base.observations,
        periods_per_year=data.periods,
        risk_free=rf,
        notes=[*base.notes, *notes, f"Expected-return assumptions: {spec_doc.ref}."],
        risk_free_source=rf_source,
        priors=lines,
    )
    return out, mu, base.cov, rf, parts


def _sensitivity(  # noqa: PLR0917
    parts: dict[str, Any],
    mu: np.ndarray,
    cov: np.ndarray,
    fs: op.FeasibleSet,
    rf: float,
    profile_class: str,
    policy: Any,
    names: list[str],
) -> list[SensitivityOut]:
    """The "best fit" mix under other return assumptions: how much the answer depends on them."""
    if parts.get("prior") is None:
        return []
    risky = parts["risky"]
    cases: list[tuple[str, str, np.ndarray]] = [("blend", "Used: assumption + history", mu)]
    for key, label, scale in (
        ("prior", "Assumptions only", None),
        ("tight", "Trust history half as much", 0.5),
        ("loose", "Trust history twice as much", 2.0),
        ("history", "Past averages only", 0.0),
    ):
        m = mu.copy()
        if scale is None:
            m[risky] = parts["prior"]
        elif scale == 0.0:
            m[risky] = parts["hist"][risky]
        else:
            # Trusting history k times as much = prior variance k times larger.
            m[risky], _ = bayes_blend(
                parts["hist"][risky],
                parts["prior"],
                parts["sd"],
                parts["years"],
                parts["tau"] * np.sqrt(scale),
            )
        cases.append((key, label, m))
    out = []
    for key, label, m in cases:
        sol = _solve_goal("fit", m, cov, fs, rf, profile_class, policy)
        if sol.status != "OPTIMAL" or sol.weights is None:
            out.append(
                SensitivityOut(
                    key=key,
                    label=label,
                    status=sol.status,
                    expected_return=None,
                    volatility=None,
                    weights={},
                )
            )
            continue
        w = sol.weights
        out.append(
            SensitivityOut(
                key=key,
                label=label,
                status=sol.status,
                # Expected return under the assumptions actually used, for comparability.
                expected_return=float(mu @ w),
                volatility=float(np.sqrt(max(float(w @ cov @ w), 0.0))),
                weights=round_weights(names, w),
            )
        )
    return out


def _risk_aversion(policy: Any, profile_class: str) -> float:
    return float(policy.data["profiles"][profile_class].get("risk_aversion", 4.0))


def _solve_goal(  # noqa: PLR0917
    goal: str,
    mu: np.ndarray,
    cov: np.ndarray,
    fs: op.FeasibleSet,
    rf: float,
    profile_class: str,
    policy: Any,
) -> op.Solution:
    if goal == "fit":
        return op.utility(mu, cov, fs, _risk_aversion(policy, profile_class), rf)
    if goal == "efficient":
        return op.max_sharpe(mu, cov, fs, rf)
    return op.min_variance(mu, cov, fs, rf)


def _stage_a(
    cons: _Constraints, pref: dict[str, float]
) -> tuple[set[str] | None, StageAOut, ConflictOut | None]:
    """Allocation CSP with costs that prefer the continuous optimiser's favourites (A8)."""
    budget = SearchOptions(max_nodes=20_000, max_ms=3_000.0, trace_limit=0)
    for grid in (0.05, 0.01):
        spec = cons.spec(grid)
        csp = build_csp(spec)
        csp.costs = {
            a: {0: round(pref.get(a, 0.0), 6)} for a in spec.assets if pref.get(a, 0.0) > 0
        }
        res = solve(csp, "A8", budget)
        counters = {k: float(v) for k, v in vars(res.counters).items()}
        if res.solution is not None:
            held = {a for a, v in res.solution.items() if v != 0}
            msg = f"Chose {len(held)} investment(s) on a {grid:.0%} grid"
            msg += "" if res.optimal else " (best found within the search budget)"
            return (
                held,
                StageAOut(
                    algorithm="A8",
                    status="FEASIBLE",
                    message=msg + ".",
                    grid=grid,
                    counters=counters,
                    support=sorted(held),
                    optimal=res.optimal,
                ),
                None,
            )
        alloc = solve_allocation(spec, "A5", budget)
        if alloc.status == "INFEASIBLE":
            stage = StageAOut(
                algorithm="A5",
                status="INFEASIBLE",
                message=alloc.message,
                grid=grid,
                counters=counters,
                support=[],
                optimal=None,
            )
            return (
                None,
                stage,
                _conflict_out(cons, alloc.message, alloc.quick, alloc.conflict, alloc.relaxations),
            )
        if alloc.status == "BUDGET_EXHAUSTED":
            break
    stage = StageAOut(
        algorithm="A8",
        status="BUDGET_EXHAUSTED",
        grid=0.01,
        counters={},
        support=[],
        optimal=None,
        message="Could not settle which investments to hold within the search budget; "
        "the limits on the number and size of holdings were not applied.",
    )
    return None, stage, None


def _conflict_out(
    cons: _Constraints, message: str, quick: list[str], conflict: list[Any], relax: list[Any]
) -> ConflictOut:
    return ConflictOut(
        message=message,
        quick=quick,
        conflict=[
            ConstraintOut(id=c.id, label=c.label, source=cons.sources.get(c.id, "you"))
            for c in conflict
        ],
        relaxations=[
            RelaxationOut(
                constraint_id=r.constraint_id,
                text=r.text,
                sufficient=r.sufficient,
                source=cons.sources.get(r.constraint_id, "you"),
            )
            for r in relax
        ],
    )


def _explain(
    cons: _Constraints, reason: str, w0: np.ndarray | None = None, *, growth: bool = True
) -> ConflictOut:
    spec = cons.spec()
    ucs = user_constraints(spec)
    conflict, _ = quickxplain(spec, ucs)
    if not conflict:
        # The CSP sees the direct limits only; the growth minimum and look-through limits are
        # CVXPY constraints, so a conflict among them is explained here instead.
        cvx = _explain_cvx(cons, w0, growth=growth)
        if cvx is not None:
            return cvx
        # The linear limits agree; the volatility ceiling or turnover is what fails.
        return ConflictOut(message=reason, quick=[], conflict=[], relaxations=[])
    relax = relaxations(spec, ucs, conflict)
    labels = "; ".join(c.label for c in conflict)
    return _conflict_out(
        cons, f"These limits cannot all hold together: {labels}.", [], conflict, relax
    )


def _explain_cvx(cons: _Constraints, w0: np.ndarray | None, *, growth: bool) -> ConflictOut | None:
    """Deletion filter (Junker 2004's minimal-conflict idea) over the optimiser's linear group
    limits: the growth minimum, look-through limits and class/sector groups. Per-asset bounds,
    locks, exclusions and the budget stay fixed. Returns None when those limits are compatible."""
    n = len(cons.names)
    zero = np.zeros((n, n))
    full = cons.feasible(
        zero, w0=w0 if w0 is not None else np.zeros(n), vol_cap=False, growth=growth
    )
    ones = np.ones(n)

    def ok(keep: set[str]) -> bool:
        fs = replace(full, groups=tuple(g for g in full.groups if g.id in keep))
        return op.max_return(ones, fs) is not None

    ids = [g.id for g in full.groups]
    if not ids or ok(set(ids)):
        return None
    if not ok(set()):
        return None  # bounds, locks or turnover alone fail; the CSP explanation covers those
    needed = set(ids)
    for gid in ids:  # drop each limit the conflict survives without
        if ok(needed - {gid}):
            continue
        needed.discard(gid)
    floor_id = cons.growth_floor.id if cons.growth_floor is not None else None

    def label(g: op.GroupBound) -> str:
        bits = [g.label]
        if g.lo:
            bits.append(f"at least {g.lo:.0%}")
        if g.hi is not None:
            bits.append(f"at most {g.hi:.0%}")
        return " ".join(bits)

    def share(g: op.GroupBound) -> np.ndarray:
        v = np.zeros(n)
        for k, i in enumerate(g.members):
            v[i] += g.coef[k] if g.coef is not None else 1.0
        return v

    labels = {g.id: label(g) for g in full.groups}
    members = [g for g in full.groups if g.id in needed]
    relax: list[RelaxationOut] = []
    for g in members:
        rest = set(ids) - {g.id}
        others = replace(full, groups=tuple(x for x in full.groups if x.id in rest))
        if g.lo:  # a minimum: the most the other limits allow
            most = op.max_return(share(g), others)
            name = "growth minimum" if g.id == floor_id else f"minimum for {g.label}"
            text = (
                f"Lower the {name} to {most:.0%}, the most the other limits allow"
                if most is not None and np.isfinite(most)
                else f"Lower the {name}"
            )
        else:  # a maximum: the least the other limits need
            least = op.max_return(-share(g), others)
            text = (
                f"Raise the limit on {g.label} to {-least:.0%}, the least the other limits need"
                if least is not None and np.isfinite(least)
                else f"Raise or remove the limit on {g.label}"
            )
        relax.append(
            RelaxationOut(
                constraint_id=g.id,
                text=text,
                sufficient=ok(rest),
                source=cons.sources.get(g.id, "profile"),
            )
        )
    return ConflictOut(
        message=(
            f"{labels[members[0].id]} cannot be met within the limits on single investments."
            if len(members) == 1
            else "These limits cannot all hold together: "
            + "; ".join(labels[g.id] for g in members)
            + "."
        ),
        quick=[],
        conflict=[
            ConstraintOut(id=g.id, label=labels[g.id], source=cons.sources.get(g.id, "profile"))
            for g in members
        ],
        relaxations=relax,
    )


def _rows(
    names: list[str], insts: dict[str, Instrument], w: np.ndarray, w0: np.ndarray
) -> list[WeightRow]:
    mix = round_weights(names, w)
    out = []
    for i, s in enumerate(names):
        x = mix.get(s, 0.0)
        if x == 0 and w0[i] == 0:
            continue
        out.append(
            WeightRow(
                symbol=s,
                name=insts[s].name,
                type=insts[s].type,
                asset_class=insts[s].asset_class,
                sector=insts[s].sector,
                weight=x,
                current=float(w0[i]),
                change=x - float(w0[i]),
            )
        )
    out.sort(key=lambda r: -r.weight)
    return out


def _alt(  # noqa: PLR0917
    key: str,
    sol: op.Solution,
    names: list[str],
    insts: dict[str, Instrument],
    w0: np.ndarray,
    end: date,
    window: str,
    basis: PriceBasis,
    return_ok: bool,
    recommended: bool,
) -> AlternativeOut:
    title, text = GOALS[key]
    if key in {"equal", "even_risk"} and sol.extra.get("projection_distance", 0.0) > 1e-3:
        text = text.rstrip(".") + ", adjusted to fit your limits."
    if sol.status != "OPTIMAL" or sol.weights is None:
        reason = sol.reason or "No solution."
        na = Metric.unavailable(Unit.RATIO, reason)
        return AlternativeOut(
            key=key,
            title=title,
            text=text,
            status=sol.status,
            reason=reason,
            expected_return=na,
            volatility=na,
            sharpe=Metric.unavailable(Unit.UNITLESS, reason),
            weights=[],
            turnover=None,
            recommended=False,
        )
    method = f"estimate ({sol.problem})"
    no_ret = "Return estimates are not shown for this mix of price series."
    return AlternativeOut(
        key=key,
        title=title,
        text=text,
        status="OPTIMAL",
        reason=None,
        expected_return=_metric(
            sol.expected_return if return_ok else None,
            Unit.RATIO,
            method,
            end,
            window,
            basis,
            no_ret,
        ),
        volatility=_metric(sol.volatility, Unit.RATIO, method, end, window, basis),
        sharpe=_metric(
            sol.sharpe if return_ok else None, Unit.UNITLESS, method, end, window, basis, no_ret
        ),
        weights=_rows(names, insts, sol.weights, w0),
        turnover=float(np.abs(sol.weights - w0).sum() / 2),
        recommended=recommended,
    )


def _current_alt(  # noqa: PLR0917
    names: list[str],
    insts: dict[str, Instrument],
    w0: np.ndarray,
    mu: np.ndarray,
    cov: np.ndarray,
    rf: float,
    end: date,
    window: str,
    basis: PriceBasis,
    return_ok: bool,
) -> AlternativeOut:
    ret = float(mu @ w0)
    vol = float(np.sqrt(max(float(w0 @ cov @ w0), 0.0)))
    sol = op.Solution(
        "current",
        GOALS["current"][0],
        "OPTIMAL",
        w0,
        ret,
        vol,
        (ret - rf) / vol if vol > 1e-12 else None,
        None,
    )
    alt = _alt("current", sol, names, insts, w0, end, window, basis, return_ok, False)
    alt.turnover = 0.0
    return alt


def _record(  # noqa: PLR0917
    db: Session,
    user_id: uuid.UUID,
    now: datetime,
    view: OptimizationView,
    body: OptimizeIn,
    policy_ref: Any,
) -> str:
    rec = next((a for a in view.alternatives if a.recommended), None)
    payload = {
        "engine": ENGINE_VERSION,
        "portfolio_id": view.portfolio_id,
        "version": view.version,
        "request": body.model_dump(),
        "window": [str(view.start), str(view.end)],
        "observations": view.observations,
        "estimates": view.estimates.model_dump() if view.estimates else None,
        "policy": policy_ref,
        "profile": view.profile_label,
        "constraints": [c.id for c in view.constraints],
        "recommended": rec.key if rec else None,
        "weights": {w.symbol: w.weight for w in rec.weights} if rec else None,
        "conflict": [c.id for c in view.conflict.conflict] if view.conflict else None,
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    payload["input_digest"] = digest
    record = append_record(db, DecisionRecordType.RECOMMENDATION, payload, user_id=user_id, now=now)
    return str(record.id)
