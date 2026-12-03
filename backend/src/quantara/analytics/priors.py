"""Asset-class-aware expected-return priors and their Bayesian blend with history. Pure; no I/O.

Replaces the equal-Sharpe shrinkage target for the optimiser (docs/FINANCIAL_MODELS.md
§3.4). The previous target gave every asset the *average past Sharpe ratio* and James-Stein then
shrank almost fully toward it, so an asset with a strong recent run and moderate volatility (gold
2023-2026) was assigned a stock-like expected return and dominated the "best fit" mix.

Prior (one line per asset class; every parameter is a Quantara policy assumption in
``knowledge/policies/estimation.yaml``):

* equity, real estate: r_f + max(beta, 0) * ERP, with beta to a market proxy (SPY) estimated on the
  same window: the single-factor (CAPM) market-implied equilibrium return.
* bond: the current Treasury yield of a matching maturity (yield-informed) when that yield is
  fresh; otherwise the equity formula (beta is near zero for bonds, so about r_f).
* commodity: r_f + commodity premium (conservative: 0 by default - no premium over cash assumed).
* crypto: r_f + crypto premium (conservative: 0 by default).

Blend (normal-normal Bayesian update, per asset): the prior has standard deviation tau_c (class
specific) and the historical mean has sampling standard error sd_i / sqrt(years), so

    mu_i = (prior_i / tau_c^2 + hist_i / se_i^2) / (1 / tau_c^2 + 1 / se_i^2).

The weight on history grows with the length of the window and shrinks with the asset's volatility.
These are estimates for comparing mixes, not forecasts.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]

GROWTH_CLASSES = frozenset({"equity", "real_estate", "crypto"})


@dataclass(frozen=True)
class PriorSpec:
    equity_risk_premium: float = 0.05
    commodity_premium: float = 0.0
    crypto_premium: float = 0.0
    tau: Mapping[str, float] = field(
        default_factory=lambda: {
            "equity": 0.04,
            "real_estate": 0.04,
            "bond": 0.01,
            "commodity": 0.03,
            "crypto": 0.10,
        }
    )
    tau_default: float = 0.04


@dataclass(frozen=True)
class PriorLine:
    symbol: str
    asset_class: str
    method: str  # capm | yield | commodity | crypto
    prior: float
    historical: float
    posterior: float
    history_weight: float
    beta: float | None
    source: str


def capm_betas(r: Array, market: Array) -> Array:
    """Beta of each column of ``r`` (T x k) to ``market`` (T), sample moments."""
    x = np.asarray(r, dtype=np.float64)
    m = np.asarray(market, dtype=np.float64)
    if x.ndim != 2 or x.shape[0] != m.shape[0] or x.shape[0] < 3:
        raise ValueError("returns and market must share at least 3 observations")
    mc = m - m.mean()
    var = float(mc @ mc)
    if var <= 0:
        return np.ones(x.shape[1])
    out: Array = (x - x.mean(axis=0)).T @ mc / var
    return out


def class_prior(  # noqa: PLR0917 - one input per prior ingredient
    symbols: Sequence[str],
    classes: Sequence[str],
    betas: Sequence[float | None],
    risk_free: float,
    yields: Mapping[str, float | None],
    spec: PriorSpec,
) -> tuple[Array, list[tuple[str, str]]]:
    """Prior expected return per asset and (method, source text) per asset.

    ``yields`` maps a symbol to the current yield (decimal) of its matching Treasury maturity, or
    None when that yield is missing or stale.
    """
    out = np.zeros(len(symbols))
    how: list[tuple[str, str]] = []
    for i, (s, c, b) in enumerate(zip(symbols, classes, betas, strict=True)):
        beta = 1.0 if b is None else max(float(b), 0.0)
        capm = risk_free + beta * spec.equity_risk_premium
        y = yields.get(s)
        if c == "bond" and y is not None:
            out[i] = y
            how.append(("yield", "Current Treasury yield of a similar maturity"))
        elif c == "commodity":
            out[i] = risk_free + spec.commodity_premium
            how.append(("commodity", "Cash rate plus the commodity premium assumption"))
        elif c == "crypto":
            out[i] = risk_free + spec.crypto_premium
            how.append(("crypto", "Cash rate plus the crypto premium assumption"))
        else:
            out[i] = capm
            src = "beta to the market proxy" if b is not None else "beta assumed 1 (no market data)"
            how.append(("capm", f"Cash rate plus {src} times the equity risk premium"))
    return out, how


def bayes_blend(
    historical: Array, prior: Array, sd: Array, years: float, tau: Array
) -> tuple[Array, Array]:
    """Precision-weighted blend; returns (posterior means, weight on history per asset)."""
    h = np.asarray(historical, dtype=np.float64)
    p = np.asarray(prior, dtype=np.float64)
    s = np.asarray(sd, dtype=np.float64)
    t = np.asarray(tau, dtype=np.float64)
    if years <= 0 or np.any(t <= 0):
        raise ValueError("years and tau must be positive")
    se2 = np.where(s > 0, s**2 / years, np.inf)
    w_hist = np.where(np.isfinite(se2), (1 / se2) / (1 / se2 + 1 / t**2), 0.0)
    out: Array = p + w_hist * (h - p)
    weights: Array = w_hist
    return out, weights


def tau_for(classes: Sequence[str], spec: PriorSpec) -> Array:
    return np.array([float(spec.tau.get(c, spec.tau_default)) for c in classes])
