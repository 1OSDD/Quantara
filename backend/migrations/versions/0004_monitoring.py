"""Monitoring alerts and learned thresholds.

Revision ID: 0004_monitoring
Revises: 0003_inference_trace
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0004_monitoring"
down_revision: str | None = "0003_inference_trace"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "alert",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "portfolio_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("portfolio.id", ondelete="CASCADE"),
        ),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("severity", sa.String(12), nullable=False),
        sa.Column("subject", sa.String(40)),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("action", sa.String(24)),
        sa.Column("evidence", pg.JSONB, nullable=False, server_default="{}"),
        sa.Column("status", sa.String(12), nullable=False, server_default="open"),
        sa.Column("feedback", sa.String(12)),
        sa.Column("outcome", sa.String(12)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('open','dismissed','done')", name="alert_status"),
        sa.CheckConstraint(
            "feedback IS NULL OR feedback IN ('useful','not_useful')", name="alert_feedback"
        ),
    )
    op.create_index("ix_alert_user_id", "alert", ["user_id"])
    op.create_index("ix_alert_created_at", "alert", ["created_at"])
    op.create_table(
        "monitor_threshold",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("value", sa.Float, nullable=False),
        sa.Column("updates", sa.Integer, nullable=False, server_default="0"),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("user_id", "kind", name="uq_monitor_threshold"),
    )


def downgrade() -> None:
    op.drop_table("monitor_threshold")
    op.drop_table("alert")
