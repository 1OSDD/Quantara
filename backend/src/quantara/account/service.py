"""Account data for the signed-in user only. Every function takes the user id from the session,
never from the request body, so one user can never read or change another user's rows."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from quantara.account.models import AdvisorConversation, UserSettings
from quantara.core.errors import ErrorCode, QuantaraError

MAX_CONVERSATIONS = 60
MAX_CONVERSATION_BYTES = 600_000
GOALS = ("grow_wealth", "save_for_goal", "income", "preserve", "learn")


class Onboarding(BaseModel):
    step: str = Field(default="welcome", max_length=40)
    answers: dict[str, str] = Field(default_factory=dict, max_length=20)
    completed_at: datetime | None = None
    first_portfolio: Literal["build", "example", "advisor", "skipped"] | None = None


class Preferences(BaseModel):
    goal: Literal["grow_wealth", "save_for_goal", "income", "preserve", "learn"] | None = None
    exclusions: list[str] = Field(default_factory=list, max_length=20)
    # Light unless the investor chose otherwise; "system" (follow the device) is opt-in.
    theme: Literal["system", "light", "dark"] = "light"


class AccountSettings(BaseModel):
    onboarding: Onboarding
    preferences: Preferences


class ConversationSummary(BaseModel):
    id: str
    title: str
    updated_at: datetime


class ConversationIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    body: dict[str, Any]


class ConversationOut(ConversationSummary):
    body: dict[str, Any]


def _row(db: Session, user_id: uuid.UUID) -> UserSettings:
    row = db.get(UserSettings, user_id)
    if row is None:
        row = UserSettings(user_id=user_id, onboarding={}, preferences={})
        db.add(row)
        db.flush()
    return row


def get_settings(db: Session, user_id: uuid.UUID) -> AccountSettings:
    row = db.get(UserSettings, user_id)
    if row is None:
        return AccountSettings(onboarding=Onboarding(), preferences=Preferences())
    return AccountSettings(
        onboarding=Onboarding.model_validate(row.onboarding or {}),
        preferences=Preferences.model_validate(row.preferences or {}),
    )


def save_onboarding(db: Session, user_id: uuid.UUID, body: Onboarding) -> AccountSettings:
    row = _row(db, user_id)
    current = Onboarding.model_validate(row.onboarding or {})
    # Completion is kept once reached; answering again later only updates the answers.
    if current.completed_at and body.completed_at is None:
        body = body.model_copy(update={"completed_at": current.completed_at})
    row.onboarding = json.loads(body.model_dump_json())
    row.updated_at = datetime.now(UTC)
    return get_settings(db, user_id)


def save_preferences(db: Session, user_id: uuid.UUID, body: Preferences) -> AccountSettings:
    row = _row(db, user_id)
    clean = body.model_copy(
        update={"exclusions": sorted({x.strip()[:40] for x in body.exclusions if x.strip()})}
    )
    row.preferences = json.loads(clean.model_dump_json())
    row.updated_at = datetime.now(UTC)
    return get_settings(db, user_id)


def _key(user_id: uuid.UUID, cid: str) -> str:
    # The stored key includes the owner, so another user's id can never address this row.
    if not cid or len(cid) > 40 or not all(c.isalnum() or c in "-_" for c in cid):
        raise QuantaraError(ErrorCode.VALIDATION_FAILED, "Invalid conversation id.", status=400)
    return f"{user_id.hex[:20]}:{cid}"


def list_conversations(db: Session, user_id: uuid.UUID) -> list[ConversationSummary]:
    rows = db.scalars(
        select(AdvisorConversation)
        .where(AdvisorConversation.user_id == user_id)
        .order_by(AdvisorConversation.updated_at.desc())
        .limit(MAX_CONVERSATIONS)
    )
    return [
        ConversationSummary(id=r.id.split(":", 1)[1], title=r.title, updated_at=r.updated_at)
        for r in rows
    ]


def get_conversation(db: Session, user_id: uuid.UUID, cid: str) -> ConversationOut:
    r = db.get(AdvisorConversation, _key(user_id, cid))
    if r is None or r.user_id != user_id:
        raise QuantaraError(ErrorCode.NOT_FOUND, "Conversation not found.", status=404)
    return ConversationOut(id=cid, title=r.title, updated_at=r.updated_at, body=r.body)


def save_conversation(
    db: Session, user_id: uuid.UUID, cid: str, body: ConversationIn
) -> ConversationSummary:
    key = _key(user_id, cid)
    size = len(json.dumps(body.body, default=str))
    if size > MAX_CONVERSATION_BYTES:
        raise QuantaraError(
            ErrorCode.VALIDATION_FAILED,
            "This conversation is too long to save; start a new chat.",
            status=413,
        )
    now = datetime.now(UTC)
    r = db.get(AdvisorConversation, key)
    if r is None:
        r = AdvisorConversation(id=key, user_id=user_id, title=body.title, body=body.body)
        db.add(r)
        # Keep only the most recent chats per user.
        old = list(
            db.scalars(
                select(AdvisorConversation.id)
                .where(AdvisorConversation.user_id == user_id)
                .order_by(AdvisorConversation.updated_at.desc())
                .offset(MAX_CONVERSATIONS - 1)
            )
        )
        if old:
            db.execute(delete(AdvisorConversation).where(AdvisorConversation.id.in_(old)))
    elif r.user_id != user_id:  # unreachable by construction of the key; kept as a guard
        raise QuantaraError(ErrorCode.NOT_FOUND, "Conversation not found.", status=404)
    r.title = body.title
    r.body = body.body
    r.updated_at = now
    db.flush()
    return ConversationSummary(id=cid, title=r.title, updated_at=now)


def delete_conversation(db: Session, user_id: uuid.UUID, cid: str) -> None:
    db.execute(
        delete(AdvisorConversation).where(
            AdvisorConversation.id == _key(user_id, cid), AdvisorConversation.user_id == user_id
        )
    )


def delete_all_conversations(db: Session, user_id: uuid.UUID) -> None:
    db.execute(delete(AdvisorConversation).where(AdvisorConversation.user_id == user_id))
