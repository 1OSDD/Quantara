"""The signed-in user's settings, onboarding progress and saved advisor chats."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from quantara.account import service as acct
from quantara.api.deps import AUTHENTICATED, Authenticated, DbSession

router = APIRouter(prefix="/api/v1/account", tags=["account"])
AUTH = [Depends(AUTHENTICATED)]


@router.get("/settings", response_model=acct.AccountSettings, dependencies=AUTH)
def get_settings(db: DbSession, ctx: Authenticated) -> acct.AccountSettings:
    return acct.get_settings(db, ctx.user_id)


@router.put("/onboarding", response_model=acct.AccountSettings, dependencies=AUTH)
def put_onboarding(
    db: DbSession, ctx: Authenticated, body: acct.Onboarding
) -> acct.AccountSettings:
    return acct.save_onboarding(db, ctx.user_id, body)


@router.put("/preferences", response_model=acct.AccountSettings, dependencies=AUTH)
def put_preferences(
    db: DbSession, ctx: Authenticated, body: acct.Preferences
) -> acct.AccountSettings:
    return acct.save_preferences(db, ctx.user_id, body)


@router.get("/conversations", response_model=list[acct.ConversationSummary], dependencies=AUTH)
def list_conversations(db: DbSession, ctx: Authenticated) -> list[acct.ConversationSummary]:
    return acct.list_conversations(db, ctx.user_id)


@router.get("/conversations/{cid}", response_model=acct.ConversationOut, dependencies=AUTH)
def get_conversation(db: DbSession, ctx: Authenticated, cid: str) -> acct.ConversationOut:
    return acct.get_conversation(db, ctx.user_id, cid)


@router.put("/conversations/{cid}", response_model=acct.ConversationSummary, dependencies=AUTH)
def put_conversation(
    db: DbSession, ctx: Authenticated, cid: str, body: acct.ConversationIn
) -> acct.ConversationSummary:
    return acct.save_conversation(db, ctx.user_id, cid, body)


@router.delete(
    "/conversations/{cid}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=AUTH,
)
def delete_conversation(db: DbSession, ctx: Authenticated, cid: str) -> Response:
    acct.delete_conversation(db, ctx.user_id, cid)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/conversations",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=AUTH,
)
def delete_all(db: DbSession, ctx: Authenticated) -> Response:
    acct.delete_all_conversations(db, ctx.user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
