"""Portfolio lifecycle: create, propose changes, approve/reject, read versions.

Rule (CLAUDE.md rule 3): persistent holdings change only when the owner approves a Proposal.
Approval writes an immutable ``PortfolioVersion`` and a ``proposal_decided`` decision record in
the hash chain. A proposal made against an older version is stale and cannot be approved.
"""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from quantara.core.errors import ErrorCode, QuantaraError
from quantara.data.models import Instrument
from quantara.governance.auth import AuthContext
from quantara.governance.chain import DecisionRecordType, append_record
from quantara.portfolio.models import Portfolio, PortfolioVersion, Proposal

MAX_HOLDINGS = 60
WEIGHT_TOLERANCE = 1e-6
GOALS = ("grow", "balanced", "preserve", "income")


class Holding(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    weight: float = Field(gt=0, le=1)


class HoldingsIn(BaseModel):
    holdings: list[Holding] = Field(min_length=1, max_length=MAX_HOLDINGS)

    @field_validator("holdings")
    @classmethod
    def _valid(cls, v: list[Holding]) -> list[Holding]:
        symbols = [h.symbol for h in v]
        if len(set(symbols)) != len(symbols):
            msg = "each investment can appear only once"
            raise ValueError(msg)
        total = math.fsum(h.weight for h in v)
        if abs(total - 1.0) > WEIGHT_TOLERANCE:
            msg = f"weights must add up to 100% (they add up to {total:.2%})"
            raise ValueError(msg)
        return v


def _error(
    message: str, status: int = 400, code: ErrorCode = ErrorCode.VALIDATION_FAILED
) -> QuantaraError:
    return QuantaraError(code, message, status=status)


def check_symbols(db: Session, holdings: list[Holding]) -> None:
    symbols = [h.symbol for h in holdings]
    found = {
        s
        for s, investable in db.execute(
            select(Instrument.symbol, Instrument.investable).where(Instrument.symbol.in_(symbols))
        )
        if investable
    }
    missing = [s for s in symbols if s not in found]
    if missing:
        raise _error(f"These can't be held in a portfolio: {', '.join(missing)}.")


def owned_portfolio(db: Session, ctx: AuthContext, portfolio_id: uuid.UUID) -> Portfolio:
    p = db.get(Portfolio, portfolio_id)
    if p is None or p.user_id != ctx.user_id or p.archived:
        raise _error("Portfolio not found.", 404, ErrorCode.NOT_FOUND)  # same for others' rows
    return p


def current_holdings(db: Session, p: Portfolio) -> list[dict[str, Any]]:
    if p.current_version == 0:
        return []
    v = db.scalar(
        select(PortfolioVersion).where(
            PortfolioVersion.portfolio_id == p.id, PortfolioVersion.version == p.current_version
        )
    )
    return list(v.holdings) if v else []


def create_portfolio(
    db: Session,
    ctx: AuthContext,
    *,
    name: str,
    goal: str,
    notional_usd: float | None,
    holdings: list[Holding],
    source: str = "user",
    rationale: dict[str, Any] | None = None,
) -> tuple[Portfolio, Proposal]:
    if goal not in GOALS:
        raise _error("Unknown goal.")
    check_symbols(db, holdings)
    p = Portfolio(user_id=ctx.user_id, name=name.strip(), goal=goal, notional_usd=notional_usd)
    db.add(p)
    db.flush()
    proposal = propose(
        db,
        ctx,
        p,
        holdings,
        source=source,
        summary="Initial holdings for a new portfolio.",
        rationale=rationale,
    )
    return p, proposal


def propose(
    db: Session,
    ctx: AuthContext,
    p: Portfolio,
    holdings: list[Holding],
    *,
    source: str,
    summary: str,
    rationale: dict[str, Any] | None = None,
) -> Proposal:
    check_symbols(db, holdings)
    proposal = Proposal(
        portfolio_id=p.id,
        user_id=ctx.user_id,
        source=source,
        base_version=p.current_version,
        holdings=[h.model_dump() for h in holdings],
        summary=summary,
        rationale=rationale or {},
    )
    db.add(proposal)
    db.flush()
    append_record(
        db,
        DecisionRecordType.PROPOSAL_CREATED,
        {
            "proposal_id": str(proposal.id),
            "portfolio_id": str(p.id),
            "source": source,
            "base_version": p.current_version,
            "holdings": proposal.holdings,
            "rationale": proposal.rationale,
        },
        user_id=ctx.user_id,
        user_pseudonym=ctx.pseudonym_id,
        session_id=ctx.session_id,
    )
    return proposal


def _owned_proposal(db: Session, ctx: AuthContext, proposal_id: uuid.UUID) -> Proposal:
    pr = db.get(Proposal, proposal_id)
    if pr is None or pr.user_id != ctx.user_id:
        raise _error("Proposal not found.", 404, ErrorCode.NOT_FOUND)
    if pr.status != "pending":
        raise _error("This proposal has already been decided.", 409, ErrorCode.GOV_PROPOSAL_STALE)
    return pr


def decide(db: Session, ctx: AuthContext, proposal_id: uuid.UUID, *, approve: bool) -> Proposal:
    pr = _owned_proposal(db, ctx, proposal_id)
    p = owned_portfolio(db, ctx, pr.portfolio_id)
    now = datetime.now(UTC)
    if approve and pr.base_version != p.current_version:
        pr.status, pr.decided_at = "superseded", now
        db.flush()
        raise _error(
            "The portfolio changed after this proposal was made. Please review a fresh one.",
            409,
            ErrorCode.GOV_PROPOSAL_STALE,
        )
    record = append_record(
        db,
        DecisionRecordType.PROPOSAL_DECIDED,
        {
            "proposal_id": str(pr.id),
            "portfolio_id": str(p.id),
            "decision": "approved" if approve else "rejected",
            "from_version": p.current_version,
            "to_version": p.current_version + 1 if approve else p.current_version,
        },
        user_id=ctx.user_id,
        user_pseudonym=ctx.pseudonym_id,
        session_id=ctx.session_id,
        now=now,
    )
    pr.decided_at = now
    if not approve:
        pr.status = "rejected"
        db.flush()
        return pr
    pr.status = "approved"
    p.current_version += 1
    db.add(
        PortfolioVersion(
            portfolio_id=p.id,
            version=p.current_version,
            holdings=pr.holdings,
            proposal_id=pr.id,
            decision_seq=record.seq,
            note=pr.summary,
        )
    )
    # Other pending proposals were made against the old version: they are now stale.
    for other in db.scalars(
        select(Proposal).where(
            Proposal.portfolio_id == p.id, Proposal.status == "pending", Proposal.id != pr.id
        )
    ):
        other.status, other.decided_at = "superseded", now
    db.flush()
    return pr
