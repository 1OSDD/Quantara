"""Self-service accounts: password resets, user settings and onboarding, saved advisor chats.

Additive only: no existing table or row is changed.

Revision ID: 0005_accounts
Revises: 0004_monitoring
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0005_accounts"
down_revision: str | None = "0004_monitoring"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _user_fk() -> sa.Column:
    return sa.Column(
        "user_id",
        pg.UUID(as_uuid=True),
        sa.ForeignKey("app_user.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "password_reset",
        sa.Column("id", sa.String(64), primary_key=True),
        _user_fk(),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_password_reset_user_id", "password_reset", ["user_id"])
    op.create_table(
        "user_settings",
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("onboarding", pg.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("preferences", pg.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "advisor_conversation",
        sa.Column("id", sa.String(64), primary_key=True),
        _user_fk(),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("body", pg.JSONB, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index(
        "ix_advisor_conversation_user", "advisor_conversation", ["user_id", "updated_at"]
    )


def downgrade() -> None:
    op.drop_table("advisor_conversation")
    op.drop_table("user_settings")
    op.drop_table("password_reset")
