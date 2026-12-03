"""Portfolio endpoints: create, review proposals, approve/reject, analytics, history."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from quantara.api.deps import AUTHENTICATED, Authenticated, DbSession
from quantara.core.errors import ErrorCode, QuantaraError
from quantara.data.models import Instrument
from quantara.governance.audit import record_audit
from quantara.portfolio.analytics import Lookback, PortfolioAnalytics, portfolio_analytics
from quantara.portfolio.diagnosis import RiskDiagnosis, diagnose
from quantara.portfolio.models import Portfolio, PortfolioVersion, Proposal
from quantara.portfolio.optimize import OptimizationView, OptimizeIn, optimize
from quantara.portfolio.service import (
    GOALS,
    HoldingsIn,
    create_portfolio,
    current_holdings,
    decide,
    owned_portfolio,
    propose,
)
from quantara.portfolio.whatif import (
    PRESETS,
    BacktestIn,
    BacktestView,
    HistoryView,
    ShockIn,
    ShockPreset,
    ShockView,
    backtest,
    history,
    shock,
)

router = APIRouter(prefix="/api/v1", tags=["portfolios"])


class HoldingOut(BaseModel):
    symbol: str
    name: str
    asset_class: str
    weight: float


class ProposalOut(BaseModel):
    id: uuid.UUID
    portfolio_id: uuid.UUID
    source: str
    status: str
    base_version: int
    summary: str
    created_at: datetime
    decided_at: datetime | None
    holdings: list[HoldingOut]
    changes: list[dict[str, Any]]
    rationale: dict[str, Any]


class PortfolioOut(BaseModel):
    id: uuid.UUID
    name: str
    goal: str
    notional_usd: float | None
    current_version: int
    created_at: datetime
    holdings: list[HoldingOut]
    pending_proposals: int


class VersionOut(BaseModel):
    version: int
    created_at: datetime
    note: str
    decision_seq: int | None
    holdings: list[HoldingOut]


class PortfolioDetail(PortfolioOut):
    versions: list[VersionOut]
    proposals: list[ProposalOut]


class PortfolioCreate(HoldingsIn):
    name: str = Field(min_length=1, max_length=80)
    goal: str = Field(default="grow")
    notional_usd: float | None = Field(default=None, gt=0, le=1e12)


class ProposalCreate(HoldingsIn):
    summary: str = Field(default="Changes made by you.", max_length=500)


class PreviewIn(HoldingsIn):
    lookback: Lookback = "1Y"
    notional_usd: float | None = Field(default=None, gt=0, le=1e12)


def _named(db: DbSession, holdings: list[dict[str, Any]]) -> list[HoldingOut]:
    symbols = [h["symbol"] for h in holdings]
    info = {
        s: (n, c)
        for s, n, c in db.execute(
            select(Instrument.symbol, Instrument.name, Instrument.asset_class).where(
                Instrument.symbol.in_(symbols)
            )
        )
    }
    return [
        HoldingOut(
            symbol=h["symbol"],
            name=info.get(h["symbol"], (h["symbol"], ""))[0],
            asset_class=info.get(h["symbol"], ("", "unknown"))[1],
            weight=float(h["weight"]),
        )
        for h in sorted(holdings, key=lambda h: -float(h["weight"]))
    ]


def _changes(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[dict[str, Any]]:
    old = {h["symbol"]: float(h["weight"]) for h in before}
    new = {h["symbol"]: float(h["weight"]) for h in after}
    out = []
    for s in sorted(set(old) | set(new)):
        a, b = old.get(s, 0.0), new.get(s, 0.0)
        if abs(a - b) > 1e-9:
            kind = "add" if a == 0 else "remove" if b == 0 else "increase" if b > a else "decrease"
            out.append({"symbol": s, "from": a, "to": b, "kind": kind})
    return sorted(out, key=lambda c: -abs(c["to"] - c["from"]))


def _proposal_out(db: DbSession, pr: Proposal, base: list[dict[str, Any]]) -> ProposalOut:
    return ProposalOut(
        id=pr.id,
        portfolio_id=pr.portfolio_id,
        source=pr.source,
        status=pr.status,
        base_version=pr.base_version,
        summary=pr.summary,
        created_at=pr.created_at,
        decided_at=pr.decided_at,
        holdings=_named(db, pr.holdings),
        changes=_changes(base, pr.holdings),
        rationale=pr.rationale,
    )


def _portfolio_out(db: DbSession, p: Portfolio) -> PortfolioOut:
    pending = db.scalar(
        select(func.count())
        .select_from(Proposal)
        .where(Proposal.portfolio_id == p.id, Proposal.status == "pending")
    )
    return PortfolioOut(
        id=p.id,
        name=p.name,
        goal=p.goal,
        notional_usd=p.notional_usd,
        current_version=p.current_version,
        created_at=p.created_at,
        holdings=_named(db, current_holdings(db, p)),
        pending_proposals=int(pending or 0),
    )


@router.get("/portfolios", response_model=list[PortfolioOut], dependencies=[Depends(AUTHENTICATED)])
def list_portfolios(db: DbSession, ctx: Authenticated) -> list[PortfolioOut]:
    rows = db.scalars(
        select(Portfolio)
        .where(Portfolio.user_id == ctx.user_id, Portfolio.archived.is_(False))
        .order_by(Portfolio.created_at)
    )
    return [_portfolio_out(db, p) for p in rows]


@router.post(
    "/portfolios",
    response_model=ProposalOut,
    status_code=201,
    dependencies=[Depends(AUTHENTICATED)],
)
def create(db: DbSession, ctx: Authenticated, body: PortfolioCreate) -> ProposalOut:
    """Creates the portfolio and a proposal with its first holdings; nothing is held until the
    proposal is approved."""
    if body.goal not in GOALS:
        body.goal = "grow"
    _p, pr = create_portfolio(
        db,
        ctx,
        name=body.name,
        goal=body.goal,
        notional_usd=body.notional_usd,
        holdings=body.holdings,
    )
    return _proposal_out(db, pr, [])


@router.get(
    "/portfolios/{portfolio_id}",
    response_model=PortfolioDetail,
    dependencies=[Depends(AUTHENTICATED)],
)
def detail(db: DbSession, ctx: Authenticated, portfolio_id: uuid.UUID) -> PortfolioDetail:
    p = owned_portfolio(db, ctx, portfolio_id)
    versions = db.scalars(
        select(PortfolioVersion)
        .where(PortfolioVersion.portfolio_id == p.id)
        .order_by(PortfolioVersion.version.desc())
    ).all()
    proposals = db.scalars(
        select(Proposal)
        .where(Proposal.portfolio_id == p.id)
        .order_by(Proposal.created_at.desc())
        .limit(20)
    ).all()
    current = current_holdings(db, p)
    return PortfolioDetail(
        **_portfolio_out(db, p).model_dump(),
        versions=[
            VersionOut(
                version=v.version,
                created_at=v.created_at,
                note=v.note,
                decision_seq=v.decision_seq,
                holdings=_named(db, v.holdings),
            )
            for v in versions
        ],
        proposals=[_proposal_out(db, pr, current) for pr in proposals],
    )


@router.delete("/portfolios/{portfolio_id}", status_code=204, dependencies=[Depends(AUTHENTICATED)])
def archive(db: DbSession, ctx: Authenticated, portfolio_id: uuid.UUID) -> None:
    p = owned_portfolio(db, ctx, portfolio_id)
    p.archived = True
    record_audit(
        db, actor=str(ctx.user_id), action="portfolio.archive", outcome="success", target=str(p.id)
    )


@router.get(
    "/portfolios/{portfolio_id}/analytics",
    response_model=PortfolioAnalytics,
    dependencies=[Depends(AUTHENTICATED)],
)
def analytics(
    db: DbSession,
    ctx: Authenticated,
    portfolio_id: uuid.UUID,
    lookback: Annotated[Lookback, Query()] = "1Y",
) -> PortfolioAnalytics:
    p = owned_portfolio(db, ctx, portfolio_id)
    holdings = current_holdings(db, p)
    if not holdings:
        holdings = [{"symbol": "CASH", "weight": 1.0}]
    return portfolio_analytics(db, holdings, lookback=lookback, notional=p.notional_usd)


@router.post(
    "/analytics/preview", response_model=PortfolioAnalytics, dependencies=[Depends(AUTHENTICATED)]
)
def preview(db: DbSession, body: PreviewIn) -> PortfolioAnalytics:
    """Analyse a draft mix without saving anything."""
    return portfolio_analytics(
        db,
        [h.model_dump() for h in body.holdings],
        lookback=body.lookback,
        notional=body.notional_usd,
    )


@router.post(
    "/portfolios/{portfolio_id}/proposals",
    response_model=ProposalOut,
    status_code=201,
    dependencies=[Depends(AUTHENTICATED)],
)
def create_proposal(
    db: DbSession, ctx: Authenticated, portfolio_id: uuid.UUID, body: ProposalCreate
) -> ProposalOut:
    p = owned_portfolio(db, ctx, portfolio_id)
    base = current_holdings(db, p)
    pr = propose(db, ctx, p, body.holdings, source="user", summary=body.summary)
    return _proposal_out(db, pr, base)


@router.get(
    "/proposals/{proposal_id}", response_model=ProposalOut, dependencies=[Depends(AUTHENTICATED)]
)
def get_proposal(db: DbSession, ctx: Authenticated, proposal_id: uuid.UUID) -> ProposalOut:
    pr = db.get(Proposal, proposal_id)
    if pr is None or pr.user_id != ctx.user_id:
        raise QuantaraError(ErrorCode.NOT_FOUND, "Proposal not found.", status=404)
    p = owned_portfolio(db, ctx, pr.portfolio_id)
    return _proposal_out(db, pr, current_holdings(db, p))


@router.post(
    "/proposals/{proposal_id}/approve",
    response_model=ProposalOut,
    dependencies=[Depends(AUTHENTICATED)],
)
def approve(db: DbSession, ctx: Authenticated, proposal_id: uuid.UUID) -> ProposalOut:
    pr = decide(db, ctx, proposal_id, approve=True)
    return _proposal_out(db, pr, pr.holdings)


@router.post(
    "/proposals/{proposal_id}/reject",
    response_model=ProposalOut,
    dependencies=[Depends(AUTHENTICATED)],
)
def reject(db: DbSession, ctx: Authenticated, proposal_id: uuid.UUID) -> ProposalOut:
    pr = decide(db, ctx, proposal_id, approve=False)
    p = owned_portfolio(db, ctx, pr.portfolio_id)
    return _proposal_out(db, pr, current_holdings(db, p))


class RiskView(BaseModel):
    analytics: PortfolioAnalytics
    diagnosis: RiskDiagnosis


@router.get(
    "/portfolios/{portfolio_id}/risk",
    response_model=RiskView,
    dependencies=[Depends(AUTHENTICATED)],
)
def risk(
    db: DbSession,
    ctx: Authenticated,
    portfolio_id: uuid.UUID,
    lookback: Annotated[Lookback, Query()] = "1Y",
) -> RiskView:
    """Analytics plus rule-based risk insights for the portfolio's current holdings."""
    p = owned_portfolio(db, ctx, portfolio_id)
    holdings = current_holdings(db, p) or [{"symbol": "CASH", "weight": 1.0}]
    a = portfolio_analytics(db, holdings, lookback=lookback, notional=p.notional_usd)
    d = diagnose(db, holdings, a, user_id=ctx.user_id, now=datetime.now(UTC), subject_id=str(p.id))
    return RiskView(analytics=a, diagnosis=d)


@router.post("/risk/preview", response_model=RiskView, dependencies=[Depends(AUTHENTICATED)])
def risk_preview(db: DbSession, ctx: Authenticated, body: PreviewIn) -> RiskView:
    """Risk insights for a draft mix (nothing saved, no trace stored)."""
    holdings = [h.model_dump() for h in body.holdings]
    a = portfolio_analytics(db, holdings, lookback=body.lookback, notional=body.notional_usd)
    d = diagnose(db, holdings, a, user_id=ctx.user_id, now=datetime.now(UTC), persist=False)
    return RiskView(analytics=a, diagnosis=d)


@router.post(
    "/portfolios/{portfolio_id}/optimize",
    response_model=OptimizationView,
    dependencies=[Depends(AUTHENTICATED)],
)
def optimize_portfolio(
    db: DbSession, ctx: Authenticated, portfolio_id: uuid.UUID, body: OptimizeIn
) -> OptimizationView:
    """Suggested mixes for this portfolio (estimates of past behaviour, not forecasts).

    Nothing changes in the portfolio: a suggestion becomes a proposal only when the owner asks,
    and takes effect only after approval. The run is recorded as a hash-chained recommendation.
    """
    p = owned_portfolio(db, ctx, portfolio_id)
    holdings = current_holdings(db, p) or [{"symbol": "CASH", "weight": 1.0}]
    return optimize(
        db,
        user_id=ctx.user_id,
        portfolio_id=p.id,
        version=p.current_version,
        holdings=holdings,
        body=body,
    )


@router.get(
    "/scenarios/presets", response_model=list[ShockPreset], dependencies=[Depends(AUTHENTICATED)]
)
def scenario_presets() -> list[ShockPreset]:
    return list(PRESETS)


@router.post(
    "/portfolios/{portfolio_id}/scenarios/shock",
    response_model=ShockView,
    dependencies=[Depends(AUTHENTICATED)],
)
def portfolio_shock(
    db: DbSession, ctx: Authenticated, portfolio_id: uuid.UUID, body: ShockIn
) -> ShockView:
    """Hypothetical what-if (conditional Gaussian propagation). Not a forecast."""
    p = owned_portfolio(db, ctx, portfolio_id)
    return shock(db, current_holdings(db, p), body)


@router.get(
    "/portfolios/{portfolio_id}/scenarios/history",
    response_model=HistoryView,
    dependencies=[Depends(AUTHENTICATED)],
)
def portfolio_history(db: DbSession, ctx: Authenticated, portfolio_id: uuid.UUID) -> HistoryView:
    """The current mix replayed through past market episodes, using actual prices only."""
    p = owned_portfolio(db, ctx, portfolio_id)
    return history(db, current_holdings(db, p))


@router.post(
    "/portfolios/{portfolio_id}/backtest",
    response_model=BacktestView,
    dependencies=[Depends(AUTHENTICATED)],
)
def portfolio_backtest(
    db: DbSession, ctx: Authenticated, portfolio_id: uuid.UUID, body: BacktestIn
) -> BacktestView:
    """Walk-forward comparison of strategies on this portfolio's investments (past data only)."""
    p = owned_portfolio(db, ctx, portfolio_id)
    return backtest(db, current_holdings(db, p), body)
