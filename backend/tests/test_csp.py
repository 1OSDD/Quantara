"""CSP engine: lecture reproductions, algorithm agreement, budgets, allocation semantics."""

from __future__ import annotations

import random

import pytest

from quantara.csp.allocation import (
    AllocationSpec,
    Group,
    build_csp,
    continuous_feasible,
    quickxplain,
    solve_allocation,
    user_constraints,
)
from quantara.csp.core import (
    SearchOptions,
    arc_consistency,
    forward_check,
    node_consistency,
    solve,
)
from quantara.csp.examples import australia, four_houses, queens

COMPLETE = ["A1", "A2", "A3", "A4", "A5", "A6", "A8"]


# ── Lecture problems (quantara.csp.examples) ─────────────────────────


def test_four_houses_node_consistency_matches_slide_p60() -> None:
    domains, pruned = node_consistency(four_houses())
    assert domains["C"] == [1, 2, 3]
    assert domains["D"] == [1, 3, 4]
    assert dict(pruned) == {"C": [4], "D": [2]}


@pytest.mark.parametrize("alg", ["A0", *COMPLETE, "A7"])
def test_four_houses_unique_solution(alg: str) -> None:
    res = solve(four_houses(), alg)
    assert res.status == "SOLVED"
    assert res.solution == {"A": 3, "B": 4, "C": 2, "D": 1}


def test_forward_checking_vs_arc_consistency_on_the_map_slides() -> None:
    csp = australia()
    d0 = {v: list(x) for v, x in csp.domains.items()}
    # p55-56: WA=red then Q=green. Forward checking leaves SA = {blue}; no failure yet.
    a = {"WA": "red"}
    d1, _, wipe = forward_check(csp, a, d0, "WA")
    assert wipe is None
    assert "red" not in d1["NT"]
    assert "red" not in d1["SA"]
    a["Q"] = "green"
    d2, _, wipe = forward_check(csp, a, d1, "Q")
    assert wipe is None
    assert d2["SA"] == ["blue"]
    assert d2["NT"] == ["blue"]
    # p57: V=blue empties SA, which FC detects.
    a["V"] = "blue"
    _, _, wipe = forward_check(csp, a, d2, "V")
    assert wipe is not None
    assert wipe[0] == "SA"
    # p80-84: arc consistency already fails after WA=red, Q=green (earlier than FC).
    _, _, wipe = arc_consistency(csp, {"WA": "red", "Q": "green"}, d0)
    assert wipe is not None
    assert wipe[0] in {"SA", "NT"}


def test_map_colouring_has_18_solutions() -> None:
    res = solve(australia(), "A1", SearchOptions(max_solutions=1000))
    assert res.status == "SOLVED"
    assert len(res.solutions) == 18
    for s in res.solutions:
        assert australia().is_solution(s)


def test_queens() -> None:
    assert len(solve(queens(4), "A1", SearchOptions(max_solutions=10)).solutions) == 2
    for alg in COMPLETE:
        assert solve(queens(3), alg).status == "NO_SOLUTION", alg
    # Local search is incomplete: it never claims that no solution exists (p85-87).
    assert solve(queens(3), "A7", SearchOptions(max_nodes=500)).status == "BUDGET_EXHAUSTED"
    res = solve(queens(8), "A7", SearchOptions(max_nodes=5000), seed=1)
    assert res.status == "SOLVED"
    assert queens(8).is_solution(res.solution or {})


def test_heuristics_reduce_search_on_8_queens() -> None:
    a1 = solve(queens(8), "A1")
    a4 = solve(queens(8), "A4")
    a6 = solve(queens(8), "A6")
    assert a1.solution
    assert a4.solution
    assert a6.solution
    assert a4.counters.nodes <= a1.counters.nodes
    assert a6.counters.nodes <= a4.counters.nodes
    assert a4.counters.pruned > 0
    # Trace: nodes reference real parents and record why each variable was chosen.
    ids = {n.id for n in a6.tree}
    assert all(n.parent is None or n.parent in ids for n in a6.tree)
    assert any(n.reason.startswith("MRV") for n in a6.tree)


def test_budget_is_never_reported_as_no_solution() -> None:
    res = solve(queens(10), "A1", SearchOptions(max_nodes=5))
    assert res.status == "BUDGET_EXHAUSTED"
    assert res.budget_hit


def test_trace_is_capped() -> None:
    res = solve(queens(8), "A1", SearchOptions(trace_limit=10))
    assert len(res.tree) == 10
    assert res.tree_truncated


# ── Allocation CSP ────────────────────────────────────────────────────


def _random_spec(rng: random.Random, n: int) -> AllocationSpec:
    assets = tuple(f"X{i}" for i in range(n))
    upper = {a: rng.choice([0.2, 0.3, 0.4, 0.5, 1.0]) for a in assets}
    groups: tuple[Group, ...] = ()
    if n >= 3 and rng.random() < 0.7:
        members = tuple(rng.sample(assets, k=max(2, n // 2)))
        groups = (Group("g", "Group", members, hi=rng.choice([0.3, 0.5, 0.7])),)
    return AllocationSpec(
        assets=assets,
        grid=rng.choice([0.1, 0.05]),
        upper=upper,
        groups=groups,
        min_position=rng.choice([None, 0.1, 0.15]),
        min_holdings=rng.choice([None, 2, 3]),
        max_holdings=rng.choice([None, 3, n]),
    )


def test_all_complete_algorithms_agree_and_fc_never_expands_more() -> None:
    rng = random.Random(487)  # noqa: S311 - reproducible test instances
    statuses = set()
    for _ in range(25):
        spec = _random_spec(rng, rng.randint(3, 5))
        csp = build_csp(spec)
        results = {alg: solve(csp, alg) for alg in COMPLETE}
        verdicts = {r.status for r in results.values()}
        assert len(verdicts) == 1, (spec, {k: r.status for k, r in results.items()})
        statuses |= verdicts
        for r in results.values():
            if r.solution:
                assert csp.is_solution(r.solution)
        assert results["A4"].counters.nodes <= results["A1"].counters.nodes
        brute = solve(csp, "A0", SearchOptions(max_nodes=10**7))
        assert brute.status == results["A1"].status
    assert statuses == {"SOLVED", "NO_SOLUTION"}  # the generator covers both outcomes


def test_branch_and_bound_finds_the_cheapest_solution() -> None:
    spec = AllocationSpec(
        assets=("A", "B", "C", "D"),
        grid=0.1,
        upper={"A": 0.5, "B": 0.5, "C": 0.5, "D": 0.5},
        current={"A": 0.4, "B": 0.4, "C": 0.2},
        preferred=frozenset({"D"}),
        min_position=0.1,
    )
    csp = build_csp(spec)
    every = solve(csp, "A1", SearchOptions(max_solutions=10**6)).solutions
    best = min(csp.cost(s) for s in every)
    res = solve(csp, "A8")
    assert res.status == "SOLVED"
    assert res.optimal is True
    assert res.cost == pytest.approx(best)


def test_feasible_allocation_respects_every_constraint() -> None:
    spec = AllocationSpec(
        assets=("SPY", "QQQ", "TLT", "GLD", "IBIT"),
        upper={"IBIT": 0.05},
        groups=(Group("equity", "Stocks", ("SPY", "QQQ"), hi=0.6),),
        min_position=0.1,
        max_holdings=4,
        min_holdings=3,
    )
    res = solve_allocation(spec)
    assert res.status == "FEASIBLE"
    assert res.weights
    w = res.weights
    assert sum(w.values()) == pytest.approx(1.0)
    assert w["IBIT"] == 0  # 5% cap is below the 10% minimum position
    assert w["SPY"] + w["QQQ"] <= 0.6 + 1e-9
    held = [a for a, x in w.items() if x > 0]
    assert 3 <= len(held) <= 4
    assert all(w[a] >= 0.1 - 1e-9 for a in held)


def test_grid_infeasible_is_distinguished_from_infeasible() -> None:
    """docs/INTELLIGENCE_DESIGN.md §5.4: three assets capped at 36%."""
    caps = {"A": 0.36, "B": 0.36, "C": 0.36}
    coarse = solve_allocation(AllocationSpec(assets=("A", "B", "C"), grid=0.1, upper=caps))
    assert coarse.status == "GRID_INFEASIBLE"
    assert not coarse.conflict
    fine = solve_allocation(AllocationSpec(assets=("A", "B", "C"), grid=0.05, upper=caps))
    assert fine.status == "FEASIBLE"
    assert sorted((fine.weights or {}).values()) == pytest.approx([0.3, 0.35, 0.35])


def test_infeasible_constraints_get_a_minimal_conflict_and_relaxations() -> None:
    spec = AllocationSpec(
        assets=tuple(f"E{i}" for i in range(6)),
        upper={"E0": 0.5},
        min_holdings=5,
        min_position=0.25,
    )
    res = solve_allocation(spec, "A6")
    assert res.status == "INFEASIBLE"
    assert any("more than 100%" in m for m in res.quick)
    assert {c.id for c in res.conflict} == {"holdings_min", "min_position"}
    cons = user_constraints(spec)
    for c in res.conflict:  # minimality: dropping any member restores consistency
        assert continuous_feasible(spec, [x for x in res.conflict if x is not c])
    proposals = {r.constraint_id: r for r in res.relaxations}
    assert proposals["holdings_min"].proposed == 4
    assert proposals["holdings_min"].sufficient
    assert proposals["min_position"].proposed == pytest.approx(0.2, abs=1e-3)
    assert proposals["min_position"].sufficient
    conflict, calls = quickxplain(spec, cons)
    assert calls > 0
    assert len(conflict) == 2


def test_locked_holdings_are_never_proposed_for_relaxation() -> None:
    spec = AllocationSpec(
        assets=("SPY", "QQQ", "TLT"),
        locked={"SPY": 0.5},
        groups=(Group("equity", "Stocks", ("SPY", "QQQ"), hi=0.4),),
    )
    res = solve_allocation(spec)
    assert res.status == "INFEASIBLE"
    assert {c.id for c in res.conflict} == {"lock:SPY", "group_max:equity"}
    assert [r.constraint_id for r in res.relaxations] == ["group_max:equity"]
    assert res.relaxations[0].proposed == pytest.approx(0.5)
    assert any("above its 40% cap" in m for m in res.quick)


def test_spec_validation() -> None:
    with pytest.raises(ValueError, match="grid"):
        AllocationSpec(assets=("A",), grid=0.03)
    with pytest.raises(ValueError, match="1 to 25"):
        AllocationSpec(assets=tuple(f"X{i}" for i in range(26)))
    with pytest.raises(ValueError, match="unknown"):
        AllocationSpec(assets=("A",), upper={"B": 0.1})


@pytest.mark.parametrize("algorithm", ["A1", "A5", "A8"])
def test_a_one_member_group_minimum_holds_with_propagation(algorithm: str) -> None:
    """Regression (2026-12-03): with forward checking, the assigned value was not checked against
    its own constraints, so "cash at least 3%" (a group of one) could be left at zero."""
    from quantara.csp.allocation import AllocationSpec, Group, build_csp
    from quantara.csp.core import SearchOptions, solve

    spec = AllocationSpec(
        assets=("BTC/USD", "CASH", "ETH/USD", "VTI", "AGG"),
        grid=0.05,
        upper={"CASH": 0.3},
        lower={},
        min_position=0.02,
        locked={},
        excluded=frozenset(),
        groups=(
            Group("crypto", "Crypto", ("BTC/USD", "ETH/USD"), hi=0.05, source="policy"),
            Group("equity", "Stocks", ("VTI",), hi=0.7, source="policy"),
            Group("cash", "Cash", ("CASH",), lo=0.03, source="policy"),
        ),
        min_holdings=None,
        max_holdings=2,
    )
    res = solve(build_csp(spec), algorithm, SearchOptions(max_nodes=20_000, trace_limit=0))
    assert res.solution is not None
    assert res.solution["CASH"] >= 1
    assert sum(1 for v in res.solution.values() if v) <= 2
