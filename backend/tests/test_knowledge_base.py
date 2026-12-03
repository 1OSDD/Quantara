"""Knowledge base integrity: every rule base and policy loads, and rules only reference
questions, answers and policy limits that exist (catches YAML typing slips such as yes/no)."""

from __future__ import annotations

from quantara.knowledge.engine.core import Not, Pattern
from quantara.knowledge.policy import POLICY_DIR, load_policy
from quantara.knowledge.rulebase import RULE_DIR, load_rulebase


def _patterns(rule_conditions: tuple[object, ...]) -> list[Pattern]:
    return [
        c.pattern if isinstance(c, Not) else c
        for c in rule_conditions
        if isinstance(c, Pattern | Not)
    ]


def test_all_rulebases_and_policies_load() -> None:
    for f in RULE_DIR.glob("*.yaml"):
        rb = load_rulebase(f.stem)
        assert rb.rules
        for r in rb.rules:
            assert r.rationale or r.type != "declarative" or r.category == "profile" or r.title
    for f in POLICY_DIR.glob("*.yaml"):
        p = load_policy(f.stem)
        assert p.data["label"] == "Quantara policy assumption"


def test_profile_rules_use_real_questions_and_answers() -> None:
    policy = load_policy("profile")
    valid = {q["id"]: {o["value"] for o in q["options"]} for q in policy.data["questions"]}
    for v in valid.values():
        assert all(isinstance(x, str) for x in v)
    for r in load_rulebase("profile").rules:
        for p in _patterns(r.conditions):
            if p.predicate == "answer":
                qid, value = p.args
                assert qid in valid, (r.id, qid)
                assert (isinstance(value, str) and value.startswith("?")) or value in valid[qid], (
                    r.id,
                    value,
                )
    assert set(policy.data["levels"]) == set(load_policy("risk_limits").data["profiles"])


def test_risk_rules_use_existing_limits() -> None:
    risk = load_policy("risk_limits").data
    limit_names = set(next(iter(risk["profiles"].values())))
    general_names = set(risk["general"])
    for profile in risk["profiles"].values():
        assert set(profile) == limit_names
    for r in load_rulebase("risk").rules:
        for p in _patterns(r.conditions):
            if p.predicate == "limit":
                assert p.args[0] in limit_names, r.id
            if p.predicate == "general":
                assert p.args[0] in general_names, r.id
