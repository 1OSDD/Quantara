"""Agents and monitoring: portfolio reviews, alerts with feedback, and lab views of both."""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from quantara.agents.core import SPECS
from quantara.agents.review import ReviewView, review_portfolio
from quantara.api.deps import AUTHENTICATED, LAB_USERS, Authenticated, DbSession, LabUser
from quantara.core.errors import ErrorCode, QuantaraError
from quantara.knowledge.policy import load_policy
from quantara.monitoring.models import Alert, MonitorThreshold
from quantara.monitoring.service import (
    give_feedback,
    learning_log,
    run_monitoring,
    sort_alerts,
    threshold,
)
from quantara.portfolio.models import Portfolio
from quantara.portfolio.service import owned_portfolio

router = APIRouter(prefix="/api/v1", tags=["intelligence"])


class AlertOut(BaseModel):
    id: str
    portfolio_id: str | None
    portfolio_name: str | None
    kind: str
    severity: str
    title: str
    text: str
    action: str | None
    status: str
    feedback: str | None
    outcome: str | None
    created_at: datetime


class FeedbackIn(BaseModel):
    feedback: Literal["useful", "not_useful", "dismiss"]


class CheckOut(BaseModel):
    portfolios: int
    raised: int
    labelled: int


def _out(a: Alert, names: dict[uuid.UUID, str]) -> AlertOut:
    return AlertOut(
        id=str(a.id),
        portfolio_id=str(a.portfolio_id) if a.portfolio_id else None,
        portfolio_name=names.get(a.portfolio_id) if a.portfolio_id else None,
        kind=a.kind,
        severity=a.severity,
        title=a.title,
        text=a.text,
        action=a.action,
        status=a.status,
        feedback=a.feedback,
        outcome=a.outcome,
        created_at=a.created_at,
    )


@router.get("/alerts", response_model=list[AlertOut], dependencies=[Depends(AUTHENTICATED)])
def list_alerts(db: DbSession, ctx: Authenticated) -> list[AlertOut]:
    rows = list(db.scalars(select(Alert).where(Alert.user_id == ctx.user_id).limit(200)).all())
    names = {
        p.id: p.name for p in db.scalars(select(Portfolio).where(Portfolio.user_id == ctx.user_id))
    }
    return [_out(a, names) for a in sort_alerts(rows)]


@router.post("/alerts/check", response_model=CheckOut, dependencies=[Depends(AUTHENTICATED)])
def check_now(db: DbSession, ctx: Authenticated) -> CheckOut:
    """Run the Monitoring Agent on the caller's own portfolios now."""
    s = run_monitoring(db, datetime.now(UTC), user_id=ctx.user_id)
    return CheckOut(**asdict(s))


@router.post(
    "/alerts/{alert_id}/feedback", response_model=AlertOut, dependencies=[Depends(AUTHENTICATED)]
)
def alert_feedback(
    db: DbSession, ctx: Authenticated, alert_id: uuid.UUID, body: FeedbackIn
) -> AlertOut:
    a = give_feedback(db, ctx.user_id, alert_id, body.feedback, datetime.now(UTC))
    if a is None:
        raise QuantaraError(ErrorCode.NOT_FOUND, "Alert not found.", status=404)
    return _out(a, {})


@router.post(
    "/portfolios/{portfolio_id}/review",
    response_model=ReviewView,
    dependencies=[Depends(AUTHENTICATED)],
)
def review(db: DbSession, ctx: Authenticated, portfolio_id: uuid.UUID) -> ReviewView:
    """Coordinated review by the agents; suggests next steps and never changes the portfolio."""
    p = owned_portfolio(db, ctx, portfolio_id)
    return review_portfolio(db, ctx.user_id, p)


# ── Lab ────────────────────────────────────────────────────────────────


@router.get("/lab/agents", dependencies=[Depends(LAB_USERS)])
def lab_agents() -> list[dict[str, Any]]:
    return [asdict(s) for s in SPECS]


@router.get("/lab/monitoring", dependencies=[Depends(LAB_USERS)])
def lab_monitoring(db: DbSession, ctx: LabUser) -> dict[str, Any]:
    policy = load_policy("monitoring")
    own = {k: threshold(db, ctx.user_id, k, policy) for k in policy.data["thresholds"]}
    rows = db.scalars(select(MonitorThreshold).limit(200)).all()
    alerts = db.scalars(select(Alert).order_by(Alert.created_at.desc()).limit(100)).all()
    rated = [a for a in alerts if a.feedback]
    labelled = [a for a in alerts if a.outcome]
    return {
        "policy": {"id": policy.policy_id, "version": policy.version, "data": policy.data},
        "your_thresholds": own,
        "learned_thresholds": [
            {"kind": r.kind, "value": r.value, "updates": r.updates, "updated_at": r.updated_at}
            for r in rows
        ],
        "stats": {
            "alerts": len(alerts),
            "rated": len(rated),
            "useful": sum(1 for a in rated if a.feedback == "useful"),
            "outcomes": len(labelled),
            "adverse": sum(1 for a in labelled if a.outcome == "adverse"),
        },
        "learning_log": learning_log(db),
    }


@router.post("/lab/monitoring/run", response_model=CheckOut, dependencies=[Depends(LAB_USERS)])
def lab_monitoring_run(db: DbSession) -> CheckOut:
    s = run_monitoring(db, datetime.now(UTC))
    return CheckOut(**asdict(s))


@router.get("/lab/evaluation", dependencies=[Depends(LAB_USERS)])
def lab_evaluation(ctx: LabUser) -> dict[str, Any]:
    """Stored results of `experiments/run_experiments.py` (read-only; nothing is computed here)."""
    import json  # noqa: PLC0415

    from quantara.core.config import REPO_ROOT  # noqa: PLC0415

    folder = REPO_ROOT / "artifacts" / "experiments"
    out: dict[str, Any] = {"available": folder.exists(), "experiments": {}}
    names = (
        "exp04_csp",
        "exp01_walkforward",
        "exp05_risk_cases",
        "exp05b_profiling",
        "exp06_explanations",
        "exp07_monitoring",
        "exp08_advisor",
        "exp10_lookahead",
    )
    for name in names:
        f = folder / f"{name}.json"
        if f.exists():
            data = json.loads(f.read_text(encoding="utf-8"))
            data.pop("rows", None)  # per-instance rows stay in the file
            out["experiments"][name] = data
    return out
