"""Typed domain errors rendered as RFC 9457 problem+json (docs/ARCHITECTURE.md §9).

Failure is explicit (AGENTS.md rule 5): code raises a ``QuantaraError`` with a domain code; it
never returns a plausible-looking default.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any


class ErrorCode(StrEnum):
    # DATA_*
    DATA_UNAVAILABLE = "DATA_UNAVAILABLE"
    DATA_STALE = "DATA_STALE"
    DATA_INSUFFICIENT_HISTORY = "DATA_INSUFFICIENT_HISTORY"
    DATA_BASIS_INCOMPATIBLE = "DATA_BASIS_INCOMPATIBLE"  # ADR-031 refusal
    PROVIDER_RATE_LIMITED = "PROVIDER_RATE_LIMITED"
    PROVIDER_NOT_CONFIGURED = "PROVIDER_NOT_CONFIGURED"
    # MODEL_*
    MODEL_INFEASIBLE = "MODEL_INFEASIBLE"
    MODEL_SOLVER_FAILED = "MODEL_SOLVER_FAILED"
    MODEL_UNBOUNDED = "MODEL_UNBOUNDED"
    MODEL_NO_POSITIVE_EXCESS_RETURN = "MODEL_NO_POSITIVE_EXCESS_RETURN"
    # CSP_*
    CSP_INFEASIBLE = "CSP_INFEASIBLE"
    CSP_GRID_INFEASIBLE = "CSP_GRID_INFEASIBLE"
    CSP_BUDGET_EXHAUSTED = "CSP_BUDGET_EXHAUSTED"
    # KB_*
    KB_RULE_INVALID = "KB_RULE_INVALID"
    KB_RELEASE_TESTS_FAILED = "KB_RELEASE_TESTS_FAILED"
    KB_VERSION_MISMATCH = "KB_VERSION_MISMATCH"
    # GOV_*
    GOV_UNAUTHENTICATED = "GOV_UNAUTHENTICATED"
    GOV_FORBIDDEN = "GOV_FORBIDDEN"
    GOV_CSRF_FAILED = "GOV_CSRF_FAILED"
    GOV_LOGIN_FAILED = "GOV_LOGIN_FAILED"
    GOV_LOGIN_THROTTLED = "GOV_LOGIN_THROTTLED"
    GOV_REGISTRATION_CLOSED = "GOV_REGISTRATION_CLOSED"
    GOV_ACCOUNT_EXISTS = "GOV_ACCOUNT_EXISTS"
    GOV_RESET_INVALID = "GOV_RESET_INVALID"
    ADVISOR_LIMIT = "ADVISOR_LIMIT"
    GOV_APPROVAL_REQUIRED = "GOV_APPROVAL_REQUIRED"
    GOV_PROPOSAL_STALE = "GOV_PROPOSAL_STALE"
    GOV_CHAIN_BROKEN = "GOV_CHAIN_BROKEN"
    # LLM_*
    LLM_UNAVAILABLE = "LLM_UNAVAILABLE"
    LLM_BUDGET_EXCEEDED = "LLM_BUDGET_EXCEEDED"
    LLM_INVALID_TOOL_CALL = "LLM_INVALID_TOOL_CALL"
    LLM_UNGROUNDED = "LLM_UNGROUNDED"
    # Generic
    VALIDATION_FAILED = "VALIDATION_FAILED"
    NOT_FOUND = "NOT_FOUND"
    INTERNAL = "INTERNAL"


class QuantaraError(Exception):
    """Base domain error. ``status`` is the HTTP status used when it crosses the API boundary."""

    def __init__(
        self,
        code: ErrorCode,
        detail: str,
        *,
        status: int = 400,
        title: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.status = status
        self.title = title or code.value.replace("_", " ").capitalize()
        self.extra = extra or {}
