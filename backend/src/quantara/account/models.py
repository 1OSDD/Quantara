"""Account tables. Every row belongs to one user; every query filters by that user."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from quantara.core.db import Base


class UserSettings(Base):
    """Onboarding progress, stated goal and restrictions, and display preferences."""

    __tablename__ = "user_settings"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    # {"step": str, "answers": {...}, "completed_at": iso | None, "first_portfolio": str | None}
    onboarding: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    # {"goal": str | None, "exclusions": [str], "theme": "light" (default) | "dark" | "system"}
    preferences: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AdvisorConversation(Base):
    """A saved advisor chat as the investor saw it (questions, verified answers, visual blocks).

    This is display history, so a chat can be reopened on another device. It is never used as
    evidence: numbers in new answers still come only from tools (ADR-036)."""

    __tablename__ = "advisor_conversation"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (Index("ix_advisor_conversation_user", "user_id", "updated_at"),)
