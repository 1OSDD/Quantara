"""Server-side conversation memory: validated evidence and the server's own transcript.

Why server-side: the browser only sends the next question. Earlier tool results, portfolio
references, scenario assumptions, proposed mixes and stated preferences live here, keyed by
(user id, conversation id), so a client can neither inject "evidence" nor read another user's
(docs/AI_COPILOT.md §6).

Retention and access (Advisor 2.0):
* In process memory only; never written to the database or logs. Cleared after
  ``ttl`` of inactivity (COPILOT_MEMORY_TTL_MINUTES, default 120), on server restart, or at once
  through ``DELETE /api/v1/advisor/conversations/{id}``.
* The conversation id is a random server-issued UUID; lookups always include the user id, so a
  guessed id from another account finds nothing.
* Bounded: at most MAX_EVIDENCE items per conversation (oldest payloads dropped first) and
  MAX_CONVERSATIONS conversations per process (least recently used dropped first).

Revalidation at the start of every turn: evidence about a portfolio is invalidated when that
portfolio's approved version changed or it is no longer accessible; market evidence expires after
MARKET_TTL; proposals report their current status. Invalid evidence stays listed (so "your
previous suggestion" can be explained as out of date) but cannot be drawn or reused.
"""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy.orm import Session

from quantara.portfolio.models import Portfolio, Proposal

EvidenceKind = Literal[
    "market",  # prices and returns of investments
    "historical",  # past behaviour of a portfolio or mix
    "estimate",  # model estimates (optimiser)
    "hypothetical",  # what-ifs, calculator examples
    "policy",  # knowledge base and policy limits
    "proposal",  # a pending proposal
    "preference",  # what the person told the advisor
    "reference",  # lists, profile, search results
]

MAX_EVIDENCE = 40
MAX_CONVERSATIONS = 500
MAX_TURNS_KEPT = 30
MARKET_TTL = timedelta(minutes=30)


@dataclass
class Evidence:
    id: str  # E1, E2, ... unique within the conversation
    tool: str
    args: dict[str, Any]
    data: dict[str, Any]  # what the model saw
    payload: dict[str, Any]  # what renderers draw from (same numbers, fuller)
    kind: EvidenceKind
    summary: str
    turn: int
    created: datetime
    portfolio_ref: str | None = None
    portfolio_id: uuid.UUID | None = None
    portfolio_version: int | None = None
    symbols: list[str] = field(default_factory=list)
    as_of: str | None = None
    valid: bool = True
    invalid_reason: str | None = None

    def ledger_line(self) -> str:
        state = "" if self.valid else f" [NO LONGER VALID: {self.invalid_reason}]"
        subject = f" {self.portfolio_ref} v{self.portfolio_version}" if self.portfolio_ref else ""
        when = f" as of {self.as_of}" if self.as_of else ""
        return f"{self.id} (turn {self.turn}, {self.kind}{subject}{when}): {self.summary}{state}"


@dataclass
class Turn:
    question: str
    answer: str


@dataclass
class Conversation:
    id: str
    user_id: uuid.UUID
    created: datetime
    last_used: datetime
    evidence: list[Evidence] = field(default_factory=list)
    turns: list[Turn] = field(default_factory=list)
    preferences: dict[str, str] = field(default_factory=dict)
    counter: int = 0

    @property
    def turn_no(self) -> int:
        return len(self.turns) + 1

    def get(self, eid: str) -> Evidence | None:
        key = eid.strip().upper()
        return next((e for e in self.evidence if e.id == key), None)

    def add(self, ev: Evidence) -> Evidence:
        self.counter += 1
        ev.id = f"E{self.counter}"
        self.evidence.append(ev)
        if len(self.evidence) > MAX_EVIDENCE:
            self.evidence = self.evidence[-MAX_EVIDENCE:]
        return ev

    def find_reusable(self, tool: str, args: dict[str, Any]) -> Evidence | None:
        """Same tool and arguments earlier in this conversation, still valid: reuse it instead of
        running the tool again (market data only within MARKET_TTL; see revalidate)."""
        for e in reversed(self.evidence):
            if e.valid and e.tool == tool and e.args == args and e.kind != "proposal":
                return e
        return None

    def ledger(self, limit: int = 14) -> list[str]:
        return [e.ledger_line() for e in self.evidence[-limit:]]


class ConversationStore:
    """Thread-safe, bounded, in-memory store. One per application."""

    def __init__(self, ttl: timedelta = timedelta(minutes=120)) -> None:
        self.ttl = ttl
        self._lock = threading.Lock()
        self._items: OrderedDict[tuple[uuid.UUID, str], Conversation] = OrderedDict()

    def _expire(self, now: datetime) -> None:
        for key in [k for k, c in self._items.items() if now - c.last_used > self.ttl]:
            del self._items[key]
        while len(self._items) > MAX_CONVERSATIONS:
            self._items.popitem(last=False)

    def open(self, user_id: uuid.UUID, conversation_id: str | None, now: datetime) -> Conversation:
        """The caller's conversation, or a new one. Never returns another user's conversation."""
        with self._lock:
            self._expire(now)
            if conversation_id:
                conv = self._items.get((user_id, conversation_id))
                if conv is not None:
                    conv.last_used = now
                    self._items.move_to_end((user_id, conversation_id))
                    return conv
            cid = str(uuid.uuid4())
            conv = Conversation(id=cid, user_id=user_id, created=now, last_used=now)
            self._items[(user_id, cid)] = conv
            return conv

    def delete(self, user_id: uuid.UUID, conversation_id: str) -> bool:
        with self._lock:
            return self._items.pop((user_id, conversation_id), None) is not None

    def delete_all(self, user_id: uuid.UUID) -> int:
        with self._lock:
            keys = [k for k in self._items if k[0] == user_id]
            for k in keys:
                del self._items[k]
            return len(keys)

    def __len__(self) -> int:
        return len(self._items)


def revalidate(db: Session, conv: Conversation, user_id: uuid.UUID, now: datetime) -> list[str]:
    """Invalidate evidence that no longer holds. Returns plain notes about what changed."""
    notes: list[str] = []
    versions: dict[uuid.UUID, int | None] = {}
    for e in conv.evidence:
        if not e.valid:
            continue
        if e.portfolio_id is not None:
            if e.portfolio_id not in versions:
                p = db.get(Portfolio, e.portfolio_id)
                ok = p is not None and p.user_id == user_id and not p.archived
                versions[e.portfolio_id] = p.current_version if ok and p else None
            current = versions[e.portfolio_id]
            if current is None:
                e.valid, e.invalid_reason = False, "portfolio no longer available"
            elif e.portfolio_version is not None and current != e.portfolio_version:
                e.valid = False
                e.invalid_reason = (
                    f"portfolio changed (now version {current}, was {e.portfolio_version})"
                )
                notes.append(f"{e.portfolio_ref} changed since {e.id}; it must be re-checked.")
        if e.valid and e.kind == "market" and now - e.created > MARKET_TTL:
            e.valid, e.invalid_reason = False, "market data may have updated"
        if e.kind == "proposal" and e.payload.get("proposal_id"):
            pr = db.get(Proposal, uuid.UUID(str(e.payload["proposal_id"])))
            status = pr.status if pr is not None and pr.user_id == user_id else "unavailable"
            if status != e.payload.get("status"):
                e.payload["status"] = status
                e.summary = f"{e.summary.split(' [status')[0]} [status: {status}]"
    return notes


def make_evidence(
    *,
    tool: str,
    args: dict[str, Any],
    data: dict[str, Any],
    payload: dict[str, Any] | None,
    kind: EvidenceKind,
    summary: str,
    turn: int,
    portfolio: tuple[str, uuid.UUID, int] | None = None,
    symbols: list[str] | None = None,
    as_of: str | None = None,
    now: datetime | None = None,
) -> Evidence:
    return Evidence(
        id="",
        tool=tool,
        args=args,
        data=data,
        payload=payload if payload is not None else data,
        kind=kind,
        summary=summary[:240],
        turn=turn,
        created=now or datetime.now(UTC),
        portfolio_ref=portfolio[0] if portfolio else None,
        portfolio_id=portfolio[1] if portfolio else None,
        portfolio_version=portfolio[2] if portfolio else None,
        symbols=symbols or [],
        as_of=as_of,
    )
