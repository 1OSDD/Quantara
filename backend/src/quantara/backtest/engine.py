"""Walk-forward backtesting (docs/FINANCIAL_MODELS.md §7). Pure: explicit inputs, no I/O.

The point-in-time guard is structural: strategies receive a `PITView` that raises
`LookAheadError` on any access past `as_of`, so a rebalance at t_k can only use returns
strictly before t_k.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]


class LookAheadError(RuntimeError):
    """A strategy tried to read data at or after its decision date."""


class PITView:
    """Read-only window of returns strictly before row `as_of` (point-in-time)."""

    def __init__(self, returns: Array, as_of: int) -> None:
        self._r = returns
        self.as_of = as_of

    def window(self, length: int) -> Array:
        start = max(0, self.as_of - length)
        out: Array = self._r[start : self.as_of]
        out.flags.writeable = False
        return out

    def row(self, i: int) -> Array:
        if i >= self.as_of:
            raise LookAheadError(f"row {i} is not before the decision row {self.as_of}")
        return np.asarray(self._r[i], dtype=np.float64)


Strategy = Callable[[PITView, Array], Array]  # (history, current weights) → target weights


@dataclass
class BacktestResult:
    name: str
    dates: list[date]
    values: Array  # portfolio value (starts at 1.0, after costs)
    rebalances: list[date]
    turnover: float  # sum of one-way turnover over all rebalances
    costs: float  # cumulative cost as a fraction of value
    weights_history: list[tuple[date, list[float]]] = field(default_factory=list)


@dataclass(frozen=True)
class Summary:
    total_return: float
    cagr: float
    volatility: float
    sharpe: float | None
    sortino: float | None
    max_drawdown: float
    calmar: float | None
    turnover: float
    costs: float
    hit_rate: float


def rebalance_rows(n_rows: int, start: int, every: int | None) -> list[int]:
    """Decision rows: `start`, then every `every` rows (None = buy and hold)."""
    if start >= n_rows:
        return []
    if every is None:
        return [start]
    return list(range(start, n_rows, every))


def run(
    name: str,
    dates: list[date],
    returns: Array,
    strategy: Strategy,
    *,
    start: int,
    every: int | None,
    cost_bps: float = 5.0,
) -> BacktestResult:
    """Simulate from row `start`. Row i of `returns` is the return from dates[i] to dates[i+1].

    At each decision row k the strategy sees returns[:k] only and trades at the close of
    dates[k]. The cost is c · ‖w_new − w_drifted‖₁ (two-way L1, docs §7.1); turnover is reported
    one-way (half the L1). Weights then drift with realised returns until the next decision.
    """
    r = np.asarray(returns, dtype=np.float64)
    n_rows, n = r.shape
    decisions = set(rebalance_rows(n_rows, start, every))
    c = cost_bps / 10_000.0
    w = np.zeros(n)
    value = 1.0
    values = [1.0]
    out_dates = [dates[start]]
    turnover = 0.0
    costs = 0.0
    reb: list[date] = []
    hist: list[tuple[date, list[float]]] = []
    for k in range(start, n_rows):
        if k in decisions:
            target = np.asarray(strategy(PITView(r, k), w.copy()), dtype=np.float64)
            if target.shape != (n,) or not np.all(np.isfinite(target)):
                raise ValueError(f"strategy {name} returned invalid weights")
            if abs(target.sum() - 1.0) > 1e-6:
                raise ValueError(f"strategy {name} weights sum to {target.sum():.6f}, not 1")
            trade = float(np.abs(target - w).sum())
            fee = c * trade
            value *= 1.0 - fee
            costs += fee
            turnover += trade / 2.0
            w = target
            reb.append(dates[k])
            hist.append((dates[k], target.round(6).tolist()))
        growth = 1.0 + r[k]
        port = float(w @ growth)
        value *= port
        w = w * growth / port if port > 0 else w
        values.append(value)
        out_dates.append(dates[k + 1])
    return BacktestResult(name, out_dates, np.array(values), reb, turnover, costs, hist)


def summarise(res: BacktestResult, periods: int, rf_daily: Array | None = None) -> Summary:
    v = res.values
    rets = v[1:] / v[:-1] - 1.0
    years = max(len(rets) / periods, 1e-9)
    total = float(v[-1] / v[0] - 1.0)
    cagr = float((v[-1] / v[0]) ** (1.0 / years) - 1.0)
    vol = float(rets.std(ddof=1) * np.sqrt(periods)) if len(rets) > 1 else 0.0
    rf = np.zeros_like(rets) if rf_daily is None else np.asarray(rf_daily)[-len(rets) :]
    ex = rets - rf
    sharpe = float(ex.mean() / ex.std(ddof=1) * np.sqrt(periods)) if ex.std(ddof=1) > 0 else None
    downside = np.sqrt(np.mean(np.minimum(ex, 0.0) ** 2))
    sortino = float(ex.mean() / downside * np.sqrt(periods)) if downside > 0 else None
    peak = np.maximum.accumulate(v)
    mdd = float(np.min(v / peak - 1.0))
    calmar = cagr / abs(mdd) if mdd < 0 else None
    return Summary(
        total_return=total,
        cagr=cagr,
        volatility=vol,
        sharpe=sharpe,
        sortino=sortino,
        max_drawdown=mdd,
        calmar=calmar,
        turnover=res.turnover,
        costs=res.costs,
        hit_rate=float(np.mean(rets > 0)) if len(rets) else 0.0,
    )


# ── Ready-made strategies ──────────────────────────────────────────────


def fixed(weights: Array) -> Strategy:
    """Rebalance back to fixed weights (the investor's own mix)."""
    target = np.asarray(weights, dtype=np.float64)

    def strat(_: PITView, __: Array) -> Array:
        return target

    return strat


def equal(n: int) -> Strategy:
    return fixed(np.full(n, 1.0 / n))


def estimated(window: int, solve: Callable[[Array], Array]) -> Strategy:
    """Re-estimate on the last `window` rows before each decision and solve for weights."""

    def strat(view: PITView, _: Array) -> Array:
        return solve(view.window(window))

    return strat
