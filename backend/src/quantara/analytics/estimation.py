"""Estimation of optimiser inputs (docs/FINANCIAL_MODELS.md §3). Pure; no I/O.

These are estimates of past behaviour, not forecasts. Every result carries the method used, so
the UI can say so.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

import numpy as np
from numpy.typing import NDArray

from quantara.analytics import metrics as am

Array = NDArray[np.float64]
MeanMethod = Literal["james_stein", "historical"]
CovMethod = Literal["ledoit_wolf", "sample"]


@dataclass(frozen=True)
class Estimates:
    mu: Array  # annualised expected returns
    cov: Array  # annualised covariance (PSD)
    mean_method: MeanMethod
    cov_method: CovMethod
    shrinkage_mean: float | None  # James-Stein c, or None
    shrinkage_cov: float | None  # Ledoit-Wolf delta, or None
    clipped_eigenvalues: int
    observations: int
    notes: tuple[str, ...]


def psd_clip(cov: Array) -> tuple[Array, int]:
    """Clip eigenvalues at eps = 1e-10 * trace / n (§3.2) and report how many were clipped."""
    c = (np.asarray(cov, dtype=np.float64) + np.asarray(cov, dtype=np.float64).T) / 2
    n = c.shape[0]
    vals, vecs = np.linalg.eigh(c)
    eps = 1e-10 * float(np.trace(c)) / n if n else 0.0
    clipped = int(np.sum(vals < eps))
    if clipped:
        vals = np.maximum(vals, eps)
        c = (vecs * vals) @ vecs.T
        c = (c + c.T) / 2
    out: Array = c
    return out, clipped


def equal_sharpe_target(mu: Array, sd: Array, risk_free: float) -> Array:
    """Shrinkage target r_f + S_bar * sd_i: every asset earns the average past return per unit of
    risk, so a low-risk bond is never assigned a stock-like return (Quantara modelling assumption,
    FINANCIAL_MODELS §3.3)."""
    m = np.asarray(mu, dtype=np.float64)
    s = np.asarray(sd, dtype=np.float64)
    ok = s > 0
    s_bar = float(np.mean((m[ok] - risk_free) / s[ok])) if ok.any() else 0.0
    out: Array = risk_free + s_bar * s
    return out


def james_stein_means(
    mu: Array, sd: Array, years: float, risk_free: float = 0.0
) -> tuple[Array, float | None]:
    """Positive-part James-Stein shrinkage of annualised means toward the equal-Sharpe target.

    Heteroscedastic form: each mean's sampling variance is sd_i^2 / T, so
    c = min(1, (n - 3) / sum_i z_i^2) with z_i = (mu_i - target_i) / (sd_i / sqrt(T)), and
    mu_JS = target + (1 - c)(mu - target). n - 3 because the target's slope is estimated; needs
    n >= 4. Returns the input and None when n < 4.
    """
    m = np.asarray(mu, dtype=np.float64)
    s = np.asarray(sd, dtype=np.float64)
    n = m.size
    if n < 4 or years <= 0 or not np.all(s > 0):
        return m.copy(), None
    target = equal_sharpe_target(m, s, risk_free)
    z2 = float(np.sum(((m - target) / (s / np.sqrt(years))) ** 2))
    if z2 <= 0:
        return target, 1.0
    c = min(1.0, (n - 3) / z2)
    out: Array = target + (1 - c) * (m - target)
    return out, c


def _embed(
    n: int, risky: list[int], mu_r: Array, cov_r: Array, riskless_mu: float
) -> tuple[Array, Array]:
    mu = np.full(n, riskless_mu, dtype=np.float64)
    mu[risky] = mu_r
    cov = np.zeros((n, n), dtype=np.float64)
    cov[np.ix_(risky, risky)] = cov_r
    return mu, cov


def riskless_aware_covariance(
    returns: Array, riskless: Sequence[int], *, periods: int = am.TRADING_DAYS
) -> Array:
    """Ledoit-Wolf covariance of the risky columns, with the riskless columns (cash) given exactly
    zero variance and zero covariance. Shrinking toward a scaled identity would otherwise give
    cash a variance it does not have (about the average asset variance times the intensity)."""
    r = np.asarray(returns, dtype=np.float64)
    n = r.shape[1]
    risky = [i for i in range(n) if i not in set(riskless)]
    out = np.zeros((n, n), dtype=np.float64)
    if risky:
        cov_r, _ = am.ledoit_wolf_covariance(r[:, risky], periods)
        out[np.ix_(risky, risky)] = cov_r
    return out


def estimate(
    returns: Array,
    *,
    periods: int = am.TRADING_DAYS,
    mean_method: MeanMethod = "james_stein",
    cov_method: CovMethod = "ledoit_wolf",
    riskless: Sequence[int] = (),
    risk_free: float = 0.0,
) -> Estimates:
    """Annualised mean and covariance from a T x n matrix of simple periodic returns.

    ``riskless`` columns (cash) are not estimated: their expected return is ``risk_free`` (the
    annualised risk-free rate over the same window, also the shrinkage target's intercept) and
    their variance and covariances are exactly zero. Shrinkage estimators apply to the risky
    columns only; shrinking cash toward the risky assets' average return would make it look like
    a riskless high-return asset.
    """
    r = np.asarray(returns, dtype=np.float64)
    if r.ndim != 2 or r.shape[0] < 3:
        raise am.InsufficientDataError("estimation needs at least 3 observations of each asset")
    if riskless:
        n = r.shape[1]
        risky = [i for i in range(n) if i not in set(riskless)]
        if not risky:
            return Estimates(
                mu=np.full(n, risk_free, dtype=np.float64),
                cov=np.zeros((n, n), dtype=np.float64),
                mean_method="historical",
                cov_method=cov_method,
                shrinkage_mean=None,
                shrinkage_cov=None,
                clipped_eigenvalues=0,
                observations=r.shape[0],
                notes=("Only cash: its return is the risk-free rate.",),
            )
        inner = estimate(
            r[:, risky],
            periods=periods,
            mean_method=mean_method,
            cov_method=cov_method,
            risk_free=risk_free,
        )
        mu, cov = _embed(n, risky, inner.mu, inner.cov, risk_free)
        return Estimates(
            mu=mu,
            cov=cov,
            mean_method=inner.mean_method,
            cov_method=inner.cov_method,
            shrinkage_mean=inner.shrinkage_mean,
            shrinkage_cov=inner.shrinkage_cov,
            clipped_eigenvalues=inner.clipped_eigenvalues,
            observations=inner.observations,
            notes=(
                *inner.notes,
                "Cash earns the risk-free rate with zero volatility; it is not shrunk.",
            ),
        )
    t, _ = r.shape
    notes: list[str] = []
    if cov_method == "ledoit_wolf":
        cov, delta = am.ledoit_wolf_covariance(r, periods)
        shrink_cov: float | None = delta
    else:
        cov, shrink_cov = am.covariance(r, periods), None
    cov, clipped = psd_clip(cov)
    if clipped:
        notes.append(
            f"{clipped} near-zero eigenvalue(s) of the covariance were raised to keep it valid."
        )
    hist = r.mean(axis=0) * periods
    shrink_mu: float | None = None
    mu = hist
    if mean_method == "james_stein":
        mu, shrink_mu = james_stein_means(
            hist, np.sqrt(np.diag(cov)), t / periods, risk_free=risk_free
        )
        if shrink_mu is None:
            notes.append(
                "Fewer than 4 assets: James-Stein shrinkage needs at least 4, "
                "so historical means are used."
            )
    return Estimates(
        mu=mu,
        cov=cov,
        mean_method=mean_method
        if shrink_mu is not None or mean_method == "historical"
        else "historical",
        cov_method=cov_method,
        shrinkage_mean=shrink_mu,
        shrinkage_cov=shrink_cov,
        clipped_eigenvalues=clipped,
        observations=t,
        notes=tuple(notes),
    )
