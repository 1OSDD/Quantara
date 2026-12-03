"""Optimisation correctness (docs/FINANCIAL_MODELS.md §4.5) and estimation helpers."""

from __future__ import annotations

import itertools

import numpy as np
import pytest

from quantara.analytics.estimation import estimate, james_stein_means, psd_clip
from quantara.optimization.problems import (
    FeasibleSet,
    GroupBound,
    capital_market_line,
    equal_weight,
    frontier,
    max_return,
    max_sharpe,
    min_variance,
    target_return,
    target_risk,
    two_fund_split,
    utility,
)

NAMES = ("A", "B", "C", "D", "E")


def random_instance(seed: int, n: int = 5) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    f = rng.normal(size=(n, n)) * 0.1
    cov = f @ f.T + np.diag(rng.uniform(0.01, 0.05, n))
    mu = rng.uniform(0.02, 0.15, n)
    return mu, cov


def unconstrained(n: int) -> FeasibleSet:
    names = tuple(f"X{i}" for i in range(n))
    return FeasibleSet(names, (-100.0,) * n, (100.0,) * n, allow_short=True)


@pytest.mark.parametrize("seed", range(5))
def test_unconstrained_min_variance_matches_closed_form(seed: int) -> None:
    mu, cov = random_instance(seed)
    inv1 = np.linalg.solve(cov, np.ones(5))
    expected = inv1 / inv1.sum()
    sol = min_variance(mu, cov, unconstrained(5))
    assert sol.status == "OPTIMAL"
    assert sol.weights is not None
    assert np.allclose(sol.weights, expected, atol=1e-6)


@pytest.mark.parametrize("seed", range(5))
def test_unconstrained_tangency_matches_closed_form(seed: int) -> None:
    mu, cov = random_instance(seed)
    rf = 0.01
    z = np.linalg.solve(cov, mu - rf)
    assert z.sum() > 0
    sol = max_sharpe(mu, cov, unconstrained(5), rf)
    assert sol.status == "OPTIMAL"
    assert sol.weights is not None
    assert np.allclose(sol.weights, z / z.sum(), atol=1e-6)


@pytest.mark.parametrize("seed", range(8))
def test_invariants_on_long_only_instances(seed: int) -> None:
    mu, cov = random_instance(seed)
    fs = FeasibleSet.long_only(NAMES, upper=0.4)
    for sol in (
        min_variance(mu, cov, fs),
        max_sharpe(mu, cov, fs, 0.01),
        utility(mu, cov, fs, 4.0),
    ):
        assert sol.status == "OPTIMAL"
        assert sol.weights is not None
        assert sol.weights.sum() == pytest.approx(1.0, abs=1e-8)
        assert sol.weights.min() >= -1e-8
        assert sol.weights.max() <= 0.4 + 1e-6
    # The tangency portfolio has the best Sharpe ratio among the alternatives.
    t = max_sharpe(mu, cov, fs, 0.01)
    for other in (min_variance(mu, cov, fs, 0.01), equal_weight(mu, cov, fs, 0.01)):
        assert (t.sharpe or 0) >= (other.sharpe or 0) - 1e-6


def test_frontier_is_monotone_and_spans_min_variance_to_max_return() -> None:
    mu, cov = random_instance(3)
    fs = FeasibleSet.long_only(NAMES, upper=0.6)
    pts = frontier(mu, cov, fs, points=15)
    assert len(pts) >= 10
    vols = [p.volatility for p in pts]
    rets = [p.expected_return for p in pts]
    assert all(b >= a - 1e-9 for a, b in itertools.pairwise(vols))
    assert all(b >= a - 1e-9 for a, b in itertools.pairwise(rets))
    assert pts[0].volatility == pytest.approx(min_variance(mu, cov, fs).volatility, rel=1e-5)
    assert pts[-1].expected_return == pytest.approx(max_return(mu, fs), rel=1e-5)
    # The tangency portfolio lies on the frontier and the CML touches it.
    t = max_sharpe(mu, cov, fs, 0.02)
    cml = capital_market_line(t, 0.02)
    assert cml is not None
    for p in pts:  # no frontier point lies above the CML
        assert p.expected_return <= cml.at(p.volatility) + 1e-6


def test_caps_and_groups_are_respected_and_reported_as_active() -> None:
    mu = np.array([0.12, 0.11, 0.03, 0.05, 0.20])
    cov = np.diag([0.04, 0.035, 0.005, 0.02, 0.5])
    fs = FeasibleSet(
        NAMES,
        (0.0,) * 5,
        (1.0, 1.0, 1.0, 1.0, 0.05),
        groups=(GroupBound("equity", "Stocks", (0, 1), hi=0.3),),
    )
    sol = utility(mu, cov, fs, risk_aversion=1.0)
    assert sol.weights is not None
    assert sol.diagnostics is not None
    assert sol.weights[0] + sol.weights[1] <= 0.3 + 1e-6
    assert sol.weights[4] <= 0.05 + 1e-6
    active = {a.id for a in sol.diagnostics.active}
    assert "group_max:equity" in active
    assert "max:E" in active
    assert sol.diagnostics.solver == "CLARABEL"
    assert sol.diagnostics.condition_number > 1


def test_targets_and_honest_infeasibility() -> None:
    mu, cov = random_instance(1)
    fs = FeasibleSet.long_only(NAMES)
    top = max_return(mu, fs)
    assert top is not None
    ok = target_return(mu, cov, fs, top * 0.9)
    assert ok.status == "OPTIMAL"
    assert (ok.expected_return or 0) >= top * 0.9 - 1e-6
    bad = target_return(mu, cov, fs, top + 0.05)
    assert bad.status == "INFEASIBLE"
    assert "the most is about" in (bad.reason or "")
    floor = min_variance(mu, cov, fs).volatility or 0
    r = target_risk(mu, cov, fs, floor * 1.5)
    assert r.status == "OPTIMAL"
    assert (r.volatility or 0) <= floor * 1.5 + 1e-5
    assert target_risk(mu, cov, fs, floor * 0.5).status == "INFEASIBLE"


def test_max_sharpe_reports_when_nothing_beats_cash() -> None:
    mu, cov = random_instance(2)
    sol = max_sharpe(mu, cov, FeasibleSet.long_only(NAMES), rf=1.0)
    assert sol.status == "INFEASIBLE"
    assert "earn more than cash" in (sol.reason or "")


def test_utility_approaches_min_variance_as_risk_aversion_grows() -> None:
    mu, cov = random_instance(4)
    fs = FeasibleSet.long_only(NAMES)
    mv = min_variance(mu, cov, fs)
    u = utility(mu, cov, fs, risk_aversion=1e5)
    assert mv.weights is not None
    assert u.weights is not None
    assert np.allclose(u.weights, mv.weights, atol=1e-3)


def test_turnover_cap_limits_change_from_current() -> None:
    mu, cov = random_instance(5)
    w0 = (0.2, 0.2, 0.2, 0.2, 0.2)
    fs = FeasibleSet(NAMES, (0.0,) * 5, (1.0,) * 5, w0=w0, max_turnover=0.1)
    sol = max_sharpe(mu, cov, fs, 0.01)
    assert sol.weights is not None
    assert np.abs(sol.weights - np.array(w0)).sum() <= 0.1 + 1e-6


def test_two_fund_split() -> None:
    mu, cov = random_instance(6)
    t = max_sharpe(mu, cov, FeasibleSet.long_only(NAMES), 0.02)
    assert t.expected_return is not None
    assert t.volatility is not None
    y = two_fund_split(t, 0.02, 4.0)
    raw = (t.expected_return - 0.02) / (4.0 * t.volatility**2)
    assert y == pytest.approx(min(1.0, max(0.0, raw)))


def test_equal_weight_projects_onto_caps() -> None:
    mu, cov = random_instance(7)
    fs = FeasibleSet(NAMES, (0.0,) * 5, (0.1, 1.0, 1.0, 1.0, 1.0))
    sol = equal_weight(mu, cov, fs)
    assert sol.weights is not None
    assert sol.weights[0] == pytest.approx(0.1, abs=1e-6)
    assert np.allclose(sol.weights[1:], 0.225, atol=1e-6)
    assert sol.extra["projection_distance"] == pytest.approx(0.2, abs=1e-6)


# ── Estimation ────────────────────────────────────────────────────────


def test_psd_clip_repairs_and_counts() -> None:
    bad = np.array([[1.0, 1.0], [1.0, 1.0]]) - np.eye(2) * 1e-9
    fixed, clipped = psd_clip(bad)
    assert clipped >= 1
    assert np.linalg.eigvalsh(fixed).min() > 0


def test_james_stein_shrinks_toward_equal_sharpe() -> None:
    # Known answer: target_i = rf + S_bar * sd_i with S_bar the mean past Sharpe ratio.
    mu = np.array([0.04, 0.10, 0.14, 0.30])
    sd = np.array([0.05, 0.15, 0.20, 0.40])
    rf = 0.02
    s_bar = np.mean((mu - rf) / sd)  # (0.4 + 0.5333 + 0.6 + 0.7) / 4
    target = rf + s_bar * sd
    years = 3.0
    z2 = np.sum(((mu - target) / (sd / np.sqrt(years))) ** 2)
    shrunk, c = james_stein_means(mu, sd, years, risk_free=rf)
    assert c == pytest.approx(min(1.0, (4 - 3) / z2))
    assert shrunk == pytest.approx(target + (1 - c) * (mu - target))
    # A low-risk asset is never lifted to the risky assets' average return.
    assert shrunk[0] < 0.06
    same, none = james_stein_means(mu[:3], sd[:3], 3.0, risk_free=rf)
    assert none is None
    assert np.array_equal(same, mu[:3])


def test_cash_is_riskless_and_not_shrunk() -> None:
    """Regression for the 80.7%-cash optimisation: cash must earn exactly the risk-free rate with
    zero variance, whatever the risky assets did."""
    rng = np.random.default_rng(7)
    risky = rng.normal(0.0012, 0.015, size=(756, 4))  # ~30%/yr assets
    cash = np.full((756, 1), 0.045 / 252)
    est = estimate(np.hstack([risky, cash]), riskless=[4], risk_free=0.045)
    assert est.mu[4] == pytest.approx(0.045)
    assert est.cov[4, 4] == 0.0
    assert np.all(est.cov[4, :4] == 0.0)
    assert np.all(est.cov[:4, 4] == 0.0)
    without_cash = estimate(risky, risk_free=0.045)
    assert est.mu[:4] == pytest.approx(without_cash.mu)  # cash does not move the risky estimates
    assert est.cov[:4, :4] == pytest.approx(without_cash.cov)
    alone = estimate(cash, riskless=[0], risk_free=0.045)
    assert alone.mu[0] == pytest.approx(0.045)


def test_tangency_matches_the_closed_form_and_ignores_cash() -> None:
    # Two uncorrelated assets: w ∝ Σ⁻¹(mu - rf) = [0.08/0.04, 0.04/0.01] = [2, 4] -> [1/3, 2/3].
    from quantara.portfolio.optimize import _Constraints

    names = ["A", "B", "CASH"]
    mu = np.array([0.10, 0.06, 0.02])
    cov = np.diag([0.04, 0.01, 0.0])
    cons = _Constraints(names)
    fs = cons.with_minimal_cash(cons.feasible(cov, w0=np.zeros(3), vol_cap=False))
    sol = max_sharpe(mu, cov, fs, rf=0.02)
    assert sol.weights == pytest.approx([1 / 3, 2 / 3, 0.0], abs=1e-4)
    low = min_variance(mu, cov, fs)
    assert low.weights is not None
    assert low.weights[2] == pytest.approx(0.0, abs=1e-6)  # never "all cash" as lowest risk
    assert low.weights[:2] == pytest.approx([0.2, 0.8], abs=1e-4)  # 1/σ² weights


def test_cash_only_where_the_limits_force_it() -> None:
    from quantara.portfolio.optimize import _Constraints

    names = ["BTC/USD", "CASH"]
    cov = np.diag([0.25, 0.0])
    cons = _Constraints(names)
    cons.cap("BTC/USD", 0.10, "profile")  # crypto limit leaves 90% that must sit in cash
    fs = cons.with_minimal_cash(cons.feasible(cov, w0=np.zeros(2), vol_cap=False))
    sol = min_variance(np.array([0.3, 0.04]), cov, fs)
    assert sol.weights == pytest.approx([0.10, 0.90], abs=1e-6)


def test_volatility_cap_holds_on_estimated_and_realised_covariance() -> None:
    # One risky asset, sigma 20% estimated but 25% realised; cap 15%. The estimated cone alone
    # allows 75% in A (0.75 * 0.20 = 0.15); the realised cone binds at 0.15 / 0.25 = 60%.
    from quantara.portfolio.optimize import _Constraints

    names = ["A", "CASH"]
    cons = _Constraints(names)
    cons.max_vol = 0.15
    cons.realised_cov = np.diag([0.25**2, 0.0])
    fs = cons.feasible(np.diag([0.20**2, 0.0]), w0=np.zeros(2), vol_cap=True)
    sol = utility(np.array([0.30, 0.02]), np.diag([0.20**2, 0.0]), fs, risk_aversion=0.5, rf=0.02)
    assert sol.weights == pytest.approx([0.60, 0.40], abs=1e-4)
    cons.realised_cov = None
    fs = cons.feasible(np.diag([0.20**2, 0.0]), w0=np.zeros(2), vol_cap=True)
    sol = utility(np.array([0.30, 0.02]), np.diag([0.20**2, 0.0]), fs, risk_aversion=0.5, rf=0.02)
    assert sol.weights == pytest.approx([0.75, 0.25], abs=1e-4)


def test_utility_splits_cash_and_risk_by_risk_aversion() -> None:
    # One risky asset and cash: w* = (mu - rf) / (lambda sigma^2) = 0.06 / (3 * 0.04) = 0.5.
    fs = FeasibleSet.long_only(["A", "CASH"])
    sol = utility(np.array([0.08, 0.02]), np.diag([0.04, 0.0]), fs, risk_aversion=3.0, rf=0.02)
    assert sol.weights == pytest.approx([0.5, 0.5], abs=1e-4)
    assert sol.expected_return == pytest.approx(0.05, abs=1e-6)
    assert sol.volatility == pytest.approx(0.10, abs=1e-4)
    assert sol.sharpe == pytest.approx(0.3, abs=1e-4)


def test_estimate_reports_methods() -> None:
    rng = np.random.default_rng(0)
    r = rng.normal(0.0004, 0.01, size=(500, 5))
    est = estimate(r)
    assert est.mean_method == "james_stein"
    assert est.cov_method == "ledoit_wolf"
    assert est.shrinkage_cov is not None
    assert 0 <= est.shrinkage_cov <= 1
    assert est.cov.shape == (5, 5)
    assert est.observations == 500
    small = estimate(r[:, :3])
    assert small.mean_method == "historical"
    assert small.notes
