"""Portfolio allocation as a discrete CSP (Stage A, ADR-017), with honest feasibility semantics.

- The grid model: variables are asset weights in grid units (default 5%), and domains are
  semi-continuous
  ({0} or at least the minimum position) (docs/INTELLIGENCE_DESIGN.md §5.1).
- Statuses (§5.4, review finding F-02):
  - FEASIBLE: a grid solution exists.
  - GRID_INFEASIBLE: the grid has no solution but the continuous constraints are satisfiable.
  - INFEASIBLE: the user's constraints contradict each other whatever the grid.
  - BUDGET_EXHAUSTED: the search budget ran out before a solution or a proof was found.
- Continuous feasibility is decided exactly by a small mixed-integer program (binary "held"
  indicators for cardinality and minimum position) solved with HiGHS through SciPy.
- Explanations: quick checks, a minimal conflict set (QuickXplain, Junker 2004; External) and the
  smallest single-constraint relaxations. Nothing is ever relaxed automatically.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Literal

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from quantara.csp.core import (
    CSP,
    Constraint,
    CountNonzero,
    LinearSum,
    SearchOptions,
    SearchResult,
    Value,
    solve,
)

EPS = 1e-9
MIN_HELD = 1e-4  # a "holding" in the continuous check weighs at least 0.01%
ALLOWED_GRIDS = (0.10, 0.05, 0.025, 0.02, 0.01)


@dataclass(frozen=True)
class Group:
    id: str
    label: str
    members: tuple[str, ...]
    lo: float | None = None
    hi: float | None = None
    source: Literal["policy", "user"] = "user"


@dataclass(frozen=True)
class AllocationSpec:
    assets: tuple[str, ...]
    grid: float = 0.05
    upper: dict[str, float] = field(default_factory=dict)
    lower: dict[str, float] = field(default_factory=dict)
    default_upper: float = 1.0
    min_position: float | None = None
    locked: dict[str, float] = field(default_factory=dict)
    excluded: frozenset[str] = frozenset()
    groups: tuple[Group, ...] = ()
    min_holdings: int | None = None
    max_holdings: int | None = None
    # soft preferences (CSP p7): a cost per assignment
    preferred: frozenset[str] = frozenset()
    current: dict[str, float] = field(default_factory=dict)
    preference_cost: float = 1.0
    turnover_cost: float = 1.0
    relaxable_locks: bool = False

    def __post_init__(self) -> None:
        if len(set(self.assets)) != len(self.assets):
            raise ValueError("duplicate assets")
        if not 1 <= len(self.assets) <= 25:
            raise ValueError("the allocation CSP accepts 1 to 25 candidate assets")
        if not any(abs(self.grid - g) < EPS for g in ALLOWED_GRIDS):
            raise ValueError(f"grid must be one of {ALLOWED_GRIDS}")
        known = set(self.assets)
        for name, keys in (
            ("upper", self.upper),
            ("lower", self.lower),
            ("locked", self.locked),
            ("excluded", self.excluded),
            ("current", self.current),
            ("preferred", self.preferred),
        ):
            extra = set(keys) - known
            if extra:
                raise ValueError(f"{name} references unknown assets: {sorted(extra)}")
        for g in self.groups:
            if set(g.members) - known:
                raise ValueError(f"group {g.id} references unknown assets")


# ── User-level constraints (the unit of explanation) ──────────────────


@dataclass(frozen=True)
class UserConstraint:
    id: str
    kind: Literal[
        "asset_max",
        "asset_min",
        "lock",
        "exclude",
        "group_max",
        "group_min",
        "holdings_min",
        "holdings_max",
        "min_position",
    ]
    label: str
    asset: str | None = None
    group: Group | None = None
    value: float = 0.0
    relaxable: bool = True


def user_constraints(spec: AllocationSpec) -> list[UserConstraint]:
    """Every constraint the user (or their profile policy) imposed, in a stable order."""
    pct = _pct
    out: list[UserConstraint] = []
    for a in spec.assets:
        if a in spec.excluded:
            out.append(UserConstraint(f"exclude:{a}", "exclude", f"Exclude {a}", asset=a))
        if a in spec.locked:
            out.append(
                UserConstraint(
                    f"lock:{a}",
                    "lock",
                    f"Keep {a} at {pct(spec.locked[a])}",
                    asset=a,
                    value=spec.locked[a],
                    relaxable=spec.relaxable_locks,
                )
            )
        u = spec.upper.get(a)
        if u is not None:
            out.append(
                UserConstraint(f"max:{a}", "asset_max", f"{a} at most {pct(u)}", asset=a, value=u)
            )
        lo = spec.lower.get(a)
        if lo is not None and lo > 0:
            out.append(
                UserConstraint(
                    f"min:{a}", "asset_min", f"{a} at least {pct(lo)}", asset=a, value=lo
                )
            )
    for g in spec.groups:
        if g.hi is not None:
            out.append(
                UserConstraint(
                    f"group_max:{g.id}",
                    "group_max",
                    f"{g.label} at most {pct(g.hi)}",
                    group=g,
                    value=g.hi,
                )
            )
        if g.lo is not None and g.lo > 0:
            out.append(
                UserConstraint(
                    f"group_min:{g.id}",
                    "group_min",
                    f"{g.label} at least {pct(g.lo)}",
                    group=g,
                    value=g.lo,
                )
            )
    if spec.min_holdings is not None:
        out.append(
            UserConstraint(
                "holdings_min",
                "holdings_min",
                f"At least {spec.min_holdings} holdings",
                value=spec.min_holdings,
            )
        )
    if spec.max_holdings is not None:
        out.append(
            UserConstraint(
                "holdings_max",
                "holdings_max",
                f"At most {spec.max_holdings} holdings",
                value=spec.max_holdings,
            )
        )
    if spec.min_position:
        out.append(
            UserConstraint(
                "min_position",
                "min_position",
                f"Each holding at least {pct(spec.min_position)}",
                value=spec.min_position,
            )
        )
    return out


def _pct(x: float) -> str:
    return f"{x * 100:.4g}%"


# ── Continuous feasibility (exact, mixed-integer) ─────────────────────


@dataclass
class _Model:
    n: int
    idx: dict[str, int]
    w_lo: np.ndarray
    w_hi: np.ndarray
    rows: list[tuple[np.ndarray, float, float]]
    m: float = 0.0
    k_lo: int = 0
    k_hi: int = 10_000
    force_held: set[int] = field(default_factory=set)


def _model(spec: AllocationSpec, active: Sequence[UserConstraint]) -> _Model:
    n = len(spec.assets)
    idx = {a: i for i, a in enumerate(spec.assets)}
    mdl = _Model(n, idx, np.zeros(n), np.ones(n), [])
    mdl.rows.append((np.r_[np.ones(n), np.zeros(n)], 1.0, 1.0))  # budget (system, never relaxed)
    for c in active:
        i = idx.get(c.asset or "", -1)
        if c.kind == "asset_max":
            mdl.w_hi[i] = min(mdl.w_hi[i], c.value)
        elif c.kind == "asset_min":
            mdl.w_lo[i] = max(mdl.w_lo[i], c.value)
        elif c.kind == "exclude":
            mdl.w_hi[i] = 0.0
        elif c.kind == "lock":
            mdl.w_lo[i] = max(mdl.w_lo[i], c.value)
            mdl.w_hi[i] = min(mdl.w_hi[i], c.value)
        elif c.kind in ("group_max", "group_min") and c.group is not None:
            row = np.zeros(2 * n)
            for a in c.group.members:
                row[idx[a]] = 1.0
            lo, hi = (-np.inf, c.value) if c.kind == "group_max" else (c.value, np.inf)
            mdl.rows.append((row, lo, hi))
        elif c.kind == "holdings_min":
            mdl.k_lo = int(c.value)
        elif c.kind == "holdings_max":
            mdl.k_hi = int(c.value)
        elif c.kind == "min_position":
            mdl.m = c.value
    return mdl


def _milp(
    spec: AllocationSpec, active: Sequence[UserConstraint], objective: np.ndarray | None = None
) -> tuple[bool, float | None]:
    """Feasibility, and optionally the minimum objective, of the continuous constraints.

    Variables are [w, z]: weights and binary "held" indicators.
    """
    mdl = _model(spec, active)
    n = mdl.n
    if np.any(mdl.w_lo > mdl.w_hi + EPS):
        return False, None
    rows = list(mdl.rows)
    for i in range(n):
        # w_i <= hi_i * z_i ; w_i >= max(lo_i, m) * z_i ; lo_i > 0 forces z_i = 1
        r = np.zeros(2 * n)
        r[i], r[n + i] = 1.0, -mdl.w_hi[i]
        rows.append((r, -np.inf, 0.0))
        r = np.zeros(2 * n)
        r[i], r[n + i] = 1.0, -max(mdl.w_lo[i], mdl.m, MIN_HELD)
        rows.append((r, 0.0, np.inf))
    count = np.r_[np.zeros(n), np.ones(n)]
    rows.append((count, float(mdl.k_lo), float(min(mdl.k_hi, n))))
    z_lo = np.array([1.0 if mdl.w_lo[i] > EPS else 0.0 for i in range(n)])
    lb = np.r_[np.zeros(n), z_lo]
    ub = np.r_[mdl.w_hi, np.ones(n)]
    a = np.vstack([r for r, _, _ in rows])
    cons = LinearConstraint(
        a, np.array([lo for _, lo, _ in rows]), np.array([hi for _, _, hi in rows])
    )
    c = objective if objective is not None else np.zeros(2 * n)
    res = milp(
        c,
        constraints=cons,
        integrality=np.r_[np.zeros(n), np.ones(n)],
        bounds=Bounds(lb, ub),
        options={"presolve": True, "time_limit": 10.0},
    )
    if res.status == 0:
        return True, float(res.fun)
    return False, None


def continuous_feasible(
    spec: AllocationSpec, active: Sequence[UserConstraint] | None = None
) -> bool:
    return _milp(spec, user_constraints(spec) if active is None else active)[0]


# ── Quick checks (immediate explanations) ─────────────────────────────


def quick_checks(spec: AllocationSpec) -> list[str]:
    """Cheap contradictions that need no search (docs/INTELLIGENCE_DESIGN.md §5.4 step 1)."""
    msgs: list[str] = []
    locked = sum(spec.locked.values())
    if locked > 1 + EPS:
        msgs.append(f"Kept-fixed holdings add up to {_pct(locked)}, more than 100%.")
    if spec.min_holdings and spec.min_position and spec.min_holdings * spec.min_position > 1 + EPS:
        msgs.append(
            f"{spec.min_holdings} holdings of at least {_pct(spec.min_position)} each need "
            f"{_pct(spec.min_holdings * spec.min_position)}, more than 100%."
        )
    floors = sum(spec.lower.values())
    if floors > 1 + EPS:
        msgs.append(f"Minimum weights add up to {_pct(floors)}, more than 100%.")
    for g in spec.groups:
        if g.hi is None:
            continue
        fixed = sum(spec.locked.get(a, 0.0) for a in g.members)
        if fixed > g.hi + EPS:
            msgs.append(
                f"Kept-fixed holdings in {g.label} total {_pct(fixed)}, above its {_pct(g.hi)} cap."
            )
    available = [
        a
        for a in spec.assets
        if a not in spec.excluded and spec.upper.get(a, spec.default_upper) > EPS
    ]
    if spec.min_holdings and len(available) < spec.min_holdings:
        msgs.append(
            f"Only {len(available)} investments are allowed, "
            f"fewer than the {spec.min_holdings} holdings required."
        )
    caps = sum(min(spec.upper.get(a, spec.default_upper), 1.0) for a in available)
    if caps < 1 - EPS:
        msgs.append(
            f"The allowed investments can hold at most {_pct(caps)} in total, less than 100%."
        )
    return msgs


# ── QuickXplain and relaxations ───────────────────────────────────────


@dataclass
class Relaxation:
    constraint_id: str
    label: str
    current: float
    proposed: float | None
    text: str
    sufficient: bool
    distance: float


def quickxplain(
    spec: AllocationSpec, cons: list[UserConstraint]
) -> tuple[list[UserConstraint], int]:
    """Minimal conflict set (Junker 2004, External).

    Returns the conflict and the number of consistency checks.
    """
    calls = 0

    def consistent(cs: list[UserConstraint]) -> bool:
        nonlocal calls
        calls += 1
        return continuous_feasible(spec, cs)

    def qx(
        background: list[UserConstraint], delta: bool, cs: list[UserConstraint]
    ) -> list[UserConstraint]:
        if delta and not consistent(background):
            return []
        if len(cs) == 1:
            return cs
        k = len(cs) // 2
        c1, c2 = cs[:k], cs[k:]
        d2 = qx(background + c1, bool(c1), c2)
        d1 = qx(background + d2, bool(d2), c1)
        return d1 + d2

    if not cons or consistent(cons):
        return [], calls
    return qx([], False, cons), calls


def relaxations(  # noqa: PLR0912, PLR0915 - one branch per constraint kind
    spec: AllocationSpec, cons: list[UserConstraint], conflict: list[UserConstraint]
) -> list[Relaxation]:
    """Smallest change to each conflicting constraint that, on its own, restores feasibility.

    Ranking distance (Quantara assumption): weight changes in percentage points; one holding of
    cardinality counts as one grid step.
    """
    n = len(spec.assets)
    out: list[Relaxation] = []
    for c in conflict:
        if not c.relaxable:
            continue
        rest = [x for x in cons if x.id != c.id]
        obj = np.zeros(2 * n)
        sense = 1.0
        if c.kind in ("asset_max", "asset_min") and c.asset:
            obj[spec.assets.index(c.asset)] = 1.0
            sense = 1.0 if c.kind == "asset_max" else -1.0
        elif c.kind in ("group_max", "group_min") and c.group:
            for a in c.group.members:
                obj[spec.assets.index(a)] = 1.0
            sense = 1.0 if c.kind == "group_max" else -1.0
        elif c.kind in ("holdings_min", "holdings_max"):
            obj[n:] = 1.0
            sense = -1.0 if c.kind == "holdings_min" else 1.0
        if c.kind in ("exclude", "lock"):
            ok = continuous_feasible(spec, rest)
            verb = "Allow" if c.kind == "exclude" else "Unlock"
            out.append(Relaxation(c.id, c.label, c.value, None, f"{verb} {c.asset}", ok, 0.05))
            continue
        if c.kind == "min_position":
            lo, hi = 0.0, c.value
            if not continuous_feasible(spec, [*rest, replace(c, value=lo)]):
                out.append(
                    Relaxation(
                        c.id,
                        c.label,
                        c.value,
                        None,
                        "Removing the minimum position is not enough on its own",
                        False,
                        1.0,
                    )
                )
                continue
            for _ in range(20):
                mid = (lo + hi) / 2
                if continuous_feasible(spec, [*rest, replace(c, value=mid)]):
                    lo = mid
                else:
                    hi = mid
            new = math.floor(lo * 1000) / 1000
            out.append(
                Relaxation(
                    c.id,
                    c.label,
                    c.value,
                    new,
                    f"Lower the minimum position from {_pct(c.value)} to {_pct(new)}",
                    True,
                    c.value - new,
                )
            )
            continue
        ok, best = _milp(spec, rest, sense * obj)
        if not ok or best is None:
            out.append(
                Relaxation(
                    c.id,
                    c.label,
                    c.value,
                    None,
                    f"Changing “{c.label}” alone does not resolve the conflict",
                    False,
                    1.0,
                )
            )
            continue
        val = sense * best
        if c.kind in ("holdings_min", "holdings_max"):
            new = float(round(val))
            low = c.kind == "holdings_min"
            text = (
                f"{'Lower' if low else 'Raise'} the {'minimum' if low else 'maximum'} "
                f"number of holdings from {int(c.value)} to {int(new)}"
            )
            dist = abs(new - c.value) * spec.grid
        else:
            new = (
                math.ceil(val * 1000 - 1e-6) / 1000
                if sense > 0
                else math.floor(val * 1000 + 1e-6) / 1000
            )
            what = c.asset or (c.group.label if c.group else "")
            verb = "Raise" if sense > 0 else "Lower"
            kind = "cap" if sense > 0 else "minimum"
            text = f"{verb} the {kind} on {what} from {_pct(c.value)} to {_pct(new)}"
            dist = abs(new - c.value)
        ok_new = continuous_feasible(spec, [*rest, replace(c, value=new)])
        out.append(Relaxation(c.id, c.label, c.value, new, text, ok_new, dist))
    out.sort(key=lambda r: (not r.sufficient, r.distance))
    return out


# ── Grid CSP ──────────────────────────────────────────────────────────


def build_csp(spec: AllocationSpec) -> CSP:
    g = spec.grid
    total = round(1 / g)
    cons: list[Constraint] = [LinearSum(spec.assets, total, total, "budget")]
    domains: dict[str, list[Value]] = {}
    costs: dict[str, dict[Value, float]] = {}
    for a in spec.assets:
        if a in spec.excluded:
            domains[a] = [0]
        elif a in spec.locked:
            u = spec.locked[a] / g
            domains[a] = (
                [round(u)] if abs(u - round(u)) < 1e-6 else []
            )  # off-grid lock: no grid value
        else:
            lo = spec.lower.get(a, 0.0)
            hi = min(spec.upper.get(a, spec.default_upper), 1.0)
            first = max(lo, spec.min_position or 0.0, g)
            values: list[Value] = [] if lo > EPS else [0]
            values += list(range(math.ceil(first / g - 1e-9), math.floor(hi / g + 1e-9) + 1))
            domains[a] = values
        cur = spec.current.get(a, 0.0)
        cost: dict[Value, float] = {}
        for v in domains[a]:
            units = v if isinstance(v, int) else 0
            c = spec.turnover_cost * abs(units * g - cur) if spec.current else 0.0
            if a in spec.preferred and units == 0:
                c += spec.preference_cost
            if c:
                cost[v] = round(c, 10)
        if cost:
            costs[a] = cost
    for grp in spec.groups:
        lo = math.ceil((grp.lo or 0.0) / g - 1e-9)
        hi = math.floor((grp.hi if grp.hi is not None else 1.0) / g + 1e-9)
        cons.append(LinearSum(grp.members, lo, hi, f"group:{grp.id}"))
    if spec.min_holdings is not None or spec.max_holdings is not None:
        cons.append(
            CountNonzero(
                spec.assets,
                spec.min_holdings or 0,
                spec.max_holdings or len(spec.assets),
                "holdings",
            )
        )
    return CSP(list(spec.assets), domains, cons, costs)


AllocationStatus = Literal["FEASIBLE", "GRID_INFEASIBLE", "INFEASIBLE", "BUDGET_EXHAUSTED"]


@dataclass
class AllocationResult:
    status: AllocationStatus
    weights: dict[str, float] | None
    search: SearchResult
    quick: list[str]
    conflict: list[UserConstraint]
    relaxations: list[Relaxation]
    explanation_checks: int
    message: str


def solve_allocation(
    spec: AllocationSpec,
    algorithm: str = "A5",
    options: SearchOptions | None = None,
    *,
    seed: int = 0,
) -> AllocationResult:
    csp = build_csp(spec)
    res = solve(csp, algorithm, options, seed=seed)
    if res.status == "SOLVED" and res.solution is not None:
        w = {a: int(res.solution[a]) * spec.grid for a in spec.assets}
        return AllocationResult(
            "FEASIBLE", w, res, [], [], [], 0, "A grid solution satisfies every constraint."
        )
    cons = user_constraints(spec)
    if continuous_feasible(spec, cons):
        if res.status == "BUDGET_EXHAUSTED":
            return AllocationResult(
                "BUDGET_EXHAUSTED",
                None,
                res,
                [],
                [],
                [],
                0,
                "The search budget ran out before a grid solution was found; "
                "the constraints themselves are satisfiable.",
            )
        return AllocationResult(
            "GRID_INFEASIBLE",
            None,
            res,
            [],
            [],
            [],
            0,
            f"No combination on the {_pct(spec.grid)} grid works, but the constraints are "
            "satisfiable with finer weights. Try a finer grid or continuous optimisation.",
        )
    quick = quick_checks(spec)
    conflict, calls = quickxplain(spec, cons)
    relax = relaxations(spec, cons, conflict)
    labels = "; ".join(c.label for c in conflict)
    return AllocationResult(
        "INFEASIBLE",
        None,
        res,
        quick,
        conflict,
        relax,
        calls,
        f"These constraints cannot all hold together: {labels}.",
    )
