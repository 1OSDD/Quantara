"""Return and risk measures (docs/FINANCIAL_MODELS.md §1-§3). Pure functions over arrays.

Conventions:
- ``prices`` are adjusted closes on a common calendar, oldest first.
- Returns are simple daily returns r_t = P_t / P_{t-1} - 1.
- ``periods`` is the annualisation factor A (252 for exchange sessions, 365 for crypto-only).
- Losses (VaR, CVaR, drawdown) are reported as positive fractions of value.
- Portfolio returns assume weights are held constant each day (daily rebalanced to target);
  this is the standard estimation convention and is stated wherever results are shown.
Nothing here fetches data, reads globals or rounds results.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.stats import norm
from sklearn.covariance import LedoitWolf

Array = NDArray[np.float64]

TRADING_DAYS = 252
CALENDAR_DAYS = 365


class InsufficientDataError(ValueError):
    """Raised when a measure is requested on too few observations to be defined."""


def _require(n: int, minimum: int, what: str) -> None:
    if n < minimum:
        msg = f"{what} needs at least {minimum} observations, got {n}"
        raise InsufficientDataError(msg)


def simple_returns(prices: Array) -> Array:
    p = np.asarray(prices, dtype=np.float64)
    if p.ndim not in {1, 2}:
        msg = "prices must be 1-D or 2-D"
        raise ValueError(msg)
    if np.any(p <= 0) or not np.all(np.isfinite(p)):
        msg = "prices must be positive and finite"
        raise ValueError(msg)
    _require(p.shape[0], 2, "returns")
    out: Array = p[1:] / p[:-1] - 1.0
    return out


def total_return(prices: Array) -> float:
    p = np.asarray(prices, dtype=np.float64)
    _require(p.shape[0], 2, "total return")
    return float(p[-1] / p[0] - 1.0)


def cagr(prices: Array, periods: int = TRADING_DAYS) -> float:
    """Compound annual growth rate over the series: (P_T/P_0)^(A/T) - 1, T = number of returns."""
    p = np.asarray(prices, dtype=np.float64)
    _require(p.shape[0], 2, "CAGR")
    t = p.shape[0] - 1
    return float((p[-1] / p[0]) ** (periods / t) - 1.0)


def annualized_mean(returns: Array, periods: int = TRADING_DAYS) -> float:
    r = np.asarray(returns, dtype=np.float64)
    _require(r.shape[0], 1, "mean")
    return float(periods * r.mean())


def volatility(returns: Array, periods: int = TRADING_DAYS) -> float:
    r = np.asarray(returns, dtype=np.float64)
    _require(r.shape[0], 2, "volatility")
    return float(np.sqrt(periods) * r.std(ddof=1))


def _excess(returns: Array, rf_daily: Array | float) -> Array:
    r = np.asarray(returns, dtype=np.float64)
    rf = np.broadcast_to(np.asarray(rf_daily, dtype=np.float64), r.shape)
    out: Array = r - rf
    return out


def sharpe_ratio(
    returns: Array, rf_daily: Array | float = 0.0, periods: int = TRADING_DAYS
) -> float:
    """Annualised Sharpe ratio sqrt(A) * mean(r - rf) / std(r - rf)."""
    ex = _excess(returns, rf_daily)
    _require(ex.shape[0], 2, "Sharpe ratio")
    sd = ex.std(ddof=1)
    if sd == 0:
        msg = "Sharpe ratio undefined for zero-volatility excess returns"
        raise InsufficientDataError(msg)
    return float(np.sqrt(periods) * ex.mean() / sd)


def sortino_ratio(
    returns: Array, rf_daily: Array | float = 0.0, periods: int = TRADING_DAYS
) -> float:
    """sqrt(A) * mean(r - rf) / downside deviation, DD = sqrt(mean(min(r - rf, 0)^2))."""
    ex = _excess(returns, rf_daily)
    _require(ex.shape[0], 2, "Sortino ratio")
    dd = float(np.sqrt(np.mean(np.minimum(ex, 0.0) ** 2)))
    if dd == 0:
        msg = "Sortino ratio undefined without any below-target returns"
        raise InsufficientDataError(msg)
    return float(np.sqrt(periods) * ex.mean() / dd)


@dataclass(frozen=True)
class Drawdown:
    max_drawdown: float  # positive fraction, e.g. 0.34 for a 34 % fall from a peak
    peak_index: int
    trough_index: int
    recovery_index: int | None  # first index back at/above the peak, None if not recovered


def max_drawdown(prices: Array) -> Drawdown:
    p = np.asarray(prices, dtype=np.float64)
    _require(p.shape[0], 2, "drawdown")
    running_max = np.maximum.accumulate(p)
    dd = p / running_max - 1.0
    trough = int(np.argmin(dd))
    peak = int(np.argmax(p[: trough + 1]))
    recovered = np.nonzero(p[trough:] >= p[peak])[0]
    recovery = int(trough + recovered[0]) if recovered.size and dd[trough] < 0 else None
    return Drawdown(float(-dd[trough]), peak, trough, recovery)


def drawdown_series(prices: Array) -> Array:
    p = np.asarray(prices, dtype=np.float64)
    out: Array = p / np.maximum.accumulate(p) - 1.0
    return out


def beta(asset_returns: Array, market_returns: Array) -> float:
    a = np.asarray(asset_returns, dtype=np.float64)
    m = np.asarray(market_returns, dtype=np.float64)
    if a.shape != m.shape:
        msg = "beta needs aligned return series"
        raise ValueError(msg)
    _require(a.shape[0], 3, "beta")
    var = m.var(ddof=1)
    if var == 0:
        msg = "beta undefined: market returns have zero variance"
        raise InsufficientDataError(msg)
    return float(np.cov(a, m, ddof=1)[0, 1] / var)


def historical_var(returns: Array, level: float = 0.95) -> float:
    """One-period historical Value at Risk: the loss not exceeded with probability ``level``.
    Uses the empirical quantile with linear interpolation (numpy default)."""
    r = np.asarray(returns, dtype=np.float64)
    _require(r.shape[0], 20, "historical VaR")
    return float(-np.quantile(r, 1.0 - level))


def historical_cvar(returns: Array, level: float = 0.95) -> float:
    """Expected shortfall: the average loss on days at or beyond the VaR threshold."""
    r = np.asarray(returns, dtype=np.float64)
    _require(r.shape[0], 20, "historical CVaR")
    threshold = np.quantile(r, 1.0 - level)
    tail = r[r <= threshold]
    return float(-tail.mean())


def parametric_var(returns: Array, level: float = 0.95) -> float:
    """Gaussian VaR: -(mu + z_{1-level} * sigma), one period."""
    r = np.asarray(returns, dtype=np.float64)
    _require(r.shape[0], 20, "parametric VaR")
    return float(-(r.mean() + norm.ppf(1.0 - level) * r.std(ddof=1)))


# ── Portfolio measures ────────────────────────────────────────────────────────────────────────


def _weights(w: Array, n: int) -> Array:
    weights = np.asarray(w, dtype=np.float64)
    if weights.shape != (n,):
        msg = f"weights must have shape ({n},)"
        raise ValueError(msg)
    if not np.isclose(weights.sum(), 1.0, atol=1e-9):
        msg = "weights must sum to 1"
        raise ValueError(msg)
    return weights


def portfolio_returns(asset_returns: Array, w: Array) -> Array:
    r = np.asarray(asset_returns, dtype=np.float64)
    out: Array = r @ _weights(w, r.shape[1])
    return out


def covariance(asset_returns: Array, periods: int = TRADING_DAYS) -> Array:
    r = np.asarray(asset_returns, dtype=np.float64)
    _require(r.shape[0], 3, "covariance")
    out: Array = np.atleast_2d(np.cov(r, rowvar=False, ddof=1)) * periods
    return out


def ledoit_wolf_covariance(
    asset_returns: Array, periods: int = TRADING_DAYS
) -> tuple[Array, float]:
    """Ledoit-Wolf (2004) shrinkage covariance (annualised) and the shrinkage intensity."""
    r = np.asarray(asset_returns, dtype=np.float64)
    _require(r.shape[0], 3, "covariance")
    lw = LedoitWolf().fit(r)
    cov: Array = lw.covariance_ * periods
    return cov, float(lw.shrinkage_)


def correlation(asset_returns: Array) -> Array:
    r = np.asarray(asset_returns, dtype=np.float64)
    _require(r.shape[0], 3, "correlation")
    out: Array = np.atleast_2d(np.corrcoef(r, rowvar=False))
    return out


@dataclass(frozen=True)
class RiskDecomposition:
    volatility: float  # annualised portfolio volatility
    contributions: Array  # absolute contributions, sum to volatility
    shares: Array  # fractional contributions, sum to 1


def risk_contributions(w: Array, cov: Array) -> RiskDecomposition:
    """Euler decomposition: RC_i = w_i (Sigma w)_i / sigma_p, so sum_i RC_i = sigma_p."""
    sigma = np.asarray(cov, dtype=np.float64)
    weights = _weights(w, sigma.shape[0])
    marginal = sigma @ weights
    var_p = float(weights @ marginal)
    if var_p <= 0:
        msg = "portfolio variance must be positive"
        raise InsufficientDataError(msg)
    vol = float(np.sqrt(var_p))
    rc: Array = weights * marginal / vol
    return RiskDecomposition(vol, rc, rc / vol)


def herfindahl(w: Array) -> float:
    weights = np.asarray(w, dtype=np.float64)
    return float(np.sum(weights**2))


def effective_number(w: Array) -> float:
    """1 / HHI: the number of equally weighted holdings with the same concentration."""
    return 1.0 / herfindahl(w)


def diversification_ratio(w: Array, cov: Array) -> float:
    """(sum_i w_i sigma_i) / sigma_p; 1 means no diversification benefit."""
    sigma = np.asarray(cov, dtype=np.float64)
    weights = _weights(w, sigma.shape[0])
    vols = np.sqrt(np.diag(sigma))
    return float(weights @ vols / np.sqrt(weights @ sigma @ weights))
