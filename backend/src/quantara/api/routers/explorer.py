"""Market Explorer and watchlist endpoints, plus the admin ingestion trigger.

Symbols travel as query parameters because crypto pairs contain "/" (e.g. ``BTC/USD``).
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from quantara.api.deps import ADMIN_ONLY, AUTHENTICATED, AdminUser, Authenticated, DbSession
from quantara.core.errors import ErrorCode, QuantaraError
from quantara.data.ingestion import run_ingestion
from quantara.data.models import IngestionRun, Instrument, WatchlistItem
from quantara.governance.audit import record_audit
from quantara.universe.market import (
    Category,
    InstrumentDetail,
    InstrumentSummary,
    MarketOverview,
    MarketPage,
    PriceHistory,
    Range,
    Sort,
    instrument_detail,
    list_instruments,
    market_overview,
    market_page,
    price_history,
)

router = APIRouter(prefix="/api/v1", tags=["explorer"])


def _not_found(symbol: str) -> QuantaraError:
    return QuantaraError(ErrorCode.NOT_FOUND, f"We don't cover {symbol!r}.", status=404)


@router.get(
    "/instruments", response_model=list[InstrumentSummary], dependencies=[Depends(AUTHENTICATED)]
)
def instruments(
    db: DbSession,
    ctx: Authenticated,
    q: Annotated[str | None, Query(max_length=60)] = None,
    asset_class: Annotated[str | None, Query(max_length=24)] = None,
    watchlist: bool = False,
) -> list[InstrumentSummary]:
    return list_instruments(
        db,
        datetime.now(UTC),
        user_id=ctx.user_id,
        query=q,
        asset_class=asset_class,
        watchlist_only=watchlist,
    )


@router.get("/market/instruments", response_model=MarketPage, dependencies=[Depends(AUTHENTICATED)])
def market_instruments(  # noqa: PLR0917 (query parameters of one listing)
    db: DbSession,
    ctx: Authenticated,
    category: Category = "stocks",
    sector: Annotated[str | None, Query(max_length=48)] = None,
    q: Annotated[str | None, Query(max_length=60)] = None,
    sort: Sort = "size",
    descending: bool = True,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> MarketPage:
    return market_page(
        db,
        datetime.now(UTC),
        user_id=ctx.user_id,
        category=category,
        sector=sector,
        query=q,
        sort=sort,
        descending=descending,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/market/overview", response_model=MarketOverview, dependencies=[Depends(AUTHENTICATED)]
)
def overview(db: DbSession, ctx: Authenticated) -> MarketOverview:
    return market_overview(db, datetime.now(UTC), user_id=ctx.user_id)


@router.get("/instrument", response_model=InstrumentDetail, dependencies=[Depends(AUTHENTICATED)])
def instrument(
    db: DbSession, ctx: Authenticated, symbol: Annotated[str, Query(max_length=24)]
) -> InstrumentDetail:
    detail = instrument_detail(db, symbol, datetime.now(UTC), user_id=ctx.user_id)
    if detail is None:
        raise _not_found(symbol)
    return detail


@router.get(
    "/instrument/history", response_model=PriceHistory, dependencies=[Depends(AUTHENTICATED)]
)
def history(
    db: DbSession, symbol: Annotated[str, Query(max_length=24)], range: Range = "1Y"
) -> PriceHistory:
    out = price_history(db, symbol, range, datetime.now(UTC))
    if out is None:
        raise _not_found(symbol)
    return out


class WatchlistIn(BaseModel):
    symbol: str


@router.post("/watchlist", status_code=204, dependencies=[Depends(AUTHENTICATED)])
def watch_add(db: DbSession, ctx: Authenticated, body: WatchlistIn) -> None:
    if db.get(Instrument, body.symbol) is None:
        raise _not_found(body.symbol)
    db.execute(
        insert(WatchlistItem)
        .values(user_id=ctx.user_id, symbol=body.symbol)
        .on_conflict_do_nothing()
    )


@router.delete("/watchlist", status_code=204, dependencies=[Depends(AUTHENTICATED)])
def watch_remove(
    db: DbSession, ctx: Authenticated, symbol: Annotated[str, Query(max_length=24)]
) -> None:
    db.execute(
        delete(WatchlistItem).where(
            WatchlistItem.user_id == ctx.user_id, WatchlistItem.symbol == symbol
        )
    )


class IngestionRunOut(BaseModel):
    id: str
    started_at: datetime
    finished_at: datetime | None
    trigger: str
    status: str
    rows_written: int
    detail: dict[str, Any]


@router.get(
    "/admin/ingestion-runs",
    response_model=list[IngestionRunOut],
    dependencies=[Depends(ADMIN_ONLY)],
)
def ingestion_runs(db: DbSession) -> list[IngestionRunOut]:
    rows = db.scalars(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(20))
    return [
        IngestionRunOut(
            id=str(r.id),
            started_at=r.started_at,
            finished_at=r.finished_at,
            trigger=r.trigger,
            status=r.status,
            rows_written=r.rows_written,
            detail=r.detail,
        )
        for r in rows
    ]


@router.post("/admin/ingest", status_code=202, dependencies=[Depends(ADMIN_ONLY)])
def trigger_ingestion(request: Request, db: DbSession, ctx: AdminUser) -> dict[str, str]:
    """Start an ingestion run in the background (the advisory lock prevents overlaps)."""
    factory = request.app.state.session_factory
    settings = request.app.state.settings
    thread = threading.Thread(
        target=run_ingestion,
        args=(factory, settings),
        kwargs={"trigger": "manual"},
        name="manual-ingestion",
        daemon=True,
    )
    thread.start()
    record_audit(db, actor=str(ctx.user_id), action="data.ingest.manual", outcome="success")
    return {"status": "started"}
