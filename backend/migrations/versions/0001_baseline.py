"""P0 baseline: users, sessions, audit events, hash-chained decision records.

Immutability: ``decision_record`` and ``audit_event`` reject UPDATE and DELETE via triggers
(docs/GOVERNANCE.md §4). This applies to every role including the table owner; only a
superuser can drop the trigger, which is the documented limitation of tamper *evidence*.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "app_user",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("roles", pg.ARRAY(sa.String(32)), nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("pseudonym_id", sa.String(16), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *_timestamps(),
        sa.UniqueConstraint("email", name="uq_app_user_email"),
        sa.UniqueConstraint("pseudonym_id", name="uq_app_user_pseudonym_id"),
        sa.CheckConstraint("email = lower(email)", name="ck_app_user_email_lowercase"),
        sa.CheckConstraint("cardinality(roles) >= 1", name="ck_app_user_has_role"),
        sa.CheckConstraint(
            "roles <@ ARRAY['investor','knowledge_engineer','auditor','admin']::varchar[]",
            name="ck_app_user_known_roles",
        ),
    )

    op.create_table(
        "session",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE", name="fk_session_user_id_app_user"),
            nullable=False,
        ),
        sa.Column("csrf_token", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("ip", sa.String(64)),
        sa.Column("user_agent", sa.String(256)),
        *_timestamps(),
    )
    op.create_index("ix_session_user_id", "session", ["user_id"])

    op.create_table(
        "audit_event",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("ts", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("target", sa.String(320)),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("ip", sa.String(64)),
        sa.Column("details", pg.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.CheckConstraint("outcome IN ('success','failure')", name="ck_audit_event_outcome"),
    )
    op.create_index("ix_audit_event_action_target_ts", "audit_event", ["action", "target", "ts"])
    op.create_index("ix_audit_event_ts", "audit_event", ["ts"])

    op.create_table(
        "decision_record",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("seq", sa.BigInteger(), nullable=False),
        sa.Column("type", sa.String(48), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey(
                "app_user.id", ondelete="RESTRICT", name="fk_decision_record_user_id_app_user"
            ),
        ),
        sa.Column("user_pseudonym", sa.String(16)),
        sa.Column("session_id", sa.String(64)),
        sa.Column("payload", pg.JSONB(), nullable=False),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("hash", sa.String(64), nullable=False),
        sa.UniqueConstraint("seq", name="uq_decision_record_seq"),
        sa.UniqueConstraint("hash", name="uq_decision_record_hash"),
        sa.CheckConstraint("seq >= 1", name="ck_decision_record_seq_positive"),
        sa.CheckConstraint(
            "char_length(hash) = 64 AND char_length(prev_hash) = 64",
            name="ck_decision_record_hash_len",
        ),
    )
    op.create_index("ix_decision_record_user_id", "decision_record", ["user_id"])
    op.create_index("ix_decision_record_type_ts", "decision_record", ["type", "ts"])

    op.execute(
        """
        CREATE FUNCTION quantara_reject_mutation() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'table % is append-only (% rejected)', TG_TABLE_NAME, TG_OP
            USING ERRCODE = 'insufficient_privilege';
        END;
        $$;
        """
    )
    for table in ("decision_record", "audit_event"):
        op.execute(
            f"""
            CREATE TRIGGER {table}_append_only
            BEFORE UPDATE OR DELETE ON {table}
            FOR EACH ROW EXECUTE FUNCTION quantara_reject_mutation();
            """
        )
        op.execute(
            f"""
            CREATE TRIGGER {table}_no_truncate
            BEFORE TRUNCATE ON {table}
            FOR EACH STATEMENT EXECUTE FUNCTION quantara_reject_mutation();
            """
        )


def downgrade() -> None:
    for table in ("decision_record", "audit_event"):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_no_truncate ON {table}")
        op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}")
    op.execute("DROP FUNCTION IF EXISTS quantara_reject_mutation()")
    op.drop_table("decision_record")
    op.drop_table("audit_event")
    op.drop_index("ix_session_user_id", table_name="session")
    op.drop_table("session")
    op.drop_table("app_user")
