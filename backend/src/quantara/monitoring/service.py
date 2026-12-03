"""Monitoring Agent (learning agent, human-on-the-loop; INTELLIGENCE_DESIGN §2.3 MON, AG p75–79).

- Performance element: monitoring rules over saved portfolios with per-user thresholds θ.
- Critic: explicit feedback (useful / not useful) and outcome labels computed
  `outcome_sessions` later (did a material fall follow?).
- Learning element: θ ← clip(θ · (1 + α · s), min, max), logged as a LEARNING_UPDATE record and
  reversible (reset). "Not useful" or a calm outcome raises θ (fewer alerts); "useful" or an
  adverse outcome lowers it. The bounds come from policy.
- Problem generator: suggests a what-if review when none has happened for `review_due_days`.

The agent never changes a portfolio; it only creates alerts and suggestions.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.data.models import Instrument
from quantara.data.series import load_closes
from quantara.governance.chain import DecisionRecordType, append_record
from quantara.governance.models import DecisionRecord
from quantara.knowledge.policy import Policy, load_policy
from quantara.monitoring.models import Alert, MonitorThreshold
from quantara.portfolio.analytics import CASH, portfolio_analytics
from quantara.portfolio.diagnosis import diagnose, profile_for, stale_symbols
from quantara.portfolio.models import Portfolio
from quantara.portfolio.service import current_holdings

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


@dataclass
class RunSummary:
    portfolios: int = 0
    raised: int = 0
    labelled: int = 0


def _policy() -> Policy:
    return load_policy("monitoring")


def threshold(db: Session, user_id: uuid.UUID, kind: str, policy: Policy | None = None) -> float:
    policy = policy or _policy()
    row = db.scalar(
        select(MonitorThreshold).where(
            MonitorThreshold.user_id == user_id, MonitorThreshold.kind == kind
        )
    )
    return float(row.value) if row else float(policy.data["thresholds"][kind]["default"])


def _recent_open(
    db: Session,
    user_id: uuid.UUID,
    portfolio_id: uuid.UUID,
    kind: str,
    subject: str | None,
    since: datetime,
) -> bool:
    q = select(Alert.id).where(
        Alert.user_id == user_id,
        Alert.portfolio_id == portfolio_id,
        Alert.kind == kind,
        Alert.created_at >= since,
    )
    q = q.where(Alert.subject.is_(None)) if subject is None else q.where(Alert.subject == subject)
    return db.scalar(q.limit(1)) is not None


def _raise(
    db: Session,
    p: Portfolio,
    *,
    kind: str,
    severity: str,
    subject: str | None,
    title: str,
    text: str,
    action: str | None,
    evidence: dict[str, Any],
    now: datetime,
    policy: Policy,
) -> Alert | None:
    since = now - timedelta(days=int(policy.data["dedupe_days"]))
    if _recent_open(db, p.user_id, p.id, kind, subject, since):
        return None
    a = Alert(
        user_id=p.user_id,
        portfolio_id=p.id,
        kind=kind,
        severity=severity,
        subject=subject,
        title=title,
        text=text,
        action=action,
        evidence=evidence,
        created_at=now,
    )
    db.add(a)
    db.flush()
    append_record(
        db,
        DecisionRecordType.ALERT_RAISED,
        {
            "alert_id": str(a.id),
            "portfolio_id": str(p.id),
            "kind": kind,
            "severity": severity,
            "subject": subject,
            "evidence": evidence,
            "policy": f"{policy.policy_id}@{policy.version}",
        },
        user_id=p.user_id,
        now=now,
    )
    return a


VOL_FIT_RULE = "RSK-FIT-001"


def check_portfolio(
    db: Session, p: Portfolio, now: datetime, policy: Policy | None = None
) -> list[Alert]:
    """Run the monitoring rules on one portfolio (performance element)."""
    policy = policy or _policy()
    holdings = current_holdings(db, p)
    if not holdings:
        return []
    out: list[Alert] = []
    symbols = [h["symbol"] for h in holdings]
    weights = {h["symbol"]: float(h["weight"]) for h in holdings}
    insts = {
        i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(symbols)))
    }

    def name(s: str) -> str:
        return insts[s].name if s in insts else s

    def add(a: Alert | None) -> None:
        if a is not None:
            out.append(a)

    # Rule M1: data for a holding has gone stale (no learning: a data fact, not a preference).
    stale_now = stale_symbols(db, symbols, now)
    # A stale-price alert describes a condition, not an event: once the holding's prices have
    # caught up it is closed as "resolved", so a past delay is never presented as a current one.
    for old in db.scalars(
        select(Alert).where(
            Alert.user_id == p.user_id,
            Alert.portfolio_id == p.id,
            Alert.kind == "stale",
            Alert.status == "open",
        )
    ):
        if old.subject not in stale_now:
            old.status = "resolved"
            old.decided_at = now
    for s in sorted(stale_now):
        add(
            _raise(
                db,
                p,
                kind="stale",
                severity="medium",
                subject=s,
                title=f"Prices for {name(s)} haven't updated",
                text="Quantara is showing the last known price. Figures that use it may be out of date.",
                action=None,
                evidence={"symbol": s},
                now=now,
                policy=policy,
            )
        )

    # Rule M2: one holding moved more than θ over the last few sessions.
    theta = threshold(db, p.user_id, "price_move", policy)
    look = int(policy.data["lookback_sessions"])
    series = load_closes(db, [s for s in symbols if s != CASH])
    for s, cs in series.items():
        c = cs.closes
        if len(c) <= look or weights.get(s, 0.0) <= 0:
            continue
        move = float(c.iloc[-1] / c.iloc[-1 - look] - 1.0)
        if abs(move) >= theta:
            up = move > 0
            add(
                _raise(
                    db,
                    p,
                    kind="price_move",
                    severity="medium" if abs(move) < 2 * theta else "high",
                    subject=s,
                    title=f"{name(s)} {'rose' if up else 'fell'} {abs(move):.0%} in {look} days",
                    text=(
                        f"It is {weights[s]:.0%} of this portfolio. Large moves change how much of "
                        "your money is in it and can be worth a look."
                    ),
                    action="portfolio",
                    evidence={
                        "symbol": s,
                        "move": round(move, 6),
                        "threshold": theta,
                        "sessions": look,
                        "as_of": str(c.index[-1]),
                    },
                    now=now,
                    policy=policy,
                )
            )

    # Rule M3 and M4: risk band breach and new high-severity findings (via the Risk Agent).
    analytics = portfolio_analytics(db, holdings, lookback="1Y")
    if analytics.available:
        risk_policy = load_policy("risk_limits")
        cls, _ = profile_for(db, p.user_id, risk_policy)
        vol_max = float(risk_policy.data["profiles"][cls]["vol_max"])
        vol = analytics.volatility.value
        band = threshold(db, p.user_id, "risk_band", policy)
        if vol is not None and vol > vol_max * band:
            add(
                _raise(
                    db,
                    p,
                    kind="risk_band",
                    severity="high",
                    subject=None,
                    title="This portfolio is swinging more than your profile allows",
                    text=(
                        f"Over the last year it typically moved about {vol:.0%} a year; your "
                        f"profile's limit is {vol_max:.0%}. Consider reviewing it."
                    ),
                    action="improve",
                    evidence={"volatility": round(vol, 6), "vol_max": vol_max, "band": band},
                    now=now,
                    policy=policy,
                )
            )
        diag = diagnose(db, holdings, analytics, user_id=p.user_id, now=now, persist=False)
        for ins in diag.insights:
            # RSK-FIT-001 (volatility above the profile) is Rule M3's subject, with its learned
            # band; raising it here as well would show the investor the same alert twice.
            if ins.severity != "high" or ins.rule_id == VOL_FIT_RULE:
                continue
            add(
                _raise(
                    db,
                    p,
                    kind="risk_finding",
                    severity="high",
                    subject=ins.rule_id,
                    title=ins.title,
                    text=ins.text,
                    action="risk",
                    evidence={"rule_id": ins.rule_id, **{k: v for k, v in ins.evidence.items()}},
                    now=now,
                    policy=policy,
                )
            )

    # Problem generator: suggest a what-if review when none happened recently.
    due = now - timedelta(days=int(policy.data["review_due_days"]))
    created = p.created_at if p.created_at.tzinfo else p.created_at.replace(tzinfo=UTC)
    if created <= due and not _recent_open(db, p.user_id, p.id, "review_due", None, due):
        add(
            _raise(
                db,
                p,
                kind="review_due",
                severity="info",
                subject=None,
                title="Time for a check-up",
                text="See how this portfolio would have done in past market falls.",
                action="scenarios",
                evidence={"days": int(policy.data["review_due_days"])},
                now=now,
                policy=policy,
            )
        )
    return out


def _learn(
    db: Session,
    user_id: uuid.UUID,
    kind: str,
    signal: float,
    reason: str,
    now: datetime,
    policy: Policy,
) -> tuple[float, float] | None:
    """Learning element: bounded multiplicative update of θ for (user, kind)."""
    spec = policy.data["thresholds"].get(kind)
    if spec is None or signal == 0:
        return None
    row = db.scalar(
        select(MonitorThreshold).where(
            MonitorThreshold.user_id == user_id, MonitorThreshold.kind == kind
        )
    )
    old = float(row.value) if row else float(spec["default"])
    alpha = float(policy.data["learning_rate"])
    new = float(np.clip(old * (1.0 + alpha * signal), float(spec["min"]), float(spec["max"])))
    if row is None:
        row = MonitorThreshold(user_id=user_id, kind=kind, value=new, updates=0)
        db.add(row)
    row.value = new
    row.updates += 1
    row.updated_at = now
    db.flush()
    append_record(
        db,
        DecisionRecordType.LEARNING_UPDATE,
        {
            "kind": kind,
            "old": old,
            "new": new,
            "signal": signal,
            "reason": reason,
            "bounds": [spec["min"], spec["max"]],
            "policy": f"{policy.policy_id}@{policy.version}",
        },
        user_id=user_id,
        now=now,
    )
    return old, new


def give_feedback(
    db: Session, user_id: uuid.UUID, alert_id: uuid.UUID, feedback: str, now: datetime
) -> Alert | None:
    """Critic input from the investor. Returns None when the alert is not theirs."""
    a = db.get(Alert, alert_id)
    if a is None or a.user_id != user_id:
        return None
    policy = _policy()
    if feedback == "dismiss":
        a.status = "dismissed"
    else:
        a.feedback = feedback
        a.status = "done"
    a.decided_at = now
    signal = {"useful": -1.0, "not_useful": 1.0}.get(feedback, 0.0)
    append_record(
        db,
        DecisionRecordType.ALERT_FEEDBACK,
        {"alert_id": str(a.id), "kind": a.kind, "feedback": feedback, "reward": -signal},
        user_id=user_id,
        now=now,
    )
    _learn(db, user_id, a.kind, signal, f"feedback:{feedback}", now, policy)
    return a


def label_outcomes(db: Session, now: datetime, policy: Policy | None = None) -> int:
    """Critic: label price alerts once `outcome_sessions` have passed (adverse vs calm)."""
    policy = policy or _policy()
    n = int(policy.data["outcome_sessions"])
    adverse = float(policy.data["adverse_drawdown"])
    pending = db.scalars(
        select(Alert).where(Alert.outcome.is_(None), Alert.kind.in_(("price_move", "risk_band")))
    ).all()
    labelled = 0
    for a in pending:
        p = db.get(Portfolio, a.portfolio_id) if a.portfolio_id else None
        if p is None:
            continue
        holdings = [h for h in current_holdings(db, p) if h["symbol"] != CASH]
        if not holdings:
            continue
        series = load_closes(db, [h["symbol"] for h in holdings])
        if len(series) != len(holdings):
            continue
        start = a.created_at.date()
        paths = []
        for h in holdings:
            c = series[h["symbol"]].closes
            after = c[c.index >= start]
            if len(after) <= n:
                break
            paths.append(float(h["weight"]) * (after.iloc[: n + 1] / after.iloc[0]).to_numpy())
        else:
            value = np.sum(paths, axis=0)
            mdd = float(np.min(value / np.maximum.accumulate(value) - 1.0))
            a.outcome = "adverse" if mdd <= -adverse else "calm"
            labelled += 1
            # A calm outcome nudges towards fewer alerts; an adverse one towards more.
            _learn(
                db,
                a.user_id,
                a.kind,
                0.5 if a.outcome == "calm" else -0.5,
                f"outcome:{a.outcome}",
                now,
                policy,
            )
    return labelled


def run_monitoring(
    db: Session, now: datetime | None = None, user_id: uuid.UUID | None = None
) -> RunSummary:
    now = now or datetime.now(UTC)
    policy = _policy()
    q = select(Portfolio).where(Portfolio.archived.is_(False), Portfolio.current_version > 0)
    if user_id is not None:
        q = q.where(Portfolio.user_id == user_id)
    summary = RunSummary()
    for p in db.scalars(q).all():
        summary.portfolios += 1
        summary.raised += len(check_portfolio(db, p, now, policy))
    summary.labelled = label_outcomes(db, now, policy)
    return summary


def learning_log(db: Session, limit: int = 50) -> list[dict[str, Any]]:
    rows = db.scalars(
        select(DecisionRecord)
        .where(DecisionRecord.type == DecisionRecordType.LEARNING_UPDATE.value)
        .order_by(DecisionRecord.seq.desc())
        .limit(limit)
    ).all()
    return [{"at": r.ts.isoformat(), **r.payload} for r in rows]


def sort_alerts(alerts: list[Alert]) -> list[Alert]:
    return sorted(
        alerts,
        key=lambda a: (
            a.status != "open",
            SEVERITY_ORDER.get(a.severity, 9),
            -a.created_at.timestamp(),
        ),
    )
