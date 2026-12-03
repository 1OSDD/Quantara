"""Golden and property tests for the analytics engine (CLAUDE.md rule 5).

Golden values are computed by hand in the comments, independently of the implementation.
"""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from quantara.analytics import metrics as m

PRICES = np.array([100.0, 110.0, 99.0, 108.9])
# returns: +10 %, -10 %, +10 %
RETURNS = np.array([0.10, -0.10, 0.10])


def test_simple_returns_golden() -> None:
    np.testing.assert_allclose(m.simple_returns(PRICES), RETURNS, atol=1e-12)


def test_total_return_and_cagr_golden() -> None:
    assert m.total_return(PRICES) == pytest.approx(0.089)
    # 3 returns annualised with A = 3 is the total return itself
    assert m.cagr(PRICES, periods=3) == pytest.approx(0.089)
    # A = 6: (1.089)^2 - 1
    assert m.cagr(PRICES, periods=6) == pytest.approx(1.089**2 - 1)


def test_volatility_golden() -> None:
    # mean = 1/30; deviations 2/30, -4/30, 2/30; sample var = (4+16+4)/900/2 = 24/1800
    expected = math.sqrt(252 * 24 / 1800)
    assert m.volatility(RETURNS) == pytest.approx(expected)


def test_sharpe_and_sortino_golden() -> None:
    sd = math.sqrt(24 / 1800)
    assert m.sharpe_ratio(RETURNS, 0.0, periods=252) == pytest.approx(
        math.sqrt(252) * (1 / 30) / sd
    )
    # downside deviation: only -0.10 is below 0 -> sqrt(0.01 / 3)
    dd = math.sqrt(0.01 / 3)
    assert m.sortino_ratio(RETURNS, 0.0, periods=252) == pytest.approx(
        math.sqrt(252) * (1 / 30) / dd
    )


def test_max_drawdown_golden() -> None:
    p = np.array([100.0, 120.0, 90.0, 95.0, 130.0, 117.0])
    dd = m.max_drawdown(p)
    assert dd.max_drawdown == pytest.approx(0.25)  # 120 -> 90
    assert (dd.peak_index, dd.trough_index, dd.recovery_index) == (1, 2, 4)


def test_max_drawdown_unrecovered() -> None:
    dd = m.max_drawdown(np.array([100.0, 80.0, 90.0]))
    assert dd.max_drawdown == pytest.approx(0.2)
    assert dd.recovery_index is None


def test_beta_golden() -> None:
    market = np.array([0.01, -0.02, 0.03, 0.0])
    asset = 2 * market + 0.001
    assert m.beta(asset, market) == pytest.approx(2.0)


def test_historical_var_cvar_golden() -> None:
    r = np.arange(-10, 10, dtype=np.float64) / 100  # -0.10 .. 0.09, 20 values
    # 5 % quantile with linear interpolation: index 0.95 -> -0.10 + 0.95 * 0.01
    assert m.historical_var(r, 0.95) == pytest.approx(0.0905)
    assert m.historical_cvar(r, 0.95) == pytest.approx(0.10)  # only -0.10 is <= threshold


def test_parametric_var_golden() -> None:
    rng = np.random.default_rng(7)
    r = rng.normal(0.0005, 0.01, 2000)
    expected = -(r.mean() - 1.6448536269514722 * r.std(ddof=1))
    assert m.parametric_var(r, 0.95) == pytest.approx(expected)


def test_risk_contributions_golden() -> None:
    cov = np.array([[0.04, 0.0], [0.0, 0.01]])
    w = np.array([0.5, 0.5])
    rd = m.risk_contributions(w, cov)
    # var = 0.25*0.04 + 0.25*0.01 = 0.0125
    assert rd.volatility == pytest.approx(math.sqrt(0.0125))
    np.testing.assert_allclose(rd.shares, [0.8, 0.2])


def test_concentration_and_diversification_golden() -> None:
    w = np.array([0.5, 0.25, 0.25])
    assert m.herfindahl(w) == pytest.approx(0.375)
    assert m.effective_number(w) == pytest.approx(1 / 0.375)
    cov = np.diag([0.04, 0.04])
    # equal vols 0.2, uncorrelated: DR = 0.2 / sqrt(0.02) = sqrt(2)
    assert m.diversification_ratio(np.array([0.5, 0.5]), cov) == pytest.approx(math.sqrt(2))


def test_weights_must_sum_to_one() -> None:
    with pytest.raises(ValueError, match="sum to 1"):
        m.portfolio_returns(np.ones((5, 2)) * 0.01, np.array([0.5, 0.6]))


def test_insufficient_data_is_explicit() -> None:
    with pytest.raises(m.InsufficientDataError):
        m.historical_var(np.array([0.01, 0.02]))
    with pytest.raises(ValueError, match="positive"):
        m.simple_returns(np.array([1.0, 0.0]))


def test_ledoit_wolf_is_psd_and_close_to_sample_for_long_series() -> None:
    rng = np.random.default_rng(1)
    r = rng.normal(0, 0.01, size=(3000, 4))
    cov, shrink = m.ledoit_wolf_covariance(r)
    assert 0 <= shrink <= 1
    assert np.all(np.linalg.eigvalsh(cov) > 0)
    # true covariance is 0.0001 * I * 252; shrinkage must not move further from it than sample
    truth = np.eye(4) * 0.0001 * 252
    assert np.abs(cov - truth).max() <= np.abs(m.covariance(r) - truth).max() + 1e-12


returns_matrix = arrays(
    np.float64,
    st.tuples(st.integers(30, 80), st.integers(2, 5)),
    elements=st.floats(-0.05, 0.05, allow_nan=False),
)


@settings(max_examples=60, deadline=None)
@given(returns_matrix, st.data())
def test_risk_contributions_sum_to_volatility(r: np.ndarray, data: st.DataObject) -> None:
    n = r.shape[1]
    raw = np.array(data.draw(st.lists(st.floats(0.05, 1.0), min_size=n, max_size=n)))
    w = raw / raw.sum()
    cov = m.covariance(r) + np.eye(n) * 1e-6
    rd = m.risk_contributions(w, cov)
    assert rd.contributions.sum() == pytest.approx(rd.volatility, rel=1e-9)
    assert rd.volatility == pytest.approx(math.sqrt(w @ cov @ w), rel=1e-9)
    assert m.diversification_ratio(w, cov) >= 1 - 1e-9


@settings(max_examples=60, deadline=None)
@given(arrays(np.float64, st.integers(25, 200), elements=st.floats(-0.2, 0.2, allow_nan=False)))
def test_cvar_at_least_var_and_drawdown_bounded(r: np.ndarray) -> None:
    assert m.historical_cvar(r) >= m.historical_var(r) - 1e-12
    prices = 100 * np.cumprod(1 + r)
    dd = m.max_drawdown(np.concatenate([[100.0], prices]))
    # <= 1: a long run of -20% days can underflow wealth so the drawdown rounds to exactly 1.0.
    assert 0 <= dd.max_drawdown <= 1


@settings(max_examples=40, deadline=None)
@given(arrays(np.float64, st.integers(5, 60), elements=st.floats(-0.1, 0.1, allow_nan=False)))
def test_scale_invariance_of_returns(r: np.ndarray) -> None:
    prices = 50 * np.cumprod(1 + r)
    np.testing.assert_allclose(
        m.simple_returns(prices), m.simple_returns(prices * 7.5), rtol=1e-10, atol=1e-12
    )
