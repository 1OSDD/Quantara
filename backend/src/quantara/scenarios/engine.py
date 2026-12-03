"""Scenario engines (docs/FINANCIAL_MODELS.md §6). Pure: explicit inputs, results plus trace.

Scenarios are hypothetical "what-ifs", not forecasts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]
Z90 = 1.6448536269514722  # two-sided 90% band, ±1.645σ


@dataclass(frozen=True)
class ShockResult:
    """Conditional-Gaussian propagation of shocks on a subset S to every asset."""

    names: tuple[str, ...]
    expected: Array  # E[r | r_S = s] per asset over the horizon
    band: Array  # ±1.645σ of the conditional distribution per asset (0 for shocked assets)
    portfolio: float  # wᵀ E[r | s]
    portfolio_band: float  # 1.645 · sqrt(wᵀ Σ_cond w)
    contributions: Array  # w_i · E[r_i | s]
    shocked: dict[str, float]
    horizon_days: int
    trace: list[str] = field(default_factory=list)


def propagate_shock(  # noqa: PLR0917
    names: list[str],
    cov_daily: Array,
    weights: Array,
    shocks: dict[str, float],
    horizon_days: int = 21,
    mu_daily: Array | None = None,
) -> ShockResult:
    """E[r_O | r_S = s] = μ_O + Σ_OS Σ_SS⁻¹ (s − μ_S), with Σ scaled to the horizon.

    μ defaults to 0 for short horizons (documented assumption). Shocks are simple returns over
    the horizon; the Gaussian model treats them as additive (adequate for moderate shocks).
    """
    if not shocks:
        raise ValueError("at least one shock is required")
    idx = {n: i for i, n in enumerate(names)}
    unknown = [s for s in shocks if s not in idx]
    if unknown:
        raise ValueError(f"shocked assets not in the model: {unknown}")
    n = len(names)
    cov = np.asarray(cov_daily, dtype=np.float64) * horizon_days
    mu = np.zeros(n) if mu_daily is None else np.asarray(mu_daily, dtype=np.float64) * horizon_days
    s_idx = [idx[k] for k in shocks]
    o_idx = [i for i in range(n) if i not in s_idx]
    s_val = np.array([shocks[names[i]] for i in s_idx])
    css = cov[np.ix_(s_idx, s_idx)]
    trace = [
        f"Σ scaled to {horizon_days} trading days; "
        f"μ = {'0 (assumption)' if mu_daily is None else 'historical'}",
        f"Conditioning on {', '.join(f'{names[i]} = {shocks[names[i]]:+.1%}' for i in s_idx)}",
    ]
    inv = np.linalg.pinv(css)
    if np.linalg.matrix_rank(css) < len(s_idx):
        trace.append("Σ_SS is singular; the pseudo-inverse is used (shocked assets are collinear)")
    exp = np.zeros(n)
    band = np.zeros(n)
    exp[s_idx] = s_val
    cond = np.zeros((n, n))
    if o_idx:
        cos = cov[np.ix_(o_idx, s_idx)]
        beta = cos @ inv
        exp[o_idx] = mu[o_idx] + beta @ (s_val - mu[s_idx])
        c_oo = cov[np.ix_(o_idx, o_idx)] - beta @ cos.T
        c_oo = (c_oo + c_oo.T) / 2
        cond[np.ix_(o_idx, o_idx)] = c_oo
        band[o_idx] = Z90 * np.sqrt(np.clip(np.diag(c_oo), 0.0, None))
    w = np.asarray(weights, dtype=np.float64)
    contrib = w * exp
    pvar = float(w @ cond @ w)
    return ShockResult(
        names=tuple(names),
        expected=exp,
        band=band,
        portfolio=float(contrib.sum()),
        portfolio_band=Z90 * float(np.sqrt(max(pvar, 0.0))),
        contributions=contrib,
        shocked=dict(shocks),
        horizon_days=horizon_days,
        trace=trace,
    )


@dataclass(frozen=True)
class ReplayResult:
    """Realised behaviour of fixed weights over a historical window (buy-and-hold)."""

    start: date
    end: date
    path: list[tuple[date, float]]  # portfolio value, starting at 1.0
    total_return: float
    max_drawdown: float
    contributions: dict[str, float]  # w_i · asset return over the window (buy-and-hold)
    asset_returns: dict[str, float]


def replay(dates: list[date], prices: Array, names: list[str], weights: Array) -> ReplayResult:
    """Buy-and-hold replay over the given aligned price matrix (rows = dates, cols = assets)."""
    p = np.asarray(prices, dtype=np.float64)
    if p.shape[0] < 2:
        raise ValueError("a replay needs at least two dates")
    if np.any(p <= 0) or not np.all(np.isfinite(p)):
        raise ValueError("prices must be positive and finite")
    rel = p / p[0]
    w = np.asarray(weights, dtype=np.float64)
    value = rel @ w
    peak = np.maximum.accumulate(value)
    mdd = float(np.min(value / peak - 1.0))
    asset_ret = rel[-1] - 1.0
    return ReplayResult(
        start=dates[0],
        end=dates[-1],
        path=[(d, float(v)) for d, v in zip(dates, value, strict=True)],
        total_return=float(value[-1] - 1.0),
        max_drawdown=mdd,
        contributions={n: float(w[i] * asset_ret[i]) for i, n in enumerate(names)},
        asset_returns={n: float(asset_ret[i]) for i, n in enumerate(names)},
    )


@dataclass(frozen=True)
class HistoricalEpisode:
    key: str
    title: str
    text: str
    start: date
    end: date


EPISODES: tuple[HistoricalEpisode, ...] = (
    HistoricalEpisode(
        "gfc",
        "2008 financial crisis",
        "Banks failed and stock markets fell for well over a year.",
        date(2007, 10, 9),
        date(2009, 3, 9),
    ),
    HistoricalEpisode(
        "covid",
        "2020 pandemic crash",
        "Markets fell very fast in a few weeks as the pandemic spread.",
        date(2020, 2, 19),
        date(2020, 3, 23),
    ),
    HistoricalEpisode(
        "rates2022",
        "2022 interest-rate shock",
        "Rates rose quickly; stocks, bonds and crypto fell together.",
        date(2022, 1, 3),
        date(2022, 10, 12),
    ),
    HistoricalEpisode(
        "crypto2022",
        "2022 crypto winter",
        "Crypto prices fell by more than half after several large failures.",
        date(2022, 3, 28),
        date(2022, 11, 21),
    ),
)
