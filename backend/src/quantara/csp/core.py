"""Generic finite-domain CSP engine with instrumented search (pure; no I/O).

Course anchors (references/Weeks 12-13-ICS 487-Constraint Satisfaction Problem.pdf):
- formal model <X, D, C> and terminology: p4-5; unary/binary/n-ary and soft constraints: p7
- generate-and-test: p8, p29; chronological backtracking (CSP-BACKTRACKING): p46-48
- MRV p50, degree p51, least-constraining value p52, forward checking p53-57
- node consistency p60; arc consistency p78-84; local search (min-conflicts) p85-87

External (labelled in docs/COURSE_TRACEABILITY.md): AC-3 queue algorithm (Russell & Norvig
section 6.2), bounds reasoning for n-ary linear constraints, branch-and-bound on soft cost.

The model is deliberately small and explicit so that every pruning step can be traced and shown.
"""

from __future__ import annotations

import itertools
import random
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

Value = int | str
Assignment = dict[str, Value]
Domains = dict[str, list[Value]]


class _Counter:
    """Shared check counter so constraints can report the work they do."""

    def __init__(self) -> None:
        self.checks = 0


# ── Constraints ───────────────────────────────────────────────────────


class Constraint:
    """Base class. Subclasses implement partial-assignment checks and domain revision."""

    name: str
    scope: tuple[str, ...]
    kind: str = "n-ary"

    def violated(
        self, a: Mapping[str, Value], domains: Mapping[str, Sequence[Value]], ctr: _Counter
    ) -> bool:
        """True when no completion of `a` (within `domains`) can satisfy the constraint."""
        raise NotImplementedError

    def revise(
        self,
        a: Mapping[str, Value],
        domains: Mapping[str, Sequence[Value]],
        var: str,
        ctr: _Counter,
    ) -> list[Value]:
        """Values of unassigned `var` with no support given `a` and the other domains."""
        raise NotImplementedError

    def violation(self, a: Mapping[str, Value]) -> float:
        """Degree of violation of a complete assignment (0 when satisfied); used by local search."""
        raise NotImplementedError

    def describe(self) -> str:
        return self.name


@dataclass(eq=False)
class Unary(Constraint):
    var: str
    pred: Callable[[Value], bool]
    name: str
    kind: str = "unary"

    def __post_init__(self) -> None:
        self.scope = (self.var,)

    def violated(
        self, a: Mapping[str, Value], domains: Mapping[str, Sequence[Value]], ctr: _Counter
    ) -> bool:
        if self.var not in a:
            return False
        ctr.checks += 1
        return not self.pred(a[self.var])

    def revise(
        self,
        a: Mapping[str, Value],
        domains: Mapping[str, Sequence[Value]],
        var: str,
        ctr: _Counter,
    ) -> list[Value]:
        out = []
        for v in domains[var]:
            ctr.checks += 1
            if not self.pred(v):
                out.append(v)
        return out

    def violation(self, a: Mapping[str, Value]) -> float:
        return 0.0 if self.pred(a[self.var]) else 1.0


@dataclass(eq=False)
class Binary(Constraint):
    x: str
    y: str
    rel: Callable[[Value, Value], bool]
    name: str
    kind: str = "binary"

    def __post_init__(self) -> None:
        self.scope = (self.x, self.y)

    def _ok(self, var: str, v: Value, w: Value) -> bool:
        return self.rel(v, w) if var == self.x else self.rel(w, v)

    def violated(
        self, a: Mapping[str, Value], domains: Mapping[str, Sequence[Value]], ctr: _Counter
    ) -> bool:
        if self.x in a and self.y in a:
            ctr.checks += 1
            return not self.rel(a[self.x], a[self.y])
        return False

    def revise(
        self,
        a: Mapping[str, Value],
        domains: Mapping[str, Sequence[Value]],
        var: str,
        ctr: _Counter,
    ) -> list[Value]:
        other = self.y if var == self.x else self.x
        support = [a[other]] if other in a else list(domains[other])
        out = []
        for v in domains[var]:
            found = False
            for w in support:
                ctr.checks += 1
                if self._ok(var, v, w):
                    found = True
                    break
            if not found:
                out.append(v)
        return out

    def violation(self, a: Mapping[str, Value]) -> float:
        return 0.0 if self.rel(a[self.x], a[self.y]) else 1.0


def _num(v: Value) -> int:
    if not isinstance(v, int):
        raise TypeError("numeric constraint applied to a non-integer value")
    return v


@dataclass(eq=False)
class LinearSum(Constraint):
    """lo <= sum(x_i) <= hi over integer variables.

    Uses bounds reasoning (External: Russell & Norvig 6.2.5).
    """

    vars: tuple[str, ...]
    lo: int
    hi: int
    name: str
    kind: str = "sum"

    def __post_init__(self) -> None:
        self.scope = self.vars

    def _bounds(
        self, a: Mapping[str, Value], domains: Mapping[str, Sequence[Value]], skip: str | None
    ) -> tuple[int, int, bool]:
        s_min = s_max = 0
        empty = False
        for v in self.vars:
            if v == skip:
                continue
            if v in a:
                x = _num(a[v])
                s_min += x
                s_max += x
            else:
                d = domains[v]
                if not d:
                    empty = True
                    continue
                s_min += min(_num(x) for x in d)
                s_max += max(_num(x) for x in d)
        return s_min, s_max, empty

    def violated(
        self, a: Mapping[str, Value], domains: Mapping[str, Sequence[Value]], ctr: _Counter
    ) -> bool:
        if not any(v in a for v in self.vars):
            return False
        ctr.checks += 1
        s_min, s_max, empty = self._bounds(a, domains, None)
        return empty or s_min > self.hi or s_max < self.lo

    def revise(
        self,
        a: Mapping[str, Value],
        domains: Mapping[str, Sequence[Value]],
        var: str,
        ctr: _Counter,
    ) -> list[Value]:
        r_min, r_max, empty = self._bounds(a, domains, var)
        if empty:
            return []
        out = []
        for v in domains[var]:
            ctr.checks += 1
            x = _num(v)
            if r_min + x > self.hi or r_max + x < self.lo:
                out.append(v)
        return out

    def violation(self, a: Mapping[str, Value]) -> float:
        s = sum(_num(a[v]) for v in self.vars)
        return float(max(0, s - self.hi, self.lo - s))

    def describe(self) -> str:
        return f"{self.name}: {self.lo} <= sum <= {self.hi}"


@dataclass(eq=False)
class CountNonzero(Constraint):
    """lo <= |{i : x_i != 0}| <= hi (cardinality)."""

    vars: tuple[str, ...]
    lo: int
    hi: int
    name: str
    kind: str = "count"

    def __post_init__(self) -> None:
        self.scope = self.vars

    def _bounds(
        self, a: Mapping[str, Value], domains: Mapping[str, Sequence[Value]], skip: str | None
    ) -> tuple[int, int]:
        c_min = c_max = 0
        for v in self.vars:
            if v == skip:
                continue
            if v in a:
                nz = a[v] != 0
                c_min += nz
                c_max += nz
            else:
                d = domains[v]
                c_min += bool(d) and all(x != 0 for x in d)
                c_max += any(x != 0 for x in d)
        return c_min, c_max

    def violated(
        self, a: Mapping[str, Value], domains: Mapping[str, Sequence[Value]], ctr: _Counter
    ) -> bool:
        if not any(v in a for v in self.vars):
            return False
        ctr.checks += 1
        c_min, c_max = self._bounds(a, domains, None)
        return c_min > self.hi or c_max < self.lo

    def revise(
        self,
        a: Mapping[str, Value],
        domains: Mapping[str, Sequence[Value]],
        var: str,
        ctr: _Counter,
    ) -> list[Value]:
        r_min, r_max = self._bounds(a, domains, var)
        out = []
        for v in domains[var]:
            ctr.checks += 1
            nz = int(v != 0)
            if r_min + nz > self.hi or r_max + nz < self.lo:
                out.append(v)
        return out

    def violation(self, a: Mapping[str, Value]) -> float:
        c = sum(a[v] != 0 for v in self.vars)
        return float(max(0, c - self.hi, self.lo - c))

    def describe(self) -> str:
        return f"{self.name}: {self.lo} <= holdings <= {self.hi}"


def all_different(variables: Sequence[str], prefix: str = "alldiff") -> list[Constraint]:
    """Alldiff (CSP p24) expanded into pairwise binary inequalities."""
    return [
        Binary(x, y, lambda v, w: v != w, f"{prefix}({x},{y})")
        for x, y in itertools.combinations(variables, 2)
    ]


# ── Problem ───────────────────────────────────────────────────────────


@dataclass
class CSP:
    variables: list[str]
    domains: Domains
    constraints: list[Constraint]
    costs: dict[str, dict[Value, float]] = field(
        default_factory=dict
    )  # soft, per assignment (CSP p7)
    labels: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        unknown = {v for c in self.constraints for v in c.scope} - set(self.variables)
        if unknown:
            raise ValueError(f"constraints reference unknown variables: {sorted(unknown)}")
        self.by_var: dict[str, list[Constraint]] = {v: [] for v in self.variables}
        for c in self.constraints:
            for v in c.scope:
                self.by_var[v].append(c)

    def neighbours(self, var: str) -> set[str]:
        return {u for c in self.by_var[var] for u in c.scope if u != var}

    def cost(self, a: Mapping[str, Value]) -> float:
        return sum(self.costs.get(v, {}).get(x, 0.0) for v, x in a.items())

    def is_solution(self, a: Mapping[str, Value]) -> bool:
        return len(a) == len(self.variables) and all(c.violation(a) == 0 for c in self.constraints)


# ── Results and trace ─────────────────────────────────────────────────

Status = Literal["SOLVED", "NO_SOLUTION", "BUDGET_EXHAUSTED"]


@dataclass
class Counters:
    nodes: int = 0
    checks: int = 0
    backtracks: int = 0
    pruned: int = 0
    max_depth: int = 0
    solutions: int = 0
    time_ms: float = 0.0


@dataclass
class TraceNode:
    id: int
    parent: int | None
    depth: int
    var: str
    value: Value
    outcome: str  # consistent | violation | wipeout | bound | solution
    reason: str  # why this variable was chosen (MRV/degree/static)
    pruned: list[tuple[str, list[Value]]] = field(default_factory=list)
    failed: str | None = None


@dataclass
class SearchResult:
    algorithm: str
    status: Status
    solution: Assignment | None
    solutions: list[Assignment]
    counters: Counters
    tree: list[TraceNode]
    tree_truncated: bool
    cost: float | None = None
    optimal: bool | None = None
    budget_hit: bool = False
    preprocessing: list[tuple[str, list[Value]]] = field(default_factory=list)


@dataclass(frozen=True)
class SearchOptions:
    variable_order: Literal["static", "mrv"] = "static"
    value_order: Literal["domain", "lcv", "cost"] = "domain"
    inference: Literal["none", "fc", "mac"] = "none"
    branch_and_bound: bool = False
    max_solutions: int = 1
    max_nodes: int = 200_000
    max_ms: float = 10_000.0
    trace_limit: int = 5_000


ALGORITHMS: dict[str, tuple[str, SearchOptions | None]] = {
    "A0": ("Generate and test (CSP p8, p29)", None),
    "A1": ("Chronological backtracking (CSP p46-48)", SearchOptions()),
    "A2": (
        "Backtracking + MRV, degree tie-break (CSP p50-51)",
        SearchOptions(variable_order="mrv"),
    ),
    "A3": (
        "Backtracking + MRV + LCV (CSP p52)",
        SearchOptions(variable_order="mrv", value_order="lcv"),
    ),
    "A4": ("Backtracking + forward checking (CSP p53-57)", SearchOptions(inference="fc")),
    "A5": (
        "Forward checking + MRV + LCV (CSP p49-54)",
        SearchOptions(variable_order="mrv", value_order="lcv", inference="fc"),
    ),
    "A6": (
        "Maintaining arc consistency + MRV + LCV (CSP p78-84; AC-3 External)",
        SearchOptions(variable_order="mrv", value_order="lcv", inference="mac"),
    ),
    "A7": ("Min-conflicts local search (CSP p85-87)", None),
    "A8": (
        "Branch and bound on soft cost over FC + MRV (External)",
        SearchOptions(
            variable_order="mrv", value_order="cost", inference="fc", branch_and_bound=True
        ),
    ),
}


class _BudgetError(Exception):
    pass


# ── Propagation (exposed for lecture reproductions and tests) ─────────


def node_consistency(
    csp: CSP, ctr: _Counter | None = None
) -> tuple[Domains, list[tuple[str, list[Value]]]]:
    """Remove values that violate unary constraints (CSP p60: 1-consistency)."""
    ctr = ctr or _Counter()
    domains = {v: list(d) for v, d in csp.domains.items()}
    pruned: list[tuple[str, list[Value]]] = []
    for c in csp.constraints:
        if isinstance(c, Unary):
            bad = c.revise({}, domains, c.var, ctr)
            if bad:
                domains[c.var] = [x for x in domains[c.var] if x not in bad]
                pruned.append((c.var, bad))
    return domains, pruned


def forward_check(
    csp: CSP, a: Mapping[str, Value], domains: Domains, var: str, ctr: _Counter | None = None
) -> tuple[Domains, list[tuple[str, list[Value]]], tuple[str, str] | None]:
    """After assigning `var`, delete unsupported values from connected unassigned variables.

    Course anchor: CSP p54.

    Returns new domains, pruned values, and (variable, constraint) of the first wipe-out, if any.
    """
    ctr = ctr or _Counter()
    d = {k: list(v) for k, v in domains.items()}
    d[var] = [a[var]]
    pruned: list[tuple[str, list[Value]]] = []
    for c in csp.by_var[var]:
        for other in c.scope:
            if other in a:
                continue
            bad = c.revise(a, d, other, ctr)
            if bad:
                d[other] = [x for x in d[other] if x not in bad]
                pruned.append((other, bad))
                if not d[other]:
                    return d, pruned, (other, c.name)
    return d, pruned, None


def arc_consistency(
    csp: CSP,
    a: Mapping[str, Value],
    domains: Domains,
    queue: Iterable[Constraint] | None = None,
    ctr: _Counter | None = None,
) -> tuple[Domains, list[tuple[str, list[Value]]], tuple[str, str] | None]:
    """AC-3-style propagation to a fixpoint (binary arcs, plus bounds consistency on n-ary sums).

    Concept and trace: CSP p78-84. Queue algorithm: External (Russell & Norvig 6.2).
    """
    ctr = ctr or _Counter()
    d = {k: list(v) for k, v in domains.items()}
    for v, x in a.items():
        d[v] = [x]
    q: list[Constraint] = list(queue) if queue is not None else list(csp.constraints)
    in_q = set(map(id, q))
    pruned: list[tuple[str, list[Value]]] = []
    while q:
        c = q.pop(0)
        in_q.discard(id(c))
        for other in c.scope:
            if other in a:
                continue
            bad = c.revise(a, d, other, ctr)
            if not bad:
                continue
            d[other] = [x for x in d[other] if x not in bad]
            pruned.append((other, bad))
            if not d[other]:
                return d, pruned, (other, c.name)
            for c2 in csp.by_var[other]:
                if c2 is not c and id(c2) not in in_q:
                    q.append(c2)
                    in_q.add(id(c2))
    return d, pruned, None


# ── Systematic search (A1-A6, A8) ─────────────────────────────────────


class _Search:
    def __init__(self, csp: CSP, opts: SearchOptions, algorithm: str) -> None:
        self.csp = csp
        self.o = opts
        self.algorithm = algorithm
        self.ctr = _Counter()
        self.c = Counters()
        self.tree: list[TraceNode] = []
        self.truncated = False
        self.solutions: list[Assignment] = []
        self.best_cost = float("inf")
        self.best: Assignment | None = None
        self.t0 = time.perf_counter()
        self.static_domains: Domains = {}
        self.budget_hit = False

    # bookkeeping
    def _trace(self, node: TraceNode) -> None:
        if len(self.tree) < self.o.trace_limit:
            self.tree.append(node)
        else:
            self.truncated = True

    def _tick(self) -> None:
        self.c.nodes += 1
        if (
            self.c.nodes > self.o.max_nodes
            or (time.perf_counter() - self.t0) * 1000 > self.o.max_ms
        ):
            raise _BudgetError

    # heuristics
    def _legal(self, var: str, a: Assignment, domains: Domains) -> list[Value]:
        if self.o.inference != "none":
            return domains[var]
        out = []
        for x in domains[var]:
            a[var] = x
            if not any(c.violated(a, self.static_domains, self.ctr) for c in self.csp.by_var[var]):
                out.append(x)
            del a[var]
        return out

    def _select(self, a: Assignment, domains: Domains) -> tuple[str, str]:
        unassigned = [v for v in self.csp.variables if v not in a]
        if self.o.variable_order == "static":
            return unassigned[0], "static order"
        sizes = {v: len(self._legal(v, a, domains)) for v in unassigned}

        def degree(v: str) -> int:
            return sum(1 for c in self.csp.by_var[v] if any(u != v and u not in a for u in c.scope))

        best = min(unassigned, key=lambda v: (sizes[v], -degree(v)))
        ties = [v for v in unassigned if sizes[v] == sizes[best]]
        why = f"MRV: {sizes[best]} value(s) left"
        if len(ties) > 1:
            why += f"; degree {degree(best)} breaks a {len(ties)}-way tie"
        return best, why

    def _order(self, var: str, a: Assignment, domains: Domains) -> list[Value]:
        values = list(domains[var])
        if self.o.value_order == "cost":
            cost = self.csp.costs.get(var, {})
            return sorted(values, key=lambda x: cost.get(x, 0.0))
        if self.o.value_order != "lcv":
            return values
        nbrs = [u for u in self.csp.neighbours(var) if u not in a]

        def flexibility(x: Value) -> int:
            a[var] = x
            d, _, wipe = forward_check(self.csp, a, domains, var, self.ctr)
            del a[var]
            return -1 if wipe else sum(len(d[u]) for u in nbrs)

        scores = {x: flexibility(x) for x in values}
        return sorted(values, key=lambda x: -scores[x])  # stable: domain order breaks ties

    def _bound(self, a: Assignment, domains: Domains) -> float:
        lb = self.csp.cost(a)
        for v in self.csp.variables:
            if v not in a and self.csp.costs.get(v):
                lb += min(self.csp.costs[v].get(x, 0.0) for x in domains[v])
        return lb

    # main loop
    def run(self) -> SearchResult:
        self.ctr.checks = 0
        domains, pre = node_consistency(self.csp, self.ctr)
        self.static_domains = domains
        self.c.pruned += sum(len(b) for _, b in pre)
        complete = True
        try:
            ok = all(domains[v] for v in self.csp.variables)
            if ok and self.o.inference == "mac":
                domains, pr, wipe = arc_consistency(self.csp, {}, domains, ctr=self.ctr)
                pre += pr
                self.c.pruned += sum(len(b) for _, b in pr)
                ok = wipe is None
            if ok:
                self._search({}, domains, 0, None)
        except _BudgetError:
            complete = False
            self.budget_hit = True
        self.c.checks = self.ctr.checks
        self.c.solutions = len(self.solutions)
        self.c.time_ms = round((time.perf_counter() - self.t0) * 1000, 3)
        if self.o.branch_and_bound:
            sol = self.best
            status: Status = (
                "SOLVED" if sol else ("NO_SOLUTION" if complete else "BUDGET_EXHAUSTED")
            )
            return SearchResult(
                self.algorithm,
                status,
                sol,
                [sol] if sol else [],
                self.c,
                self.tree,
                self.truncated,
                cost=self.best_cost if sol else None,
                optimal=complete if sol else None,
                budget_hit=self.budget_hit,
                preprocessing=pre,
            )
        sol = self.solutions[0] if self.solutions else None
        status = "SOLVED" if sol else ("NO_SOLUTION" if complete else "BUDGET_EXHAUSTED")
        return SearchResult(
            self.algorithm,
            status,
            sol,
            self.solutions,
            self.c,
            self.tree,
            self.truncated,
            cost=self.csp.cost(sol) if sol and self.csp.costs else None,
            budget_hit=self.budget_hit,
            preprocessing=pre,
        )

    def _search(self, a: Assignment, domains: Domains, depth: int, parent: int | None) -> bool:  # noqa: PLR0912
        """Return True to stop the whole search (enough solutions found)."""
        if len(a) == len(self.csp.variables):
            return self._record(a)
        var, why = self._select(a, domains)
        for x in self._order(var, a, domains):
            self._tick()
            node_id = self.c.nodes
            self.c.max_depth = max(self.c.max_depth, depth + 1)
            a[var] = x
            node = TraceNode(node_id, parent, depth + 1, var, x, "consistent", why)
            child = domains
            failed: str | None = None
            if self.o.inference == "none":
                for c in self.csp.by_var[var]:
                    if c.violated(a, self.static_domains, self.ctr):
                        failed = c.name
                        break
                if failed:
                    node.outcome, node.failed = "violation", failed
            else:
                # The new value itself must satisfy its constraints: forward checking only prunes
                # *other* variables, so a constraint whose scope is just `var` (a one-member group
                # minimum) or whose other variables are all assigned would otherwise go unchecked.
                for c in self.csp.by_var[var]:
                    if c.violated(a, domains, self.ctr):
                        failed = c.name
                        break
                if failed:
                    node.outcome, node.failed = "violation", failed
                    self._trace(node)
                    del a[var]
                    continue
                if self.o.inference == "fc":
                    child, pr, wipe = forward_check(self.csp, a, domains, var, self.ctr)
                else:
                    child = {k: list(v) for k, v in domains.items()}
                    child[var] = [x]
                    child, pr, wipe = arc_consistency(
                        self.csp, a, child, queue=self.csp.by_var[var], ctr=self.ctr
                    )
                node.pruned = pr
                self.c.pruned += sum(len(b) for _, b in pr)
                if wipe:
                    node.outcome, node.failed = "wipeout", f"{wipe[0]} emptied by {wipe[1]}"
                    failed = node.failed
            if not failed and self.o.branch_and_bound and self._bound(a, child) >= self.best_cost:
                node.outcome, failed = "bound", "cost bound"
            if not failed and len(a) == len(self.csp.variables):
                node.outcome = "solution"
            self._trace(node)
            if not failed and self._search(a, child, depth + 1, node_id):
                del a[var]
                return True
            del a[var]
        self.c.backtracks += 1
        return False

    def _record(self, a: Assignment) -> bool:
        sol = dict(a)
        if self.o.branch_and_bound:
            cost = self.csp.cost(sol)
            if cost < self.best_cost:
                self.best_cost, self.best = cost, sol
                self.solutions = [sol]
            return False  # keep searching for a cheaper one
        self.solutions.append(sol)
        return len(self.solutions) >= self.o.max_solutions


def solve(
    csp: CSP, algorithm: str = "A5", options: SearchOptions | None = None, *, seed: int = 0
) -> SearchResult:
    """Solve with one of the named algorithms A0-A8 (see ALGORITHMS)."""
    if algorithm not in ALGORITHMS:
        raise ValueError(f"unknown algorithm {algorithm}")
    base = ALGORITHMS[algorithm][1]
    if algorithm == "A0":
        return generate_and_test(csp, options or SearchOptions())
    if algorithm == "A7":
        return min_conflicts(csp, options or SearchOptions(), seed=seed)
    assert base is not None
    opts = options or base
    if options is not None:  # keep the algorithm's defining heuristics, take budgets from options
        opts = SearchOptions(
            variable_order=base.variable_order,
            value_order=base.value_order,
            inference=base.inference,
            branch_and_bound=base.branch_and_bound,
            max_solutions=options.max_solutions,
            max_nodes=options.max_nodes,
            max_ms=options.max_ms,
            trace_limit=options.trace_limit,
        )
    return _Search(csp, opts, algorithm).run()


# ── A0 and A7 ─────────────────────────────────────────────────────────


def generate_and_test(csp: CSP, opts: SearchOptions) -> SearchResult:
    """Enumerate complete assignments and test each (CSP p8). Exponential; for teaching only."""
    t0 = time.perf_counter()
    c = Counters()
    sols: list[Assignment] = []
    complete = True
    for values in itertools.product(*(csp.domains[v] for v in csp.variables)):
        c.nodes += 1
        if c.nodes > opts.max_nodes or (time.perf_counter() - t0) * 1000 > opts.max_ms:
            complete = False
            break
        a = dict(zip(csp.variables, values, strict=True))
        ok = True
        for con in csp.constraints:
            c.checks += 1
            if con.violation(a) > 0:
                ok = False
                break
        if ok:
            sols.append(a)
            if len(sols) >= opts.max_solutions:
                break
    c.solutions = len(sols)
    c.max_depth = len(csp.variables)
    c.time_ms = round((time.perf_counter() - t0) * 1000, 3)
    status: Status = "SOLVED" if sols else ("NO_SOLUTION" if complete else "BUDGET_EXHAUSTED")
    return SearchResult(
        "A0", status, sols[0] if sols else None, sols, c, [], False, budget_hit=not complete
    )


def min_conflicts(
    csp: CSP,
    opts: SearchOptions,
    *,
    seed: int = 0,
    restarts: int = 5,
    initial: Assignment | None = None,
) -> SearchResult:
    """Min-conflicts local search with random restarts (CSP p85-87).

    Incomplete: it can find solutions but can never prove that none exist, so a failure is reported
    as BUDGET_EXHAUSTED, never as NO_SOLUTION.
    """
    rng = random.Random(seed)  # noqa: S311 - search randomisation, not security
    t0 = time.perf_counter()
    c = Counters()
    domains, _ = node_consistency(csp)
    if not all(domains[v] for v in csp.variables):
        c.time_ms = round((time.perf_counter() - t0) * 1000, 3)
        return SearchResult("A7", "BUDGET_EXHAUSTED", None, [], c, [], False, budget_hit=True)
    steps_per_restart = max(1, opts.max_nodes // max(1, restarts))
    for r in range(restarts):
        a = (
            dict(initial)
            if (initial and r == 0)
            else {v: rng.choice(domains[v]) for v in csp.variables}
        )
        for _ in range(steps_per_restart):
            if (time.perf_counter() - t0) * 1000 > opts.max_ms:
                break
            conflicted = []
            for v in csp.variables:
                for con in csp.by_var[v]:
                    c.checks += 1
                    if con.violation(a) > 0:
                        conflicted.append(v)
                        break
            if not conflicted:
                c.solutions = 1
                c.time_ms = round((time.perf_counter() - t0) * 1000, 3)
                return SearchResult("A7", "SOLVED", dict(a), [dict(a)], c, [], False)
            c.nodes += 1
            var = rng.choice(conflicted)
            scores: list[tuple[float, Value]] = []
            for x in domains[var]:
                a[var] = x
                total = 0.0
                for con in csp.by_var[var]:
                    c.checks += 1
                    total += con.violation(a)
                scores.append((total, x))
            low = min(s for s, _ in scores)
            a[var] = rng.choice([x for s, x in scores if s == low])
        c.backtracks += 1  # a restart
    c.time_ms = round((time.perf_counter() - t0) * 1000, 3)
    return SearchResult("A7", "BUDGET_EXHAUSTED", None, [], c, [], False, budget_hit=True)
