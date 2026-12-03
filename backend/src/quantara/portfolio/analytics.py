"""Portfolio analytics: aligned history -> pure engine -> wrapped, explained results.

Method (stated to users as assumptions):
- holdings are evaluated at their target weights, rebalanced daily (the standard estimation
  convention; real portfolios drift between rebalances);
- dates are the sessions every holding traded (crypto is sampled on exchange-session dates when
  combined with exchange-traded assets; crypto-only portfolios use calendar days);
- cash earns the 3-month Treasury yield (FRED DGS3MO), applied per period;
- the risk-free rate for Sharpe/Sortino is the same DGS3MO series.
If any holding lacks data for the window, portfolio-level figures are unavailable (never
computed on a silently re-weighted subset).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.analytics import metrics as am
from quantara.core.basis import BasisInput, OutputKind, assess
from quantara.core.types import (
    Freshness,
    Metric,
    MetricWarning,
    PriceBasis,
    ReturnClass,
    Source,
    Unit,
)
from quantara.data.freshness import CRYPTO_TYPES
from quantara.data.models import Instrument
from quantara.data.series import load_closes, load_risk_free
from quantara.universe.catalog import BENCHMARK_SYMBOL
from quantara.universe.market import ASSET_CLASS_LABEL

Lookback = Literal["1Y", "3Y", "5Y"]
LOOKBACK_YEARS = {"1Y": 1, "3Y": 3, "5Y": 5}
MIN_OBSERVATIONS = 120  # Quantara policy assumption: ~6 months of shared history to show risk
CASH = "CASH"


class HoldingAnalytics(BaseModel):
    symbol: str
    name: str
    asset_class: str
    asset_class_label: str
    sector: str | None
    weight: float
    has_data: bool
    period_return: Metric
    volatility: Metric
    risk_share: Metric


class Exposure(BaseModel):
    key: str
    label: str
    weight: float


class GrowthPoint(BaseModel):
    date: date
    value: float


class PortfolioAnalytics(BaseModel):
    lookback: str
    start: date | None
    end: date | None
    observations: int
    min_observations: int = MIN_OBSERVATIONS
    available: bool
    unavailable_reason: str | None
    missing_data: list[str]
    return_class: ReturnClass | None
    price_only_assets: list[str]
    warnings: list[MetricWarning]
    period_return: Metric
    annual_return: Metric
    volatility: Metric
    sharpe: Metric
    sortino: Metric
    max_drawdown: Metric
    var_95: Metric
    cvar_95: Metric
    beta: Metric
    concentration_hhi: Metric
    effective_holdings: Metric
    diversification_ratio: Metric
    holdings: list[HoldingAnalytics]
    by_asset_class: list[Exposure]
    by_sector: list[Exposure]
    correlation_symbols: list[str]
    correlation: list[list[float]]
    growth: list[GrowthPoint]
    growth_base: float
    assumptions: list[str]


ASSUMPTIONS = [
    "Results use past prices; they describe history, not what will happen next.",
    "Weights are assumed to be kept at their targets every day.",
    "Cash is assumed to earn the 3-month US Treasury rate.",
]


def _exposures(items: list[tuple[str, str, float]]) -> list[Exposure]:
    agg: dict[str, tuple[str, float]] = {}
    for key, label, w in items:
        prev = agg.get(key, (label, 0.0))
        agg[key] = (label, prev[1] + w)
    return sorted(
        (Exposure(key=k, label=lbl, weight=w) for k, (lbl, w) in agg.items()),
        key=lambda e: -e.weight,
    )


def _na(unit: Unit, reason: str) -> Metric:
    return Metric.unavailable(unit, reason)


def portfolio_analytics(  # noqa: PLR0912, PLR0915 (one orchestration pass, sections commented)
    db: Session,
    holdings: list[dict[str, Any]],
    *,
    lookback: Lookback = "1Y",
    notional: float | None = None,
) -> PortfolioAnalytics:
    weights = {h["symbol"]: float(h["weight"]) for h in holdings}
    symbols = list(weights)
    insts = {
        i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))
    }
    by_class = _exposures(
        [
            (
                insts[s].asset_class,
                ASSET_CLASS_LABEL.get(insts[s].asset_class, insts[s].asset_class),
                w,
            )
            for s, w in weights.items()
            if s in insts
        ]
    )
    by_sector = _exposures(
        [
            (insts[s].sector or "other", insts[s].sector or "Not a single sector", w)
            for s, w in weights.items()
            if s in insts and insts[s].asset_class in {"equity", "real_estate"}
        ]
    )
    priced = [s for s in symbols if s != CASH]
    series = load_closes(db, [*priced, BENCHMARK_SYMBOL])
    rf_pct = load_risk_free(db)
    missing = [s for s in priced if s not in series]
    if CASH in weights and rf_pct.empty:
        missing.append(CASH)

    crypto_only = bool(priced) and all(insts[s].type in CRYPTO_TYPES for s in priced if s in insts)
    periods = am.CALENDAR_DAYS if crypto_only else am.TRADING_DAYS

    frame = pd.DataFrame()
    if not missing and priced:
        cols = {s: series[s].closes for s in priced}
        frame = pd.concat(cols, axis=1, join="inner").sort_index()
        if frame.empty:
            missing = priced
    elif not priced:  # all cash
        frame = pd.DataFrame(index=pd.Index(rf_pct.index))

    reason: str | None = None
    shared = 0
    if missing:
        reason = "Price data is not available yet for: " + ", ".join(missing) + "."
    if not missing and not frame.empty:
        end = frame.index[-1]
        start_target = (pd.Timestamp(end) - pd.DateOffset(years=LOOKBACK_YEARS[lookback])).date()
        before = frame.index[frame.index <= start_target]
        start = before[-1] if len(before) else frame.index[0]
        frame = frame.loc[frame.index >= start]
        shared = max(len(frame) - 1, 0)
        if shared < MIN_OBSERVATIONS:
            reason = (
                f"These investments share only {shared} days of price history; "
                f"at least {MIN_OBSERVATIONS} are needed."
            )

    # Basis policy (ADR-031): risk figures accept any basis with a warning; performance figures
    # are labelled with the effective return class.
    basis_inputs = [
        BasisInput(asset=s, basis=series[s].basis, weight=weights[s]) for s in priced if s in series
    ]
    if CASH in weights:
        basis_inputs.append(
            BasisInput(asset=CASH, basis=PriceBasis.SPLIT_DIVIDEND, weight=weights[CASH])
        )
    perf_assessment = assess(OutputKind.MEAN_DESCRIPTIVE, basis_inputs) if basis_inputs else None

    w_all = np.array(list(weights.values()))

    def weights_metric(kind: str) -> Metric:
        """Concentration depends on weights only, so it is available without price history."""
        value = am.herfindahl(w_all) if kind == "hhi" else am.effective_number(w_all)
        method = "Herfindahl index of weights" if kind == "hhi" else "effective number (1/HHI)"
        return Metric(
            value=value,
            unit=Unit.UNITLESS,
            as_of=datetime.now(UTC).date(),
            freshness=Freshness.END_OF_DAY,
            source=Source(method=method),
        )

    holdings_out: list[HoldingAnalytics] = []
    if reason is not None or frame.empty:
        reason = reason or "No price history is available."
        for s, w in weights.items():
            inst = insts.get(s)
            holdings_out.append(
                HoldingAnalytics(
                    symbol=s,
                    name=inst.name if inst else s,
                    asset_class=inst.asset_class if inst else "unknown",
                    asset_class_label=ASSET_CLASS_LABEL.get(inst.asset_class, "") if inst else "",
                    sector=inst.sector if inst else None,
                    weight=w,
                    has_data=s in series or (s == CASH and not rf_pct.empty),
                    period_return=_na(Unit.RATIO, reason),
                    volatility=_na(Unit.RATIO, reason),
                    risk_share=_na(Unit.RATIO, reason),
                )
            )
        na_r, na_u = _na(Unit.RATIO, reason), _na(Unit.UNITLESS, reason)
        return PortfolioAnalytics(
            lookback=lookback,
            start=None,
            end=None,
            observations=shared,
            available=False,
            unavailable_reason=reason,
            missing_data=missing,
            return_class=perf_assessment.effective_class if perf_assessment else None,
            price_only_assets=list(perf_assessment.price_only_assets) if perf_assessment else [],
            warnings=list(perf_assessment.warnings) if perf_assessment else [],
            period_return=na_r,
            annual_return=na_r,
            volatility=na_r,
            sharpe=na_u,
            sortino=na_u,
            max_drawdown=na_r,
            var_95=na_r,
            cvar_95=na_r,
            beta=na_u,
            concentration_hhi=weights_metric("hhi"),
            effective_holdings=weights_metric("effective_n"),
            diversification_ratio=na_u,
            holdings=holdings_out,
            by_asset_class=by_class,
            by_sector=by_sector,
            correlation_symbols=[],
            correlation=[],
            growth=[],
            growth_base=notional or 100.0,
            assumptions=ASSUMPTIONS,
        )

    dates = list(frame.index)
    # Risk-free per period, using the latest published yield on or before each date.
    rf_on_dates = rf_pct.reindex(sorted(set(rf_pct.index) | set(dates))).ffill().reindex(dates)
    rf_per_period = (rf_on_dates / 100.0 / periods).to_numpy()[1:]
    rf_ok = bool(np.all(np.isfinite(rf_per_period)))

    asset_returns: dict[str, np.ndarray] = {}
    for s in priced:
        asset_returns[s] = am.simple_returns(frame[s].to_numpy())
    if CASH in weights:
        asset_returns[CASH] = np.nan_to_num(rf_per_period)
    order = symbols
    r_matrix = np.column_stack([asset_returns[s] for s in order])
    w_vec = np.array([weights[s] for s in order])
    port_r = am.portfolio_returns(r_matrix, w_vec)
    wealth = np.concatenate([[1.0], np.cumprod(1.0 + port_r)])
    end_date, start_date = dates[-1], dates[0]
    fresh = Freshness.END_OF_DAY
    basis_for_source = (
        PriceBasis.SPLIT_ONLY
        if perf_assessment and perf_assessment.effective_class is not ReturnClass.TOTAL_RETURN
        else PriceBasis.SPLIT_DIVIDEND
    )
    perf_warnings = tuple(perf_assessment.warnings) if perf_assessment else ()
    window = f"{start_date:%Y-%m-%d} to {end_date:%Y-%m-%d}"

    def metric(value: float, unit: Unit, method: str, *, derived: bool = True) -> Metric:
        if not np.isfinite(value):
            return _na(unit, "Could not be calculated.")
        return Metric(
            value=float(value),
            unit=unit,
            as_of=end_date,
            freshness=fresh,
            source=Source(
                provider="quantara-analytics",
                basis=basis_for_source if derived else None,
                method=method,
                window=window,
            ),
            return_derived=derived,
            warnings=perf_warnings if derived else (),
        )

    def safe(unit: Unit, method: str, fn: Any, *, derived: bool = True) -> Metric:
        try:
            return metric(fn(), unit, method, derived=derived)
        except am.InsufficientDataError as exc:
            return _na(unit, str(exc))

    rf_reason = "The risk-free interest rate has not been loaded yet."
    cov = am.covariance(r_matrix, periods)
    rd = am.risk_contributions(w_vec, cov) if len(order) else None

    bench = series.get(BENCHMARK_SYMBOL)
    if crypto_only or bench is None:
        beta_m = _na(Unit.UNITLESS, "No comparable stock-market benchmark data for this mix.")
    else:
        joined = pd.concat([pd.Series(wealth, index=dates), bench.closes], axis=1, join="inner")
        beta_m = safe(
            Unit.UNITLESS,
            f"beta vs {BENCHMARK_SYMBOL} (tracking proxy)",
            lambda: am.beta(*am.simple_returns(joined.to_numpy()).T),
        )

    for i, s in enumerate(order):
        inst = insts[s]
        hr = asset_returns[s]
        holdings_out.append(
            HoldingAnalytics(
                symbol=s,
                name=inst.name,
                asset_class=inst.asset_class,
                asset_class_label=ASSET_CLASS_LABEL.get(inst.asset_class, inst.asset_class),
                sector=inst.sector,
                weight=weights[s],
                has_data=True,
                period_return=metric(float(np.prod(1 + hr) - 1), Unit.RATIO, "price change"),
                volatility=safe(
                    Unit.RATIO, "annualised volatility", lambda hr=hr: am.volatility(hr, periods)
                ),
                risk_share=metric(
                    float(rd.shares[i]), Unit.RATIO, "share of portfolio risk (Euler)"
                )
                if rd
                else _na(Unit.RATIO, "Could not be calculated."),
            )
        )
    corr = am.correlation(r_matrix) if len(order) > 1 else np.ones((1, 1))
    base = notional or 100.0
    return PortfolioAnalytics(
        lookback=lookback,
        start=start_date,
        end=end_date,
        observations=len(port_r),
        available=True,
        unavailable_reason=None,
        missing_data=[],
        return_class=perf_assessment.effective_class if perf_assessment else None,
        price_only_assets=list(perf_assessment.price_only_assets) if perf_assessment else [],
        warnings=list(perf_warnings),
        period_return=metric(float(wealth[-1] - 1), Unit.RATIO, "growth over the period"),
        annual_return=safe(
            Unit.RATIO,
            "compound annual growth (calendar days)",
            lambda: annualised_growth(float(wealth[-1]), (end_date - start_date).days),
        ),
        volatility=safe(
            Unit.RATIO, "annualised volatility", lambda: am.volatility(port_r, periods)
        ),
        sharpe=safe(
            Unit.UNITLESS,
            "Sharpe ratio (vs 3-month Treasury)",
            lambda: am.sharpe_ratio(port_r, rf_per_period, periods),
        )
        if rf_ok
        else _na(Unit.UNITLESS, rf_reason),
        sortino=safe(
            Unit.UNITLESS,
            "Sortino ratio (vs 3-month Treasury)",
            lambda: am.sortino_ratio(port_r, rf_per_period, periods),
        )
        if rf_ok
        else _na(Unit.UNITLESS, rf_reason),
        max_drawdown=safe(
            Unit.RATIO, "maximum drawdown", lambda: am.max_drawdown(wealth).max_drawdown
        ),
        var_95=safe(
            Unit.RATIO, "historical 1-day VaR 95%", lambda: am.historical_var(port_r, 0.95)
        ),
        cvar_95=safe(
            Unit.RATIO, "historical 1-day CVaR 95%", lambda: am.historical_cvar(port_r, 0.95)
        ),
        beta=beta_m,
        concentration_hhi=weights_metric("hhi"),
        effective_holdings=weights_metric("effective_n"),
        diversification_ratio=safe(
            Unit.UNITLESS, "diversification ratio", lambda: am.diversification_ratio(w_vec, cov)
        ),
        holdings=holdings_out,
        by_asset_class=by_class,
        by_sector=by_sector,
        correlation_symbols=order,
        correlation=[[float(x) for x in row] for row in corr],
        growth=[
            GrowthPoint(date=d, value=float(base * v)) for d, v in zip(dates, wealth, strict=True)
        ],
        growth_base=base,
        assumptions=ASSUMPTIONS,
    )


def annualised_growth(growth_factor: float, days: int) -> float:
    """(V_T / V_0)^(365.25 / days) - 1 over calendar days."""
    if days < 1:
        msg = "annualised growth needs a positive period"
        raise am.InsufficientDataError(msg)
    return float(growth_factor ** (365.25 / days) - 1.0)
