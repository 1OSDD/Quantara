"""Stored inference traces (docs/INTELLIGENCE_DESIGN.md §3.4 trace schema).

A trace records the initial facts, every match-select-fire cycle with its conflict set and the
reason the winning rule won, suppressions, conclusions and the rule base / policy versions used.
Traces are shown only in the technical area; investors see the plain-language conclusions.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from quantara.core.db import Base
from quantara.core.ids import uuid7


class InferenceTrace(Base):
    __tablename__ = "inference_trace"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="CASCADE"), index=True
    )
    subject_type: Mapped[str] = mapped_column(String(24), nullable=False)  # portfolio | profile
    subject_id: Mapped[str | None] = mapped_column(String(64))
    engine: Mapped[str] = mapped_column(String(16), nullable=False)  # forward | backward
    rulebase_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    policy_ref: Mapped[str | None] = mapped_column(String(80))
    summary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    trace: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
