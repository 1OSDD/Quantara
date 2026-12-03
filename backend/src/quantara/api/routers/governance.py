"""Governance Center endpoints for P0: chain verification, decision records, audit log."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from quantara.api.deps import AUDIT_READERS, AUTHENTICATED, AuditReader, Authenticated, DbSession
from quantara.api.schemas import (
    AuditEventOut,
    ChainVerificationOut,
    DecisionRecordOut,
    DecisionRecordPage,
)
from quantara.governance.audit import recent_audit, record_audit
from quantara.governance.chain import verify_chain
from quantara.governance.models import DecisionRecord
from quantara.governance.rbac import Role

router = APIRouter(prefix="/api/v1/governance", tags=["governance"])


@router.get(
    "/chain/verify", response_model=ChainVerificationOut, dependencies=[Depends(AUTHENTICATED)]
)
def chain_verify(db: DbSession, ctx: Authenticated) -> ChainVerificationOut:
    result = verify_chain(db)
    record_audit(
        db,
        actor=str(ctx.user_id),
        action="chain.verify",
        outcome="success" if result.ok else "failure",
        details={
            "records_checked": result.records_checked,
            "first_broken_seq": result.first_broken_seq,
        },
    )
    return ChainVerificationOut(**result.model_dump())


@router.get(
    "/decision-records", response_model=DecisionRecordPage, dependencies=[Depends(AUTHENTICATED)]
)
def decision_records(
    db: DbSession,
    ctx: Authenticated,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DecisionRecordPage:
    """Auditors and admins see all records (pseudonymised); investors see their own records
    plus system records that belong to no user (row isolation, docs/GOVERNANCE.md §5)."""
    stmt = select(DecisionRecord)
    count_stmt = select(func.count(DecisionRecord.id))
    if not ({Role.AUDITOR, Role.ADMIN} & ctx.roles):
        scope = or_(DecisionRecord.user_id == ctx.user_id, DecisionRecord.user_id.is_(None))
        stmt = stmt.where(scope)
        count_stmt = count_stmt.where(scope)
    rows = db.scalars(stmt.order_by(DecisionRecord.seq.desc()).limit(limit).offset(offset))
    return DecisionRecordPage(
        items=[DecisionRecordOut.model_validate(r) for r in rows],
        total=int(db.scalar(count_stmt) or 0),
    )


@router.get("/audit", response_model=list[AuditEventOut], dependencies=[Depends(AUDIT_READERS)])
def audit_log(
    db: DbSession,
    _ctx: AuditReader,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[AuditEventOut]:
    return [AuditEventOut.model_validate(e) for e in recent_audit(db, limit=limit)]
