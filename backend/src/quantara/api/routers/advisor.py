"""AI investment advisor: chat (one reply or a server-sent event stream), memory, status."""

from __future__ import annotations

import asyncio
import json
import logging
import queue
import threading
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from quantara.api.deps import AUTHENTICATED, Authenticated, DbSession
from quantara.copilot.evidence import ConversationStore
from quantara.copilot.limits import AdvisorGuard
from quantara.copilot.service import AdvisorIn, AdvisorReply, AdvisorStatus, Cancelled, chat, status
from quantara.core.config import Settings

router = APIRouter(prefix="/api/v1/advisor", tags=["advisor"])
log = logging.getLogger(__name__)


def _store(request: Request) -> ConversationStore:
    store: ConversationStore = request.app.state.advisor_store
    return store


def _guard(request: Request) -> AdvisorGuard:
    guard: AdvisorGuard = request.app.state.advisor_guard
    return guard


@router.get("/status", response_model=AdvisorStatus, dependencies=[Depends(AUTHENTICATED)])
def advisor_status(request: Request) -> AdvisorStatus:
    settings: Settings = request.app.state.settings
    return status(settings)


@router.post("/chat", response_model=AdvisorReply, dependencies=[Depends(AUTHENTICATED)])
def advisor_chat(
    request: Request, db: DbSession, ctx: Authenticated, body: AdvisorIn
) -> AdvisorReply:
    """One advisor turn. Numbers come only from Quantara's tools; changes are only proposed."""
    settings: Settings = request.app.state.settings
    gateway = getattr(request.app.state, "advisor_gateway", None)  # tests inject a fake
    guard = _guard(request)
    limited = guard.acquire(ctx.user_id)
    usage: dict[str, Any] = {}
    try:
        return chat(
            db,
            ctx,
            settings,
            body,
            gateway=gateway,
            store=_store(request),
            limited=limited,
            usage_sink=usage,
        )
    finally:
        guard.release(ctx.user_id, float(usage.get("cost_usd") or 0.0))


def _sse(event: str, data: dict[str, Any]) -> bytes:
    return f"event: {event}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n".encode()


@router.post("/chat/stream", dependencies=[Depends(AUTHENTICATED)])
def advisor_chat_stream(request: Request, ctx: Authenticated, body: AdvisorIn) -> StreamingResponse:
    """The same turn as /chat, as server-sent events.

    Events: ``ack`` (conversation id, at once), ``progress`` (one per tool start/finish, emitted
    when the engine actually starts or finishes), ``final`` (the verified reply), ``cancelled``,
    ``error``. Answer text is only released in ``final``, after grounding. The turn runs in its own
    database transaction: it is committed only when the turn completes; a cancelled or failed turn
    is rolled back, so no proposal or record is left behind.
    """
    settings: Settings = request.app.state.settings
    gateway = getattr(request.app.state, "advisor_gateway", None)
    factory = request.app.state.session_factory
    store = _store(request)
    guard = _guard(request)
    limited = guard.acquire(ctx.user_id)  # before streaming starts, so a refusal is a plain 429
    usage: dict[str, Any] = {}
    events: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()
    cancel = threading.Event()

    def emit(event: str, data: dict[str, Any]) -> None:
        events.put((event, data))

    def work() -> None:
        db = factory()
        try:
            reply = chat(
                db,
                ctx,
                settings,
                body,
                gateway=gateway,
                store=store,
                emit=emit,
                cancelled=cancel.is_set,
                limited=limited,
                usage_sink=usage,
            )
            if cancel.is_set():
                db.rollback()
                emit("cancelled", {})
            else:
                db.commit()
                emit("final", reply.model_dump(mode="json"))
        except Cancelled:
            db.rollback()
            emit("cancelled", {})
        except Exception:
            db.rollback()
            log.exception("advisor stream failed")
            emit("error", {"message": "Something went wrong while answering. Please try again."})
        finally:
            db.close()
            guard.release(ctx.user_id, float(usage.get("cost_usd") or 0.0))
            events.put(None)

    threading.Thread(target=work, name="advisor-turn", daemon=True).start()

    async def stream() -> AsyncIterator[bytes]:
        while True:
            if await request.is_disconnected():
                cancel.set()
                return
            try:
                item = await asyncio.to_thread(events.get, True, 0.25)
            except queue.Empty:
                continue
            if item is None:
                return
            yield _sse(*item)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.delete(
    "/conversations/{conversation_id}", status_code=204, dependencies=[Depends(AUTHENTICATED)]
)
def forget_conversation(request: Request, ctx: Authenticated, conversation_id: str) -> None:
    """Delete this conversation's server-side memory at once (only the caller's own)."""
    _store(request).delete(ctx.user_id, conversation_id)


@router.delete("/conversations", status_code=204, dependencies=[Depends(AUTHENTICATED)])
def forget_all(request: Request, ctx: Authenticated) -> None:
    """Delete all of the caller's advisor memory on this server."""
    _store(request).delete_all(ctx.user_id)
