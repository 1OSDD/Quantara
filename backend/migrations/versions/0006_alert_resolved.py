"""Alerts can be closed by the system as "resolved" when the condition they describe has cleared.

A stale-price alert describes a data condition. Once prices catch up the Monitoring Agent marks
it resolved, so a past delay is never shown as a current one. Additive only: the check constraint
gains one allowed value; no row is changed.

Revision ID: 0006_alert_resolved
Revises: 0005_accounts
Create Date: 2026-12-03
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_alert_resolved"
down_revision: str | None = "0005_accounts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_alert_alert_status"), "alert", type_="check")
    op.create_check_constraint(
        "alert_status", "alert", "status IN ('open','dismissed','done','resolved')"
    )


def downgrade() -> None:
    # The older schema has no "resolved": such alerts become "done" (closed) before it returns.
    op.execute("UPDATE alert SET status = 'done' WHERE status = 'resolved'")
    op.drop_constraint(op.f("ck_alert_alert_status"), "alert", type_="check")
    op.create_check_constraint("alert_status", "alert", "status IN ('open','dismissed','done')")
