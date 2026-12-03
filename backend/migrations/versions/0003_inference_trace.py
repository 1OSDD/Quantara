"""Inference traces for the knowledge engine.

Revision ID: 0003_inference_trace
Revises: 0002_market_portfolio
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0003_inference_trace"
down_revision: str | None = "0002_market_portfolio"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inference_trace",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id", pg.UUID(as_uuid=True), sa.ForeignKey("app_user.id", ondelete="CASCADE")
        ),
        sa.Column("subject_type", sa.String(24), nullable=False),
        sa.Column("subject_id", sa.String(64)),
        sa.Column("engine", sa.String(16), nullable=False),
        sa.Column("rulebase_ref", sa.String(80), nullable=False),
        sa.Column("policy_ref", sa.String(80)),
        sa.Column("summary", pg.JSONB, nullable=False, server_default="{}"),
        sa.Column("trace", pg.JSONB, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("engine IN ('forward','backward')", name="trace_engine"),
    )
    op.create_index("ix_inference_trace_user_id", "inference_trace", ["user_id"])
    op.create_index("ix_inference_trace_created_at", "inference_trace", ["created_at"])


def downgrade() -> None:
    op.drop_table("inference_trace")
