"""Investor Profiling Agent: goal-driven consultation (docs/INTELLIGENCE_DESIGN.md §4).

The engine tries to prove ``profile(?p)`` by backward chaining (KR p93-98). Answers are
"askable" facts: when a rule chain needs an answer that has not been given, the question is
returned together with the chain that needs it ("why is this needed?", KR p21). Only questions
the chain actually needs are asked. Contradictory answers are found by forward chaining the
conflict rules over the same facts.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel
from sqlalchemy.orm import Session

from quantara.core.errors import ErrorCode, QuantaraError
from quantara.governance.auth import AuthContext
from quantara.governance.chain import DecisionRecordType, append_record
from quantara.knowledge.engine.core import (
    Fact,
    Pattern,
    Proof,
    WorkingMemory,
    backward_chain,
    forward_chain,
)
from quantara.knowledge.models import InferenceTrace
from quantara.knowledge.policy import Policy, load_policy
from quantara.knowledge.rulebase import load_rulebase
from quantara.portfolio.models import InvestorProfile

GOAL = Pattern.parse("profile(?p)")


class Option(BaseModel):
    value: str
    label: str


class Question(BaseModel):
    id: str
    text: str
    help: str
    why: str
    options: list[Option]


class ProfileAssessment(BaseModel):
    status: Literal["needs_input", "complete"]
    next_questions: list[Question]
    profile_class: str | None
    profile_label: str | None
    profile_text: str | None
    reasons: list[str]
    conflicts: list[str]
    answers: dict[str, str]
    saved: bool
    trace_id: uuid.UUID | None
    rulebase_ref: str
    policy_ref: str
    assumption: str = (
        "This profile is a Quantara policy assumption used to tailor insights. It is not a "
        "regulated suitability assessment."
    )


class SavedProfile(BaseModel):
    profile_class: str
    profile_label: str
    profile_text: str
    answers: dict[str, str]
    reasons: list[str]
    updated_at: datetime


def questions(policy: Policy | None = None) -> list[Question]:
    p = policy or load_policy("profile")
    return [Question(**q) for q in p.data["questions"]]


def _validate(answers: dict[str, str], qs: list[Question]) -> dict[str, str]:
    by_id = {q.id: q for q in qs}
    clean: dict[str, str] = {}
    for qid, value in answers.items():
        q = by_id.get(qid)
        if q is None or value not in {o.value for o in q.options}:
            raise QuantaraError(
                ErrorCode.VALIDATION_FAILED, f"'{value}' is not an answer to '{qid}'.", status=422
            )
        clean[qid] = value
    return clean


def _wm(answers: dict[str, str], levels: list[str]) -> WorkingMemory:
    wm = WorkingMemory()
    for qid, value in answers.items():
        wm.add(Fact("answer", (qid, value)), "user")
    # Policy decision table: profile = the more careful of tolerance and capacity.
    for t in range(1, len(levels) + 1):
        for c in range(1, len(levels) + 1):
            wm.add(Fact("combine", (t, c, levels[min(t, c) - 1])), "policy")
    return wm


def _reasons(proof: Proof, titles: dict[str, str]) -> list[str]:
    out: list[str] = []

    def walk(p: Proof) -> None:
        for child in p.children:
            walk(child)
        if p.status == "rule" and p.rule and titles.get(p.rule):
            out.append(titles[p.rule])

    walk(proof)
    return out


def _profile_info(policy: Policy, risk_policy: Policy, cls: str) -> tuple[str, str]:
    prof = risk_policy.data["profiles"][cls]
    return str(prof["label"]), str(prof["text"])


def assess(
    db: Session,
    ctx: AuthContext,
    answers: dict[str, str],
    *,
    save: bool,
    now: datetime | None = None,
) -> ProfileAssessment:
    policy = load_policy("profile")
    risk_policy = load_policy("risk_limits")
    rulebase = load_rulebase("profile")
    qs = questions(policy)
    clean = _validate(answers, qs)
    wm = _wm(clean, list(policy.data["levels"]))
    result = backward_chain(GOAL, rulebase.rules, wm, askable={"answer"})
    by_id = {q.id: q for q in qs}
    common: dict[str, Any] = {
        "answers": clean,
        "rulebase_ref": rulebase.ref,
        "policy_ref": policy.ref,
    }
    if not result.proved:
        pending = [by_id[str(q["question"])] for q in result.questions if q["question"] in by_id]
        if not pending:
            raise QuantaraError(
                ErrorCode.INTERNAL, "The profile rules could not reach a conclusion.", status=500
            )
        return ProfileAssessment(
            status="needs_input",
            next_questions=pending,
            profile_class=None,
            profile_label=None,
            profile_text=None,
            reasons=[],
            conflicts=[],
            saved=False,
            trace_id=None,
            **common,
        )

    cls = str(result.bindings["?p"])
    label, text = _profile_info(policy, risk_policy, cls)
    titles = {r.id: r.title for r in rulebase.rules}
    reasons = _reasons(result.proof, titles)
    conflicts_run = forward_chain([r for r in rulebase.rules], _wm(clean, policy.data["levels"]))
    conflicts = [c.text for c in conflicts_run.conclusions if c.rule.category == "conflict"]

    trace_id = None
    if save:
        moment = now or datetime.now(UTC)
        trace = InferenceTrace(
            user_id=ctx.user_id,
            subject_type="profile",
            subject_id=str(ctx.user_id),
            engine="backward",
            rulebase_ref=rulebase.ref,
            policy_ref=policy.ref,
            summary={"profile": cls, "questions_answered": len(clean), "conflicts": len(conflicts)},
            trace={
                "engine": "backward",
                "goal": str(GOAL),
                "askable": ["answer"],
                "initial_facts": [
                    {
                        "fact": str(r.fact),
                        "predicate": r.fact.predicate,
                        "args": list(r.fact.args),
                        "source": r.source,
                    }
                    for r in wm
                    if r.fact.predicate == "answer"
                ],
                "proof": result.proof.to_json(),
                "bindings": {k: v for k, v in result.bindings.items()},
                "consistency_check": conflicts_run.trace,
                "rulebase": rulebase.ref,
                "policy": policy.ref,
            },
        )
        db.add(trace)
        db.flush()
        trace_id = trace.id
        row = db.get(InvestorProfile, ctx.user_id)
        stored = {"reasons": reasons, "trace_id": str(trace_id), "rulebase": rulebase.ref}
        if row is None:
            db.add(
                InvestorProfile(
                    user_id=ctx.user_id,
                    answers=clean,
                    risk_class=cls,
                    trace=stored,
                    updated_at=moment,
                )
            )
        else:
            row.answers, row.risk_class, row.trace, row.updated_at = clean, cls, stored, moment
        append_record(
            db,
            DecisionRecordType.PROFILE_DERIVED,
            {
                "risk_class": cls,
                "answers": clean,
                "trace_id": str(trace_id),
                "rulebase": rulebase.ref,
                "policy": policy.ref,
                "conflicts": len(conflicts),
            },
            user_id=ctx.user_id,
            user_pseudonym=ctx.pseudonym_id,
            session_id=ctx.session_id,
            now=moment,
        )
    return ProfileAssessment(
        status="complete",
        next_questions=[],
        profile_class=cls,
        profile_label=label,
        profile_text=text,
        reasons=reasons,
        conflicts=conflicts,
        saved=save,
        trace_id=trace_id,
        **common,
    )


def saved_profile(db: Session, user_id: uuid.UUID) -> SavedProfile | None:
    row = db.get(InvestorProfile, user_id)
    if row is None or not row.risk_class:
        return None
    risk_policy = load_policy("risk_limits")
    prof = risk_policy.data["profiles"].get(row.risk_class)
    if prof is None:
        return None
    return SavedProfile(
        profile_class=row.risk_class,
        profile_label=str(prof["label"]),
        profile_text=str(prof["text"]),
        answers=dict(row.answers),
        reasons=list(row.trace.get("reasons", [])),
        updated_at=row.updated_at,
    )
