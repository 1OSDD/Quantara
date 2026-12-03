"""Scenario, backtest and risk-based allocation engines: closed forms and invariants."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pytest

from quantara.backtest import engine as bt
from quantara.optimization.problems import (
    FeasibleSet,
    hrp,
    hrp_weights,
    risk_parity,
    risk_parity_weights,
)
from quantara.scenarios.engine import propagate_shock, replay


def test_shock_on_two_correlated_assets_matches_the_regression_slope() -> None:
    # Var(A)=0.04, Var(B)=0.01, Cov=0.012 → β(B|A) = 0.3; a −20% shock on A moves B by −6%.
    cov = np.array([[0.04, 0.012], [0.012, 0.01]]) / 21
    res = propagate_shock(["A", "B"], cov, np.array([0.5, 0.5]), {"A": -0.20}, horizon_days=21)
    assert res.expected[0] == pytest.approx(-0.20)
    assert res.expected[1] == pytest.approx(-0.06)
    assert res.portfolio == pytest.approx(-0.13)
    # Conditional variance of B: 0.01 − 0.012²/0.04 = 0.0064 → band 1.645 · 0.08.
    assert res.band[1] == pytest.approx(1.6448536 * 0.08, rel=1e-6)
    assert res.band[0] == 0


def test_uncorrelated_assets_do_not_move_and_unknown_shocks_fail() -> None:
    cov = np.diag([0.01, 0.02, 0.03])
    res = propagate_shock(["A", "B", "C"], cov, np.array([0.2, 0.3, 0.5]), {"A": 0.1})
    assert res.expected[1:] == pytest.approx([0.0, 0.0])
    assert res.contributions.sum() == pytest.approx(res.portfolio)
    with pytest.raises(ValueError, match="not in the model"):
        propagate_shock(["A"], np.eye(1), np.ones(1), {"Z": -0.1})


def test_replay_buy_and_hold_path_and_drawdown() -> None:
    d = [date(2020, 1, 1) + timedelta(days=i) for i in range(4)]
    prices = np.array([[100, 10], [50, 10], [75, 11], [100, 12]], dtype=float)
    res = replay(d, prices, ["X", "Y"], np.array([0.5, 0.5]))
    assert [v for _, v in res.path] == pytest.approx([1.0, 0.75, 0.925, 1.1])
    assert res.max_drawdown == pytest.approx(-0.25)
    assert res.total_return == pytest.approx(0.1)
    assert res.contributions == pytest.approx({"X": 0.0, "Y": 0.1})


def _dates(n: int) -> list[date]:
    return [date(2021, 1, 1) + timedelta(days=i) for i in range(n)]


def test_buy_and_hold_and_costs() -> None:
    r = np.full((10, 2), 0.01)
    res = bt.run("hold", _dates(11), r, bt.fixed(np.array([0.5, 0.5])), start=0, every=None)
    assert res.values[-1] == pytest.approx(1.01**10 * (1 - 0.0005))  # 5 bps on 100% bought
    assert res.turnover == pytest.approx(0.5)
    free = bt.run("free", _dates(11), r, bt.equal(2), start=0, every=None, cost_bps=0)
    assert free.values[-1] == pytest.approx(1.01**10)
    s = bt.summarise(free, periods=365)
    assert s.max_drawdown == 0
    assert s.hit_rate == 1.0


def test_rebalancing_restores_the_target_mix() -> None:
    r = np.zeros((6, 2))
    r[0] = [1.0, 0.0]  # asset 0 doubles on day 0 → drift to 2/3 : 1/3
    res = bt.run("m", _dates(7), r, bt.equal(2), start=0, every=3, cost_bps=0)
    assert [d for d, _ in res.weights_history] == [res.dates[0], res.dates[3]]
    assert res.turnover == pytest.approx(0.5 + 1 / 6)  # initial buy + drift back to 50/50


def test_point_in_time_guard() -> None:
    """Poisoning the future must not change a decision; reading it must raise (EXP-10)."""
    rng = np.random.default_rng(487)
    r = rng.normal(0, 0.01, size=(60, 3))
    seen: list[np.ndarray] = []

    def spy(view: bt.PITView, _: np.ndarray) -> np.ndarray:
        seen.append(view.window(20).copy())
        return np.full(3, 1 / 3)

    bt.run("a", _dates(61), r, spy, start=20, every=10)
    first = [s.copy() for s in seen]
    poisoned = r.copy()
    poisoned[45:] = 99.0
    seen.clear()
    bt.run("b", _dates(61), poisoned, spy, start=20, every=10)
    for a, b in zip(first[:3], seen[:3], strict=True):  # decisions at rows 20, 30, 40
        assert np.array_equal(a, b)

    def cheat(view: bt.PITView, _: np.ndarray) -> np.ndarray:
        view.row(view.as_of)
        return np.full(3, 1 / 3)

    with pytest.raises(bt.LookAheadError):
        bt.run("c", _dates(61), r, cheat, start=20, every=10)


def test_risk_parity_equalises_risk_contributions() -> None:
    cov = np.array([[0.04, 0.006, 0.0], [0.006, 0.09, 0.01], [0.0, 0.01, 0.01]])
    w = risk_parity_weights(cov)
    rc = w * (cov @ w)
    assert rc / rc.sum() == pytest.approx([1 / 3] * 3, abs=1e-4)
    # Diagonal case: weights ∝ 1/σ.
    d = risk_parity_weights(np.diag([0.04, 0.01]))
    assert d == pytest.approx([1 / 3, 2 / 3], abs=1e-5)


def test_risk_parity_and_hrp_respect_the_feasible_set_and_skip_cash() -> None:
    cov = np.array(
        [
            [0.04, 0.01, 0.0, 0.0],
            [0.01, 0.09, 0.0, 0.0],
            [0.0, 0.0, 0.16, 0.0],
            [0.0, 0.0, 0.0, 0.0],
        ]
    )
    mu = np.array([0.05, 0.07, 0.2, 0.04])
    fs = FeasibleSet(names=("A", "B", "C", "CASH"), lower=(0, 0, 0, 0.05), upper=(1, 1, 0.1, 1))
    for fn in (risk_parity, hrp):
        sol = fn(mu, cov, fs)
        assert sol.status == "OPTIMAL"
        w = sol.weights
        assert w is not None
        assert w.sum() == pytest.approx(1.0)
        assert w[2] <= 0.1 + 1e-6
        assert w[3] >= 0.05 - 1e-6
        assert sol.extra["projection_distance"] > 0


def test_hrp_inverse_variance_for_uncorrelated_pairs() -> None:
    w = hrp_weights(np.diag([0.01, 0.04]))
    assert w == pytest.approx([0.8, 0.2])
    assert hrp_weights(np.eye(1)) == pytest.approx([1.0])
