"""Market-data persistence: instruments, daily bars, rate observations, ingestion runs.

Bars are stored exactly as a provider returned them (after L1 validation), tagged with their
price basis (ADR-030) and provider. Nothing here is computed or synthesised.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from quantara.core.db import Base
from quantara.core.ids import uuid7


class Instrument(Base):
    __tablename__ = "instrument"

    symbol: Mapped[str] = mapped_column(String(24), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)  # InstrumentType
    asset_class: Mapped[str] = mapped_column(String(24), nullable=False)
    sector: Mapped[str | None] = mapped_column(String(48))
    region: Mapped[str | None] = mapped_column(String(32))
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tier: Mapped[str] = mapped_column(String(1), nullable=False)  # C | S | X
    investable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    tracks: Mapped[str | None] = mapped_column(String(24))  # e.g. SPY tracks the S&P 500
    reference_source: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PriceBarDaily(Base):
    __tablename__ = "price_bar_daily"
    __table_args__ = (Index("ix_price_bar_daily_date", "session_date"),)

    symbol: Mapped[str] = mapped_column(
        String(24), ForeignKey("instrument.symbol", ondelete="CASCADE"), primary_key=True
    )
    session_date: Mapped[date] = mapped_column(Date, primary_key=True)
    open: Mapped[float] = mapped_column(Float, nullable=False)
    high: Mapped[float] = mapped_column(Float, nullable=False)
    low: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float] = mapped_column(Float, nullable=False)
    volume: Mapped[float] = mapped_column(Float, nullable=False)
    adj_basis: Mapped[str] = mapped_column(String(16), nullable=False)  # PriceBasis
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    quality: Mapped[str] = mapped_column(String(16), nullable=False, default="ok")
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RateObservation(Base):
    __tablename__ = "rate_observation"

    series_id: Mapped[str] = mapped_column(String(24), primary_key=True)
    obs_date: Mapped[date] = mapped_column(Date, primary_key=True)
    value_pct: Mapped[float] = mapped_column(Float, nullable=False)  # percent, as published
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class IngestionRun(Base):
    __tablename__ = "ingestion_run"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    trigger: Mapped[str] = mapped_column(String(24), nullable=False)  # schedule | manual | cli
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # running|ok|partial|failed
    rows_written: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class ProviderRequest(Base):
    """One row per outbound provider request: the persistent rate budget (ADR-030 item 3)."""

    __tablename__ = "provider_request"
    __table_args__ = (Index("ix_provider_request_provider_ts", "provider", "ts"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    provider: Mapped[str] = mapped_column(String(24), nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    symbol: Mapped[str | None] = mapped_column(String(24))
    status: Mapped[int | None] = mapped_column(BigInteger)


class WatchlistItem(Base):
    __tablename__ = "watchlist_item"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="CASCADE"), primary_key=True
    )
    symbol: Mapped[str] = mapped_column(
        String(24), ForeignKey("instrument.symbol", ondelete="CASCADE"), primary_key=True
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
