"""Portfolio review: the Orchestrator coordinates MDA, IPA, RSK, OPT and MON over a blackboard.

Agentic loop (AG p7): perceive (MDA, IPA) → reason (RSK) → plan (ORCH meta-rules) → decide (OPT)
→ act (a *suggestion*, never a change) → monitor (MON) → human oversight (approval required).
The plan is chosen by meta-rules on the blackboard (BDI filter, AG p80–84):

- M-ORCH-1: no holdings              → plan "build"   (nothing to review)
- M-ORCH-2: a holding lacks prices   → plan "data_first" (no conclusions on missing data)
- M-ORCH-3: profile not completed    → keep going with the default profile, ask to complete it
- M-ORCH-4: a medium/high finding    → also ask OPT for an improvement
- default                            → plan "review"
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.agents.core import SPEC_BY_KEY, Blackboard
from quantara.data.models import Instrument
from quantara.data.series import load_closes, load_risk_free
from quantara.governance.chain import DecisionRecordType, append_record
from quantara.knowledge.policy import load_policy
from quantara.monitoring.models import Alert
from quantara.portfolio.analytics import CASH, portfolio_analytics
from quantara.portfolio.diagnosis import diagnose, profile_for, stale_symbols
from quantara.portfolio.models import Portfolio
from quantara.portfolio.optimize import OptimizeIn, optimize
from quantara.portfolio.service import current_holdings

ENGINE_VERSION = "review-1.0.0"


class StepOut(BaseModel):
    agent: str
    title: str  # plain-language agent name
    status: str  # ok | attention | skipped | blocked
    text: str


class NextStep(BaseModel):
    key: str  # improve | risk | profile | scenarios | build | markets
    title: str
    text: str


class MessageOut(BaseModel):
    seq: int
    sender: str
    receiver: str
    performative: str
    content: str
    data: dict[str, Any]


class ReviewView(BaseModel):
    portfolio_id: str
    plan: str
    headline: str
    steps: list[StepOut]
    next_steps: list[NextStep]
    messages: list[MessageOut] = Field(default_factory=list)  # technical view
    meta_rules: list[str] = Field(default_factory=list)
    record_id: str | None = None


def review_portfolio(  # noqa: PLR0912, PLR0915 - one plan execution, steps commented
    db: Session, user_id: uuid.UUID, p: Portfolio, now: datetime | None = None
) -> ReviewView:
    now = now or datetime.now(UTC)
    bb = Blackboard()
    steps: list[StepOut] = []
    nxt: list[NextStep] = []
    fired: list[str] = []
    holdings = current_holdings(db, p)
    bb.facts["holdings"] = holdings
    bb.send("USER", "ORCH", "request", "Review this portfolio.", {"portfolio_id": str(p.id)})

    def step(agent: str, status: str, text: str) -> None:
        steps.append(
            StepOut(agent=agent, title=SPEC_BY_KEY[agent].plain_name, status=status, text=text)
        )

    # Plan selection (BDI filter over beliefs).
    if not holdings:
        fired.append("M-ORCH-1")
        bb.send("ORCH", "USER", "inform", "There is nothing to review yet.", {"plan": "build"})
        nxt.append(
            NextStep(key="build", title="Add investments", text="Choose what to hold and how much.")
        )
        return _finish(
            db, user_id, p, now, bb, "build", "This portfolio is empty.", steps, nxt, fired
        )

    # Perceive: MDA checks data availability and freshness.
    symbols = [h["symbol"] for h in holdings]
    insts = {
        i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))
    }
    priced = [s for s in symbols if s != CASH]
    series = load_closes(db, priced)
    missing = [s for s in priced if s not in series]
    if CASH in symbols and load_risk_free(db).empty:
        missing.append(CASH)
    stale = sorted(stale_symbols(db, priced, now))
    bb.send("ORCH", "MDA", "request", "Check the data for these holdings.", {"symbols": symbols})
    bb.facts.update(missing=missing, stale=stale)
    bb.send("MDA", "ORCH", "inform", "Data status.", {"missing": missing, "stale": stale})
    names = ", ".join(insts[s].name if s in insts else s for s in missing)
    if missing:
        fired.append("M-ORCH-2")
        step(
            "MDA",
            "blocked",
            f"Quantara doesn't have prices yet for {names}, so it can't check risk.",
        )
        bb.send(
            "ORCH",
            "USER",
            "inform",
            "Review limited until prices are available.",
            {"plan": "data_first"},
        )
        nxt.append(
            NextStep(
                key="markets",
                title="See which investments have prices",
                text="Browse investments with up-to-date prices.",
            )
        )
        return _finish(
            db,
            user_id,
            p,
            now,
            bb,
            "data_first",
            "Some prices are missing, so the review is limited.",
            steps,
            nxt,
            fired,
        )
    step(
        "MDA",
        "attention" if stale else "ok",
        "All prices are up to date."
        if not stale
        else f"Some prices are not current: {', '.join(stale)}.",
    )

    # Perceive: IPA supplies profile facts.
    policy = load_policy("risk_limits")
    cls, assumed = profile_for(db, user_id, policy)
    label = str(policy.data["profiles"][cls]["label"])
    bb.facts.update(profile=cls, profile_assumed=assumed)
    bb.send("IPA", "ORCH", "inform", f"Profile: {label}.", {"profile": cls, "assumed": assumed})
    if assumed:
        fired.append("M-ORCH-3")
        step(
            "IPA",
            "attention",
            f"You haven't completed your profile, so Quantara assumed a {label} investor.",
        )
        nxt.append(
            NextStep(
                key="profile",
                title="Complete your profile",
                text="A few questions make every check fit you better.",
            )
        )
    else:
        step("IPA", "ok", f"Checks use your {label} profile.")

    # Reason: RSK forward chaining over analytics facts.
    bb.send("ORCH", "RSK", "request", "Diagnose risk.", {})
    analytics = portfolio_analytics(db, holdings, lookback="1Y")
    if not analytics.available:
        step(
            "RSK", "blocked", analytics.unavailable_reason or "Not enough history to measure risk."
        )
        bb.send(
            "RSK", "ORCH", "refuse", "Not enough data.", {"reason": analytics.unavailable_reason}
        )
        return _finish(
            db,
            user_id,
            p,
            now,
            bb,
            "data_first",
            "There isn't enough price history to review risk yet.",
            steps,
            nxt,
            fired,
        )
    diag = diagnose(db, holdings, analytics, user_id=user_id, now=now, subject_id=str(p.id))
    serious = [i for i in diag.insights if i.severity in {"high", "medium"}]
    bb.facts["findings"] = [i.rule_id for i in diag.insights]
    bb.send(
        "RSK",
        "ORCH",
        "inform",
        f"{len(diag.insights)} finding(s).",
        {
            "findings": [i.rule_id for i in diag.insights],
            "trace_id": str(diag.trace_id) if diag.trace_id else None,
        },
    )
    if serious:
        step("RSK", "attention", " ".join(f"{i.title}." for i in serious[:3]))
        nxt.append(
            NextStep(
                key="risk",
                title="Understand the risks",
                text="See what each finding means for you.",
            )
        )
    else:
        step("RSK", "ok", f"None of the {diag.checks_run} risk checks found a problem.")

    # Decide: OPT searches for an improvement when RSK raised something (M-ORCH-4).
    plan = "review"
    headline = "Your portfolio looks in line with your profile."
    if serious:
        fired.append("M-ORCH-4")
        plan = "review_and_improve"
        bb.send("ORCH", "OPT", "request", "Find a better-fitting mix.", {"goal": "fit"})
        view = optimize(
            db,
            user_id=user_id,
            portfolio_id=p.id,
            version=p.current_version,
            holdings=holdings,
            body=OptimizeIn(goal="fit"),
            now=now,
        )
        rec = next((a for a in view.alternatives if a.recommended), None)
        if view.conflict is not None:
            step(
                "OPT",
                "attention",
                "Your limits can't all be met at once; see the suggested changes.",
            )
            bb.send("OPT", "ORCH", "refuse", "Constraints conflict.", {"record_id": view.record_id})
        elif rec is not None and rec.turnover:
            moves = sorted(rec.weights, key=lambda w: -abs(w.change))[:3]
            desc = ", ".join(
                f"{'more' if w.change > 0 else 'less'} {w.name}"
                for w in moves
                if abs(w.change) >= 0.005
            )
            step("OPT", "attention", f"A mix closer to your profile exists ({desc}).")
            bb.send(
                "OPT",
                "ORCH",
                "propose",
                "Suggested mix.",
                {"alternative": rec.key, "turnover": rec.turnover, "record_id": view.record_id},
            )
            bb.send(
                "ORCH",
                "USER",
                "propose",
                "Review the suggestion; nothing changes without your approval.",
                {},
            )
            nxt.insert(
                0,
                NextStep(
                    key="improve",
                    title="Compare a better-fitting mix",
                    text="See what would change and why. You decide.",
                ),
            )
        else:
            step("OPT", "ok", "No better-fitting mix was found with these investments.")
            bb.send("OPT", "ORCH", "inform", "No improvement.", {"record_id": view.record_id})
        headline = "A few things are worth your attention."
    else:
        step("OPT", "skipped", "No improvement search was needed.")

    # Monitor: MON reports open alerts and may suggest a review (problem generator).
    open_alerts = db.scalars(
        select(Alert).where(Alert.portfolio_id == p.id, Alert.status == "open")
    ).all()
    bb.send(
        "MON", "ORCH", "inform", f"{len(open_alerts)} open alert(s).", {"open": len(open_alerts)}
    )
    step(
        "MON",
        "attention" if open_alerts else "ok",
        f"{len(open_alerts)} alert(s) are waiting for you." if open_alerts else "No open alerts.",
    )
    nxt.append(
        NextStep(
            key="scenarios",
            title="Try a what-if",
            text="See how this mix behaved in past market falls.",
        )
    )
    return _finish(db, user_id, p, now, bb, plan, headline, steps, nxt, fired)


def _finish(  # noqa: PLR0917
    db: Session,
    user_id: uuid.UUID,
    p: Portfolio,
    now: datetime,
    bb: Blackboard,
    plan: str,
    headline: str,
    steps: list[StepOut],
    nxt: list[NextStep],
    fired: list[str],
) -> ReviewView:
    rec = append_record(
        db,
        DecisionRecordType.RECOMMENDATION,
        {
            "kind": "agent_review",
            "engine": ENGINE_VERSION,
            "portfolio_id": str(p.id),
            "version": p.current_version,
            "plan": plan,
            "meta_rules": fired,
            "messages": [
                {
                    "seq": m.seq,
                    "from": m.sender,
                    "to": m.receiver,
                    "act": m.performative,
                    "data": m.data,
                }
                for m in bb.messages
            ],
        },
        user_id=user_id,
        now=now,
    )
    return ReviewView(
        portfolio_id=str(p.id),
        plan=plan,
        headline=headline,
        steps=steps,
        next_steps=nxt,
        messages=[MessageOut(**m.__dict__) for m in bb.messages],
        meta_rules=fired,
        record_id=str(rec.id),
    )
