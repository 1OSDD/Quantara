"""Shared-AI protection for a small deployment (one process; ADR-029 runs a single instance).

Short-term limits (requests per minute, one answer at a time per user, a total concurrency cap)
refuse the request with a clear message. Daily limits (answers per user, model spend for the whole
site) never refuse: the advisor keeps answering in guided mode, which uses no model. Counters are
held in memory and reset at 00:00 UTC or on restart; the limits are set server-side only."""

from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from quantara.core.config import Settings
from quantara.core.errors import ErrorCode, QuantaraError

DAILY_USER_NOTICE = (
    "You have used today's AI answers for your account, so Quantara answered with its built-in "
    "analysis. Full answers return tomorrow (UTC)."
)
DAILY_BUDGET_NOTICE = (
    "Today's shared AI budget for this deployment has been used, so Quantara answered with its "
    "built-in analysis. Full answers return tomorrow (UTC)."
)


@dataclass
class _Day:
    day: date
    spend_usd: float = 0.0
    per_user: dict[uuid.UUID, int] = field(default_factory=dict)


class AdvisorGuard:
    def __init__(self, settings: Settings, clock: Callable[[], float] = time.monotonic) -> None:
        self._s = settings
        self._clock = clock
        self._lock = threading.Lock()
        self._recent: dict[uuid.UUID, deque[float]] = {}
        self._active: dict[uuid.UUID, int] = {}
        self._total = 0
        self._day = _Day(datetime.now(UTC).date())

    def _today(self) -> _Day:
        d = datetime.now(UTC).date()
        if d != self._day.day:
            self._day = _Day(d)
        return self._day

    def acquire(self, user_id: uuid.UUID) -> str | None:
        """Admit one advisor turn. Raises 429 for short-term limits. Returns a notice when the
        turn must use guided mode (a daily limit was reached), else None. Call ``release``."""
        s = self._s
        now = self._clock()
        with self._lock:
            if s.advisor_concurrent_per_user and (
                self._active.get(user_id, 0) >= s.advisor_concurrent_per_user
            ):
                raise QuantaraError(
                    ErrorCode.ADVISOR_LIMIT,
                    "The advisor is still answering your last question. Wait for it, or stop it.",
                    status=429,
                )
            if s.advisor_concurrent_total and self._total >= s.advisor_concurrent_total:
                raise QuantaraError(
                    ErrorCode.ADVISOR_LIMIT,
                    "The advisor is busy with other questions. Try again in a few seconds.",
                    status=429,
                )
            recent = self._recent.setdefault(user_id, deque())
            while recent and now - recent[0] >= 60:
                recent.popleft()
            if s.advisor_requests_per_minute and len(recent) >= s.advisor_requests_per_minute:
                wait = max(1, int(60 - (now - recent[0])))
                raise QuantaraError(
                    ErrorCode.ADVISOR_LIMIT,
                    f"You are asking faster than the advisor allows. Try again in {wait} seconds.",
                    status=429,
                )
            recent.append(now)
            self._active[user_id] = self._active.get(user_id, 0) + 1
            self._total += 1
            day = self._today()
            used = day.per_user.get(user_id, 0)
            day.per_user[user_id] = used + 1
            if s.advisor_daily_budget_usd and day.spend_usd >= s.advisor_daily_budget_usd:
                return DAILY_BUDGET_NOTICE
            if s.advisor_daily_requests_per_user and used >= s.advisor_daily_requests_per_user:
                return DAILY_USER_NOTICE
            return None

    def release(self, user_id: uuid.UUID, cost_usd: float = 0.0) -> None:
        with self._lock:
            n = self._active.get(user_id, 0) - 1
            if n > 0:
                self._active[user_id] = n
            else:
                self._active.pop(user_id, None)
            self._total = max(0, self._total - 1)
            if cost_usd > 0:
                self._today().spend_usd += cost_usd

    def snapshot(self) -> dict[str, float | int]:
        """Aggregate counters for administrators (no per-user identities)."""
        with self._lock:
            day = self._today()
            return {
                "active": self._total,
                "answers_today": sum(day.per_user.values()),
                "users_today": len(day.per_user),
                "spend_today_usd": round(day.spend_usd, 4),
                "daily_budget_usd": self._s.advisor_daily_budget_usd,
            }
