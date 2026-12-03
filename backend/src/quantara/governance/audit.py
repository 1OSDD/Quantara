"""Audit events (security log). Append-only; see migration 0001 for the immutability trigger."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.governance.models import AuditEvent


def record_audit(
    db: Session,
    *,
    actor: str,
    action: str,
    outcome: str,
    target: str | None = None,
    ip: str | None = None,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor=actor, action=action, target=target, outcome=outcome, ip=ip, details=details or {}
    )
    db.add(event)
    db.flush()
    return event


def recent_audit(db: Session, *, limit: int = 50) -> list[AuditEvent]:
    return list(db.scalars(select(AuditEvent).order_by(AuditEvent.ts.desc()).limit(limit)))
