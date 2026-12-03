"""Market data, watchlists, portfolios, proposals and investor profiles.

Revision ID: 0002_market_portfolio
Revises: 0001_baseline
Create Date: 2026-11-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0002_market_portfolio"
down_revision: str | None = "0001_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOW = sa.func.now()


def upgrade() -> None:
    op.create_table(
        "instrument",
        sa.Column("symbol", sa.String(24), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("type", sa.String(16), nullable=False),
        sa.Column("asset_class", sa.String(24), nullable=False),
        sa.Column("sector", sa.String(48)),
        sa.Column("region", sa.String(32)),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("tier", sa.String(1), nullable=False),
        sa.Column("investable", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("tracks", sa.String(24)),
        sa.Column("reference_source", sa.String(120), nullable=False),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint(
            "type IN ('EQUITY','ETF','CRYPTO_SPOT','INDEX','RATE','CASH')", name="instrument_type"
        ),
        sa.CheckConstraint("tier IN ('C','S','X')", name="instrument_tier"),
        sa.CheckConstraint("type <> 'INDEX' OR NOT investable", name="index_not_investable"),
    )
    op.create_table(
        "price_bar_daily",
        sa.Column(
            "symbol",
            sa.String(24),
            sa.ForeignKey("instrument.symbol", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("session_date", sa.Date, primary_key=True),
        sa.Column("open", sa.Float, nullable=False),
        sa.Column("high", sa.Float, nullable=False),
        sa.Column("low", sa.Float, nullable=False),
        sa.Column("close", sa.Float, nullable=False),
        sa.Column("volume", sa.Float, nullable=False),
        sa.Column("adj_basis", sa.String(16), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("quality", sa.String(16), nullable=False, server_default="ok"),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("open > 0 AND high > 0 AND low > 0 AND close > 0", name="bar_positive"),
        sa.CheckConstraint(
            "low <= LEAST(open, close) AND GREATEST(open, close) <= high", name="bar_ohlc"
        ),
        sa.CheckConstraint(
            "adj_basis IN ('split_dividend','reconstructed','split_only')", name="bar_basis"
        ),
    )
    op.create_index("ix_price_bar_daily_date", "price_bar_daily", ["session_date"])
    op.create_table(
        "rate_observation",
        sa.Column("series_id", sa.String(24), primary_key=True),
        sa.Column("obs_date", sa.Date, primary_key=True),
        sa.Column("value_pct", sa.Float, nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "ingestion_run",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("trigger", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("rows_written", sa.BigInteger, nullable=False, server_default="0"),
        sa.Column("detail", pg.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
    )
    op.create_table(
        "provider_request",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("symbol", sa.String(24)),
        sa.Column("status", sa.BigInteger),
    )
    op.create_index("ix_provider_request_provider_ts", "provider_request", ["provider", "ts"])
    op.create_table(
        "watchlist_item",
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "symbol",
            sa.String(24),
            sa.ForeignKey("instrument.symbol", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    )
    op.create_table(
        "portfolio",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("goal", sa.String(32), nullable=False, server_default="grow"),
        sa.Column("notional_usd", sa.Float),
        sa.Column("current_version", sa.Integer, nullable=False, server_default="0"),
        sa.Column("archived", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.CheckConstraint("notional_usd IS NULL OR notional_usd > 0", name="portfolio_notional"),
    )
    op.create_index("ix_portfolio_user", "portfolio", ["user_id"])
    op.create_table(
        "portfolio_version",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "portfolio_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("portfolio.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("holdings", pg.JSONB, nullable=False),
        sa.Column("proposal_id", pg.UUID(as_uuid=True)),
        sa.Column("decision_seq", sa.Integer),
        sa.Column("note", sa.Text, nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.UniqueConstraint("portfolio_id", "version"),
    )
    op.create_table(
        "proposal",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "portfolio_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("portfolio.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("base_version", sa.Integer, nullable=False),
        sa.Column("holdings", pg.JSONB, nullable=False),
        sa.Column("summary", sa.Text, nullable=False, server_default=""),
        sa.Column("rationale", pg.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint(
            "status IN ('pending','approved','rejected','superseded')", name="proposal_status"
        ),
    )
    op.create_table(
        "investor_profile",
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("answers", pg.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("risk_class", sa.String(24)),
        sa.Column("trace", pg.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW),
    )


def downgrade() -> None:
    for table in (
        "investor_profile",
        "proposal",
        "portfolio_version",
        "portfolio",
        "watchlist_item",
        "provider_request",
        "ingestion_run",
        "rate_observation",
        "price_bar_daily",
        "instrument",
    ):
        op.drop_table(table)
