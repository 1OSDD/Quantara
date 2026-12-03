"""Inference engine: matching, conflict resolution, meta-rules, explanations, backward chaining."""

from __future__ import annotations

import pytest

from quantara.knowledge.engine.core import (
    Fact,
    Pattern,
    Rule,
    WorkingMemory,
    backward_chain,
    format_template,
    forward_chain,
    match,
    unify,
    why_not,
)
from quantara.knowledge.engine.core import Test as Cond


def rule(rid: str, when: list[object], then: str, **kw: object) -> Rule:
    d: dict[str, object] = {
        "id": rid,
        "when": when,
        "then": {"assert": then, **kw.pop("then_extra", {})},
    }  # type: ignore[dict-item]
    d.update(kw)
    return Rule.from_dict(d)


def wm_of(*facts: str) -> WorkingMemory:
    wm = WorkingMemory()
    for f in facts:
        p = Pattern.parse(f)
        wm.add(Fact(p.predicate, p.args), "data")
    return wm


def test_pattern_parse_and_match() -> None:
    p = Pattern.parse("holding(?a, 0.25)")
    assert p.args == ("?a", 0.25)
    assert match(p, Fact("holding", ("SPY", 0.25)), {}) == {"?a": "SPY"}
    assert match(p, Fact("holding", ("SPY", 0.3)), {}) is None
    assert match(Pattern.parse("pair(?x, ?x)"), Fact("pair", ("A", "B")), {}) is None


def test_tests_are_sandboxed() -> None:
    assert Cond.parse("?w > ?lim * 2").holds({"?w": 0.5, "?lim": 0.2})
    for bad in ("__import__('os')", "?w.real > 1", "[x for x in ?w]", "open('f')"):
        with pytest.raises((ValueError, SyntaxError)):
            Cond.parse(bad)


def test_rule_validation_rejects_unbound_variables() -> None:
    with pytest.raises(ValueError, match="unbound"):
        rule("R", ["holding(?a, ?w)", {"test": "?w > ?lim"}], "x(?a)")
    with pytest.raises(ValueError, match="unbound"):
        rule("R", ["holding(?a, ?w)"], "x(?b)")


def test_forward_chaining_derives_chains_and_stops() -> None:
    rules = [
        rule("R1", ["holding(?a, ?w)", {"test": "?w > 0.2"}], "big(?a)", salience=10),
        rule("R2", ["big(?a)", "asset_class(?a, crypto)"], "alarm(?a)", salience=5),
    ]
    res = forward_chain(
        rules, wm_of("holding(BTC, 0.3)", "holding(SPY, 0.1)", "asset_class(BTC, crypto)")
    )
    assert [str(c.fact) for c in res.conclusions] == ["big(BTC)", "alarm(BTC)"]
    assert len(res.trace["cycles"]) == 2  # refractoriness: each binding fires once, then stop
    assert res.trace["cycles"][1]["selected"]["rule"] == "R2"


def test_conflict_resolution_order_and_reason() -> None:
    rules = [
        rule("LOW", ["x(?a)"], "low(?a)", salience=1),
        rule("HIGH", ["x(?a)"], "high(?a)", salience=9),
        rule("SPEC", ["x(?a)", "y(?a)"], "spec(?a)", salience=1),
    ]
    res = forward_chain(rules, wm_of("x(A)", "y(A)"))
    order = [c["selected"]["rule"] for c in res.trace["cycles"]]
    assert order == ["HIGH", "SPEC", "LOW"]  # salience, then specificity
    assert res.trace["cycles"][0]["selected"]["reason"].startswith("salience 9 > 1")
    assert res.trace["cycles"][1]["selected"]["reason"].startswith("more conditions 2 > 1")
    # severity-first strategy changes the order
    rules2 = [
        rule("A", ["x(?a)"], "a(?a)", severity="low", salience=5),
        rule("B", ["x(?a)"], "b(?a)", severity="high", salience=1),
    ]
    sev = forward_chain(rules2, wm_of("x(A)"), strategy=("severity", "salience"))
    assert sev.trace["cycles"][0]["selected"]["rule"] == "B"


def test_negation_as_failure() -> None:
    rules = [rule("R", ["fund(?f)", {"not": "is_a(?f, broad_market_fund)"}], "narrow(?f)")]
    res = forward_chain(rules, wm_of("fund(XLK)", "fund(SPY)", "is_a(SPY, broad_market_fund)"))
    assert [str(c.fact) for c in res.conclusions] == ["narrow(XLK)"]


def test_meta_rule_suppresses_category_for_subject() -> None:
    rules = [
        rule("MR-DQ-01", ["stale(?a)"], "suppress(correlation, ?a)", type="meta", salience=100),
        rule(
            "CORR",
            ["corr(?a, ?b, ?r)", {"test": "?r > 0.8"}],
            "finding(corr, ?a)",
            category="correlation",
            then_extra={"subject": "?a"},
        ),
    ]
    res = forward_chain(rules, wm_of("stale(QQQ)", "corr(QQQ, XLK, 0.9)", "corr(SPY, VOO, 0.99)"))
    assert [str(c.fact) for c in res.conclusions] == ["finding(corr, SPY)"]
    assert res.suppressed == [
        {"rule": "CORR", "subject": "QQQ", "reason": "suppressed by meta-rule"}
    ]


def test_severity_conflict_keeps_most_severe() -> None:
    rules = [
        rule(
            "MILD",
            ["w(?a, ?x)", {"test": "?x > 0.1"}],
            "f(mild, ?a)",
            category="conc",
            severity="low",
            then_extra={"subject": "?a"},
        ),
        rule(
            "SEVERE",
            ["w(?a, ?x)", {"test": "?x > 0.3"}],
            "f(severe, ?a)",
            category="conc",
            severity="high",
            then_extra={"subject": "?a"},
        ),
    ]
    res = forward_chain(rules, wm_of("w(NVDA, 0.4)"))
    kept = [c.rule.id for c in res.conclusions if c.superseded_by is None]
    assert kept == ["SEVERE"]
    assert res.trace["conflicts"] == [
        {"category": "conc", "subject": "NVDA", "kept": "SEVERE", "superseded": "MILD"}
    ]


def test_explanations_how_and_why_not() -> None:
    r = rule(
        "CONC",
        ["holding(?a, ?w)", "limit(single, ?lim)", {"test": "?w > ?lim"}],
        "finding(?a)",
        then_extra={"explain": "{?a} is {?w:%} vs limit {?lim:%}", "evidence": ["?w", "?lim"]},
    )
    wm = wm_of("holding(AAPL, 0.09)", "limit(single, 0.10)")
    assert forward_chain([r], wm).conclusions == []
    wn = why_not(r, wm)
    assert wn["would_fire"] is False
    assert wn["failed_condition"] == "?w > ?lim"
    assert wn["bindings"] == {"?a": "AAPL", "?w": 0.09, "?lim": 0.1}
    res = forward_chain([r], wm_of("holding(AAPL, 0.25)", "limit(single, 0.10)"))
    assert res.conclusions[0].text == "AAPL is 25.0% vs limit 10.0%"
    assert res.conclusions[0].evidence == {"?w": 0.25, "?lim": 0.1}
    assert format_template("{?x:.2f}", {"?x": 1.23456}) == "1.23"


def test_unify_both_sides() -> None:
    b = unify(Pattern.parse("p(?x, b)"), Pattern.parse("p(a, ?y)"), {})
    assert b == {"?x": "a", "?y": "b"}
    assert unify(Pattern.parse("p(?x, ?x)"), Pattern.parse("p(a, b)"), {}) is None


PROFILE_RULES = [
    rule("TOL-HIGH", ["answer(drop_reaction, buy_more)"], "tolerance(high)", salience=3),
    rule("TOL-MED", ["answer(drop_reaction, hold)"], "tolerance(medium)", salience=2),
    rule("TOL-LOW", ["answer(drop_reaction, sell)"], "tolerance(low)", salience=1),
    rule("CAP-HIGH", ["answer(horizon_years, ?h)", {"test": "?h >= 10"}], "capacity(high)"),
    rule("CAP-LOW", ["answer(horizon_years, ?h)", {"test": "?h < 10"}], "capacity(low)"),
    rule("PROFILE", ["tolerance(?t)", "capacity(?c)", "combine(?t, ?c, ?p)"], "profile(?p)"),
]


def test_backward_chaining_proves_goal_with_proof_tree() -> None:
    wm = wm_of(
        "answer(drop_reaction, hold)",
        "answer(horizon_years, 15)",
        "combine(medium, high, moderate)",
        "combine(medium, low, cautious)",
    )
    res = backward_chain(Pattern.parse("profile(?p)"), PROFILE_RULES, wm, askable={"answer"})
    assert res.proved
    assert res.bindings == {"?p": "moderate"}
    assert res.proof.rule == "PROFILE"
    assert [c.rule for c in res.proof.children[:2]] == ["TOL-MED", "CAP-HIGH"]


def test_backward_chaining_asks_only_for_what_it_needs() -> None:
    wm = wm_of("answer(drop_reaction, sell)", "combine(low, low, conservative)")
    res = backward_chain(Pattern.parse("profile(?p)"), PROFILE_RULES, wm, askable={"answer"})
    assert not res.proved
    assert res.questions[0]["goal"].startswith("answer(horizon_years")
    assert res.questions[0]["why"] == ["PROFILE", "CAP-HIGH"]


def test_backward_chaining_terminates_on_recursive_rules() -> None:
    loop = [rule("L", ["p(?x)"], "p(?x)")]
    res = backward_chain(Pattern.parse("p(a)"), loop, WorkingMemory())
    assert not res.proved
