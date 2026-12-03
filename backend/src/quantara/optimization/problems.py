"""Portfolio optimisation problems O1-O5, O7, O9; tangency, CML and two-fund split (pure; no I/O).

Formulations: docs/FINANCIAL_MODELS.md §4 (CVXPY with the Clarabel solver, ADR-005). Inputs are
annualised estimates; outputs are weights plus solver diagnostics. Cardinality and minimum-position
constraints are not convex and are handled by the CSP stage (ADR-017), which passes in the support.
"""

from __future__ import annotations

import time
import warnings
from dataclasses import dataclass, field
from typing import Any, Literal

import cvxpy as _cvxpy
import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]
cp: Any = _cvxpy  # the cvxpy stubs omit many atoms (norm1, quad_form, ...)
SOLVER = "CLARABEL"
ACTIVE_TOL = 1e-6
ZERO_TOL = 1e-7
CONFLICT = "Your constraints cannot all be met at once."


@dataclass(frozen=True)
class GroupBound:
    id: str
    label: str
    members: tuple[int, ...]
    lo: float | None = None
    hi: float | None = None
    # Optional coefficient per member (look-through: a fund counts with its holding's weight).
    coef: tuple[float, ...] | None = None


@dataclass(frozen=True)
class FeasibleSet:
    """W = {1'w = 1, l <= w <= u, group bounds, locks, optional turnover cap} (§4.1)."""

    names: tuple[str, ...]
    lower: tuple[float, ...]
    upper: tuple[float, ...]
    groups: tuple[GroupBound, ...] = ()
    locked: tuple[tuple[int, float], ...] = ()
    w0: tuple[float, ...] | None = None
    max_turnover: float | None = None  # cap on sum |w - w0|
    turnover_penalty: float = 0.0  # kappa: a penalty on sum |w - w0|
    allow_short: bool = False  # tests of closed forms only; the product is long-only
    max_vol: float | None = None  # profile ceiling on annualised volatility (SOCP)
    cov: tuple[tuple[float, ...], ...] | None = None  # needed only with max_vol
    # Optional second covariance the cap must also hold under (e.g. the realised sample
    # covariance the investor's risk check measures), so a "fit" mix never fails that check.
    cov_realised: tuple[tuple[float, ...], ...] | None = None

    @property
    def n(self) -> int:
        return len(self.names)

    @staticmethod
    def long_only(names: list[str] | tuple[str, ...], upper: float = 1.0) -> FeasibleSet:
        n = len(names)
        return FeasibleSet(tuple(names), (0.0,) * n, (upper,) * n)

    def __post_init__(self) -> None:
        n = len(self.names)
        if len(self.lower) != n or len(self.upper) != n:
            raise ValueError("bounds must match the number of assets")
        if self.w0 is not None and len(self.w0) != n:
            raise ValueError("current weights must match the number of assets")


@dataclass
class ActiveConstraint:
    id: str
    label: str
    shadow_price: float


@dataclass
class Diagnostics:
    status: str
    solver: str
    solve_time_ms: float | None
    iterations: int | None
    objective: float | None
    active: list[ActiveConstraint]
    condition_number: float


Status = Literal["OPTIMAL", "INFEASIBLE", "FAILED"]


@dataclass
class Solution:
    problem: str
    label: str
    status: Status
    weights: Array | None
    expected_return: float | None
    volatility: float | None
    sharpe: float | None
    diagnostics: Diagnostics | None
    reason: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


Labelled = list[tuple[str, str, Any]]


# ── helpers ───────────────────────────────────────────────────────────


def _labelled(fs: FeasibleSet, w: Any, k: Any = 1.0) -> Labelled:
    """Constraints of W on w (or on homogenised y with scale k), as (id, label, constraint)."""
    out: Labelled = [("budget", "Fully invested (100%)", cp.sum(w) == k)]
    if not fs.allow_short:
        out.append(("long_only", "No short positions", w >= 0))
    locked = dict(fs.locked)
    for i, name in enumerate(fs.names):
        if i in locked:
            out.append((f"lock:{name}", f"{name} kept at {locked[i]:.1%}", w[i] == locked[i] * k))
            continue
        if fs.upper[i] < 1 - 1e-12:
            out.append(
                (f"max:{name}", f"{name} at most {fs.upper[i]:.1%}", w[i] <= fs.upper[i] * k)
            )
        if fs.lower[i] > 1e-12 or (fs.allow_short and fs.lower[i] > -1e6):
            out.append(
                (f"min:{name}", f"{name} at least {fs.lower[i]:.1%}", w[i] >= fs.lower[i] * k)
            )
    for g in fs.groups:
        coefs = g.coef or (1.0,) * len(g.members)
        s = cp.sum(cp.hstack([c * w[i] for c, i in zip(coefs, g.members, strict=True)]))
        if g.hi is not None:
            out.append((f"group_max:{g.id}", f"{g.label} at most {g.hi:.1%}", s <= g.hi * k))
        if g.lo is not None and g.lo > 0:
            out.append((f"group_min:{g.id}", f"{g.label} at least {g.lo:.1%}", s >= g.lo * k))
    if fs.max_vol is not None and fs.cov is not None:
        # ||S w|| <= sigma * k with S = Σ^(1/2): a second-order cone, valid when k is a variable.
        vals, vecs = np.linalg.eigh((np.array(fs.cov) + np.array(fs.cov).T) / 2)
        root = (vecs * np.sqrt(np.clip(vals, 0, None))) @ vecs.T
        label = f"Yearly swing at most {fs.max_vol:.1%}"
        out.append(("max_vol", label, cp.norm(root @ w, 2) <= fs.max_vol * k))
        if fs.cov_realised is not None:
            c2 = np.array(fs.cov_realised)
            vals2, vecs2 = np.linalg.eigh((c2 + c2.T) / 2)
            root2 = (vecs2 * np.sqrt(np.clip(vals2, 0, None))) @ vecs2.T
            out.append(
                (
                    "max_vol_realised",
                    f"Past yearly swing at most {fs.max_vol:.1%}",
                    cp.norm(root2 @ w, 2) <= fs.max_vol * k,
                )
            )
    if fs.max_turnover is not None and fs.w0 is not None:
        w0 = np.array(fs.w0)
        out.append(
            (
                "turnover",
                f"Turnover at most {fs.max_turnover:.1%}",
                cp.norm1(w - w0 * k) <= fs.max_turnover * k,
            )
        )
    return out


def _active(cons: Labelled) -> list[ActiveConstraint]:
    act: list[ActiveConstraint] = []
    for cid, label, c in cons:
        if cid in ("budget", "long_only", "excess"):
            continue
        d = c.dual_value
        if d is None:
            continue
        val = float(np.max(np.abs(np.atleast_1d(d))))
        if val > ACTIVE_TOL:
            act.append(ActiveConstraint(cid, label, val))
    return act


def _stats(w: Array, mu: Array, cov: Array, rf: float) -> tuple[float, float, float | None]:
    ret = float(mu @ w)
    vol = float(np.sqrt(max(float(w @ cov @ w), 0.0)))
    return ret, vol, ((ret - rf) / vol if vol > 1e-12 else None)


def _clean(w: Any) -> Array:
    x = np.asarray(w, dtype=np.float64).ravel().copy()
    x[np.abs(x) < ZERO_TOL] = 0.0
    s = x.sum()
    out: Array = x / s if abs(s) > 1e-12 else x
    return out


def _psd(cov: Array) -> Any:
    return cp.psd_wrap((cov + cov.T) / 2)


def _solve(prob: Any) -> tuple[str, float | None, int | None, float]:
    t0 = time.perf_counter()
    try:
        with warnings.catch_warnings():
            # "Solution may be inaccurate": the status says so and is kept in the diagnostics.
            warnings.simplefilter("ignore", UserWarning)
            prob.solve(solver=SOLVER)
    except cp.error.SolverError:
        return "solver_error", None, None, (time.perf_counter() - t0) * 1000
    stats = prob.solver_stats
    st = stats.solve_time if stats is not None and stats.solve_time is not None else None
    it = stats.num_iters if stats is not None and stats.num_iters is not None else None
    wall = (time.perf_counter() - t0) * 1000
    return str(prob.status), (st * 1000 if st is not None else None), it, wall


def _turnover_term(fs: FeasibleSet, w: Any) -> Any:
    if fs.turnover_penalty > 0 and fs.w0 is not None:
        return fs.turnover_penalty * cp.norm1(w - np.array(fs.w0))
    return 0


def _finish(  # noqa: PLR0917 - internal helper, called with keywords where it matters
    problem: str,
    label: str,
    prob: Any,
    w: Any,
    cons: Labelled,
    mu: Array,
    cov: Array,
    rf: float,
    reason: str,
    *,
    scale: Any = None,
) -> Solution:
    """Solve, then read weights (divided by `scale` for homogenised problems)."""
    status, st, it, wall = _solve(prob)
    cond = float(np.linalg.cond(cov))
    obj = float(prob.value) if prob.value is not None and np.isfinite(prob.value) else None
    diag = Diagnostics(status, SOLVER, st if st is not None else round(wall, 3), it, obj, [], cond)
    if status in ("infeasible", "infeasible_inaccurate"):
        return Solution(problem, label, "INFEASIBLE", None, None, None, None, diag, reason)
    if status not in ("optimal", "optimal_inaccurate") or w.value is None:
        msg = f"The solver stopped with status {status}."
        return Solution(problem, label, "FAILED", None, None, None, None, diag, msg)
    raw = np.asarray(w.value, dtype=np.float64)
    if scale is not None:
        k = float(scale.value) if scale.value is not None else 0.0
        if k <= 1e-12:
            return Solution(
                problem, label, "FAILED", None, None, None, None, diag, "Degenerate scaling."
            )
        raw = raw / k
    wv = _clean(raw)
    diag.active = _active(cons)
    ret, vol, sh = _stats(wv, mu, cov, rf)
    return Solution(problem, label, "OPTIMAL", wv, ret, vol, sh, diag)


def _problem(objective: Any, cons: Labelled) -> Any:
    return cp.Problem(objective, [c for _, _, c in cons])


# ── LP helper ─────────────────────────────────────────────────────────


def max_return(mu: Array, fs: FeasibleSet) -> float | None:
    """max mu'w over W (frontier range and infeasibility reasons); inf when unbounded."""
    w = cp.Variable(fs.n)
    prob = _problem(cp.Maximize(mu @ w), _labelled(fs, w))
    status, *_ = _solve(prob)
    if status in ("unbounded", "unbounded_inaccurate"):
        return float("inf")
    return float(prob.value) if status in ("optimal", "optimal_inaccurate") else None


# ── Problems ──────────────────────────────────────────────────────────


def min_variance(mu: Array, cov: Array, fs: FeasibleSet, rf: float = 0.0) -> Solution:
    """O1: minimise w'Σw over W (plus the optional turnover penalty)."""
    w = cp.Variable(fs.n)
    cons = _labelled(fs, w)
    prob = _problem(cp.Minimize(cp.quad_form(w, _psd(cov)) + _turnover_term(fs, w)), cons)
    return _finish("O1", "Lowest risk", prob, w, cons, mu, cov, rf, CONFLICT)


def max_sharpe(mu: Array, cov: Array, fs: FeasibleSet, rf: float) -> Solution:
    """O2: tangency portfolio via the homogenised convex reformulation (Cornuéjols & Tütüncü).

    min y'Σy s.t. (mu - rf)'y = 1, 1'y = k, k*l <= y <= k*u, group bounds scaled by k, k >= 0.
    Requires that some feasible portfolio is expected to beat the risk-free rate.
    """
    label = "Best return for the risk"
    best = max_return(mu - rf, fs)
    if best is None:
        return Solution("O2", label, "INFEASIBLE", None, None, None, None, None, CONFLICT)
    if best <= 1e-10:
        reason = (
            "No allowed mix is estimated to earn more than cash (the risk-free rate), "
            "so a best return-for-risk portfolio does not exist."
        )
        return Solution("O2", label, "INFEASIBLE", None, None, None, None, None, reason)
    y = cp.Variable(fs.n)
    k = cp.Variable(nonneg=True)
    cons = _labelled(fs, y, k)
    cons.append(("excess", "Normalisation", (mu - rf) @ y == 1))
    prob = _problem(cp.Minimize(cp.quad_form(y, _psd(cov))), cons)
    return _finish("O2", label, prob, y, cons, mu, cov, rf, CONFLICT, scale=k)


def utility(
    mu: Array, cov: Array, fs: FeasibleSet, risk_aversion: float, rf: float = 0.0
) -> Solution:
    """O3: maximise mu'w - (lambda/2) w'Σw - kappa ||w - w0||_1."""
    if risk_aversion <= 0:
        raise ValueError("risk aversion must be positive")
    w = cp.Variable(fs.n)
    cons = _labelled(fs, w)
    quad = cp.quad_form(w, _psd(cov))
    prob = _problem(cp.Maximize(mu @ w - risk_aversion / 2 * quad - _turnover_term(fs, w)), cons)
    sol = _finish("O3", "Best fit for your profile", prob, w, cons, mu, cov, rf, CONFLICT)
    sol.extra["risk_aversion"] = risk_aversion
    return sol


def target_return(
    mu: Array, cov: Array, fs: FeasibleSet, target: float, rf: float = 0.0
) -> Solution:
    """O4: minimise risk subject to an expected return of at least `target`."""
    w = cp.Variable(fs.n)
    cons = _labelled(fs, w)
    cons.append(("target_return", f"Expected return at least {target:.1%}", mu @ w >= target))
    prob = _problem(cp.Minimize(cp.quad_form(w, _psd(cov))), cons)
    top = max_return(mu, fs)
    reason = CONFLICT
    if top is not None and top < target:
        reason = (
            f"No allowed mix is estimated to return {target:.1%} a year; "
            f"the most is about {top:.1%}."
        )
    sol = _finish("O4", f"Lowest risk for {target:.1%} a year", prob, w, cons, mu, cov, rf, reason)
    sol.extra["target"] = target
    return sol


def target_risk(
    mu: Array, cov: Array, fs: FeasibleSet, target_vol: float, rf: float = 0.0
) -> Solution:
    """O5: maximise expected return subject to volatility at most `target_vol` (SOCP)."""
    w = cp.Variable(fs.n)
    cons = _labelled(fs, w)
    label = f"Yearly swing at most {target_vol:.1%}"
    cons.append(("target_risk", label, cp.quad_form(w, _psd(cov)) <= target_vol**2))
    prob = _problem(cp.Maximize(mu @ w), cons)
    floor = min_variance(mu, cov, fs, rf)
    reason = CONFLICT
    if floor.volatility is not None and floor.volatility > target_vol:
        reason = f"No allowed mix swings less than about {floor.volatility:.1%} a year."
    title = f"Highest return with swings up to {target_vol:.1%}"
    sol = _finish("O5", title, prob, w, cons, mu, cov, rf, reason)
    sol.extra["target"] = target_vol
    return sol


def equal_weight(mu: Array, cov: Array, fs: FeasibleSet, rf: float = 0.0) -> Solution:
    """O9 baseline: 1/n over allowed assets, projected onto W when needed (distance reported)."""
    allowed = [i for i in range(fs.n) if fs.upper[i] > 1e-12]
    e = np.zeros(fs.n)
    if allowed:
        e[allowed] = 1.0 / len(allowed)
    w = cp.Variable(fs.n)
    cons = _labelled(fs, w)
    prob = _problem(cp.Minimize(cp.sum_squares(w - e)), cons)
    sol = _finish("O9", "Equal split", prob, w, cons, mu, cov, rf, CONFLICT)
    if sol.weights is not None:
        sol.extra["projection_distance"] = float(np.abs(sol.weights - e).sum())
    return sol


@dataclass
class FrontierPoint:
    expected_return: float
    volatility: float
    weights: Array


def frontier(
    mu: Array, cov: Array, fs: FeasibleSet, points: int = 30, rf: float = 0.0
) -> list[FrontierPoint]:
    """O7: efficient frontier; O4 on a grid from the O1 return to the maximum return.

    Only the non-dominated part is returned (volatility non-decreasing in return).
    """
    lo = min_variance(mu, cov, fs, rf)
    hi = max_return(mu, fs)
    if (
        lo.status != "OPTIMAL"
        or lo.expected_return is None
        or lo.volatility is None
        or lo.weights is None
        or hi is None
        or not np.isfinite(hi)
    ):
        return []
    out = [FrontierPoint(lo.expected_return, lo.volatility, lo.weights)]
    if hi - lo.expected_return <= 1e-9:
        return out
    for t in np.linspace(lo.expected_return, hi, points)[1:]:
        s = target_return(mu, cov, fs, float(t) - 1e-9, rf)
        if s.weights is None or s.volatility is None or s.expected_return is None:
            continue
        last = out[-1]
        if (
            s.volatility + 1e-9 >= last.volatility
            and s.expected_return > last.expected_return - 1e-12
        ):
            out.append(FrontierPoint(s.expected_return, s.volatility, s.weights))
    return out


@dataclass(frozen=True)
class CapitalMarketLine:
    rf: float
    slope: float  # Sharpe ratio of the tangency portfolio
    tangency_return: float
    tangency_vol: float
    leverage: bool

    def at(self, vol: float) -> float:
        return self.rf + self.slope * vol

    def segment(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """Lending segment from cash to T; with leverage, extended to twice T's volatility."""
        end = self.tangency_vol * (2 if self.leverage else 1)
        return (0.0, self.rf), (end, self.at(end))


def capital_market_line(
    tangency: Solution, rf: float, *, leverage: bool = False
) -> CapitalMarketLine | None:
    """CML (ADR-018). Under constraints this is the line to the constrained tangency portfolio."""
    if tangency.status != "OPTIMAL" or tangency.expected_return is None or not tangency.volatility:
        return None
    slope = (tangency.expected_return - rf) / tangency.volatility
    return CapitalMarketLine(rf, slope, tangency.expected_return, tangency.volatility, leverage)


def two_fund_split(tangency: Solution, rf: float, risk_aversion: float) -> float | None:
    """Tobin (1958): y* = (mu_T - rf) / (lambda * sigma_T^2), clipped to [0, 1] (no leverage)."""
    if tangency.status != "OPTIMAL" or tangency.expected_return is None or not tangency.volatility:
        return None
    y = (tangency.expected_return - rf) / (risk_aversion * tangency.volatility**2)
    return float(min(1.0, max(0.0, y)))


# ── Risk-based allocations (O6, O8): computed on risky assets, then projected onto W ──

MIN_RISKY_VAR = 1e-10  # assets with (near) zero variance, such as cash, carry no risk budget


def _project(  # noqa: PLR0917
    problem: str, label: str, target: Array, mu: Array, cov: Array, fs: FeasibleSet, rf: float
) -> Solution:
    """Closest feasible portfolio to `target` (Euclidean QP); the distance is reported."""
    w = cp.Variable(fs.n)
    cons = _labelled(fs, w)
    prob = _problem(cp.Minimize(cp.sum_squares(w - target)), cons)
    sol = _finish(problem, label, prob, w, cons, mu, cov, rf, CONFLICT)
    sol.extra["target"] = target.tolist()
    if sol.weights is not None:
        sol.extra["projection_distance"] = float(np.abs(sol.weights - target).sum())
    return sol


def risk_parity_weights(cov: Array, budgets: Array | None = None) -> Array:
    """O6 (Spinu 2013): argmin ½yᵀΣy − Σ bᵢ ln yᵢ, y > 0; w = y / 1ᵀy. Risk contributions ∝ b."""
    n = cov.shape[0]
    b = np.full(n, 1.0 / n) if budgets is None else np.asarray(budgets, dtype=np.float64)
    y = cp.Variable(n, pos=True)
    prob = cp.Problem(cp.Minimize(0.5 * cp.quad_form(y, _psd(cov)) - b @ cp.log(y)))
    _solve(prob)
    if y.value is None:
        raise ValueError("risk parity did not converge")
    v = np.asarray(y.value, dtype=np.float64)
    return np.asarray(v / v.sum(), dtype=np.float64)


def risk_parity(mu: Array, cov: Array, fs: FeasibleSet, rf: float = 0.0) -> Solution:
    """O6 equal risk contribution over risky allowed assets, then projected onto W."""
    risky = [i for i in range(fs.n) if fs.upper[i] > 1e-12 and cov[i, i] > MIN_RISKY_VAR]
    target = np.zeros(fs.n)
    if risky:
        target[risky] = risk_parity_weights(cov[np.ix_(risky, risky)])
    sol = _project("O6", "Equal risk contribution", target, mu, cov, fs, rf)
    if sol.weights is not None:
        rc = cov @ sol.weights * sol.weights
        tot = rc.sum()
        sol.extra["risk_shares"] = (rc / tot).tolist() if tot > 0 else [0.0] * fs.n
    return sol


def hrp_weights(cov: Array) -> Array:
    """O8 (López de Prado 2016): single-linkage tree on d = √((1−ρ)/2), quasi-diagonal order,
    recursive bisection with inverse-variance cluster allocation."""
    from scipy.cluster.hierarchy import leaves_list, linkage  # noqa: PLC0415 - local, optional
    from scipy.spatial.distance import squareform  # noqa: PLC0415

    n = cov.shape[0]
    if n == 1:
        return np.ones(1)
    sd = np.sqrt(np.diag(cov))
    corr = np.clip(cov / np.outer(sd, sd), -1.0, 1.0)
    dist = np.sqrt(np.clip((1.0 - corr) / 2.0, 0.0, None))
    np.fill_diagonal(dist, 0.0)
    order = list(leaves_list(linkage(squareform(dist, checks=False), method="single")))

    def cluster_var(idx: list[int]) -> float:
        sub = cov[np.ix_(idx, idx)]
        ivp = 1.0 / np.diag(sub)
        ivp /= ivp.sum()
        return float(ivp @ sub @ ivp)

    w = np.ones(n)
    stack = [order]
    while stack:
        items = stack.pop()
        if len(items) <= 1:
            continue
        half = len(items) // 2
        left, right = items[:half], items[half:]
        vl, vr = cluster_var(left), cluster_var(right)
        alpha = 1.0 - vl / (vl + vr)
        w[left] *= alpha
        w[right] *= 1.0 - alpha
        stack += [left, right]
    return w / w.sum()


def hrp(mu: Array, cov: Array, fs: FeasibleSet, rf: float = 0.0) -> Solution:
    """O8 HRP over risky allowed assets, projected onto W (projection distance reported)."""
    risky = [i for i in range(fs.n) if fs.upper[i] > 1e-12 and cov[i, i] > MIN_RISKY_VAR]
    target = np.zeros(fs.n)
    if risky:
        target[risky] = hrp_weights(cov[np.ix_(risky, risky)])
    return _project("O8", "Hierarchical risk parity", target, mu, cov, fs, rf)
