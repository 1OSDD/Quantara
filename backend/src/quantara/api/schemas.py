"""API DTOs.

The OpenAPI schema generated from these is the frontend contract (openapi-typescript).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from quantara.governance.rbac import Role


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    pseudonym_id: str
    roles: list[Role]


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str
    expires_at: datetime | None = None


class HealthOut(BaseModel):
    status: Literal["ok"]


class ReadyCheck(BaseModel):
    name: str
    ok: bool
    detail: str | None = None


class ReadyOut(BaseModel):
    ready: bool
    checks: list[ReadyCheck]


class SystemInfoOut(BaseModel):
    name: str
    version: str
    phase: str
    environment: str
    role: str
    copilot_enabled: bool


class RuntimeStatusOut(BaseModel):
    status: dict[str, Any]


class ChainVerificationOut(BaseModel):
    ok: bool
    records_checked: int
    head_seq: int | None
    head_hash: str | None
    first_broken_seq: int | None
    reason: str | None
    verified_at: datetime
    limitation: str = (
        "Tamper evidence against application-level modification; it does not protect against "
        "a database superuser (docs/GOVERNANCE.md §4)."
    )


class DecisionRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    seq: int
    id: uuid.UUID
    type: str
    ts: datetime
    user_pseudonym: str | None
    session_id: str | None
    payload: dict[str, Any]
    prev_hash: str
    hash: str


class DecisionRecordPage(BaseModel):
    items: list[DecisionRecordOut]
    total: int


class AuditEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ts: datetime
    actor: str
    action: str
    target: str | None
    outcome: str
    ip: str | None
    details: dict[str, Any]


class MarketStatusOut(BaseModel):
    exchange: str
    state: Literal["open", "closed"]
    reason: str
    now_et: datetime
    session_date: date | None
    is_early_close: bool
    next_open_et: datetime
    next_close_et: datetime
    source: str
    library_version: str


class ProviderOut(BaseModel):
    provider_id: str
    display_name: str
    role: str
    credentials_configured: bool
    requires_credentials: bool
    connection: Literal["active", "partial", "not_configured", "not_built"]
    connection_note: str
    instrument_types: list[str]
    daily_bars: bool
    history_start: date | None
    adjustments: list[str]
    dividends: bool | None
    live_stream: str
    max_stream_symbols: int | None
    rate_limit: dict[str, Any]
    licence: dict[str, Any]
    verification: dict[str, str]
    sources: list[str]
    verified_on: date | None
