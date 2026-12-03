"""Decision-record chain: append under a serialising lock, verify end to end.

Concurrency (governance-concurrency finding): appends take ``pg_advisory_xact_lock`` on a
dedicated key inside the inserting transaction, so concurrent writers are serialised; the
``UNIQUE(seq)`` and ``UNIQUE(hash)`` constraints are a second line of defence. Records are
immutable: a trigger rejects UPDATE/DELETE (migration 0001). Limitation, stated openly: this is
tamper *evidence* against the application, not protection against a database superuser.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from quantara.core.ids import uuid7
from quantara.governance.canonical import GENESIS_PREV_HASH, canonical_json, record_hash
from quantara.governance.models import DecisionRecord

CHAIN_LOCK_KEY = 487_000_019  # distinct from the singleton key (ADR-029)


class DecisionRecordType(StrEnum):
    CHAIN_GENESIS = "chain_genesis"
    RECOMMENDATION = "recommendation"
    PROPOSAL_CREATED = "proposal_created"
    PROPOSAL_DECIDED = "proposal_decided"
    POLICY_OVERRIDE = "policy_override"
    ALERT_RAISED = "alert_raised"
    ALERT_FEEDBACK = "alert_feedback"
    LEARNING_UPDATE = "learning_update"
    KB_RELEASE = "kb_release"
    COPILOT_TOOL_CALL = "copilot_tool_call"
    PROFILE_DERIVED = "profile_derived"
    CONSTRAINT_RELAXATION_APPLIED = "constraint_relaxation_applied"


def _iso(ts: datetime) -> str:
    return ts.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def hashed_content(
    *,
    seq: int,
    record_id: uuid.UUID,
    rtype: str,
    ts: datetime,
    user_id: uuid.UUID | None,
    user_pseudonym: str | None,
    session_id: str | None,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "seq": seq,
        "id": str(record_id),
        "type": rtype,
        "ts": _iso(ts),
        "user_id": str(user_id) if user_id else None,
        "user_pseudonym": user_pseudonym,
        "session_id": session_id,
        "payload": dict(payload),
    }


def append_record(
    db: Session,
    rtype: DecisionRecordType,
    payload: Mapping[str, Any],
    *,
    user_id: uuid.UUID | None = None,
    user_pseudonym: str | None = None,
    session_id: str | None = None,
    now: datetime | None = None,
) -> DecisionRecord:
    """Append one record. Must run inside the caller's transaction (commit is the caller's)."""
    # Normalise the payload exactly as it will be read back from jsonb.
    normalised = json.loads(canonical_json(dict(payload)))
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": CHAIN_LOCK_KEY})
    last = db.execute(
        select(DecisionRecord.seq, DecisionRecord.hash).order_by(DecisionRecord.seq.desc()).limit(1)
    ).first()
    seq = 1 if last is None else int(last.seq) + 1
    prev = GENESIS_PREV_HASH if last is None else str(last.hash)
    ts = (now or datetime.now(UTC)).astimezone(UTC)
    record_id = uuid7()
    content = hashed_content(
        seq=seq,
        record_id=record_id,
        rtype=rtype.value,
        ts=ts,
        user_id=user_id,
        user_pseudonym=user_pseudonym,
        session_id=session_id,
        payload=normalised,
    )
    rec = DecisionRecord(
        id=record_id,
        seq=seq,
        type=rtype.value,
        ts=ts,
        user_id=user_id,
        user_pseudonym=user_pseudonym,
        session_id=session_id,
        payload=normalised,
        prev_hash=prev,
        hash=record_hash(content, prev),
    )
    db.add(rec)
    db.flush()
    return rec


class ChainVerification(BaseModel):
    ok: bool
    records_checked: int
    head_seq: int | None
    head_hash: str | None
    first_broken_seq: int | None
    reason: str | None
    verified_at: datetime


def verify_chain(db: Session, *, batch_size: int = 1000) -> ChainVerification:
    """Recompute every hash in ``seq`` order and report the first broken link."""
    expected_seq = 1
    prev = GENESIS_PREV_HASH
    checked = 0
    head_hash: str | None = None
    stmt = (
        select(DecisionRecord).order_by(DecisionRecord.seq).execution_options(yield_per=batch_size)
    )
    for rec in db.scalars(stmt):
        broken: str | None = None
        if rec.seq != expected_seq:
            broken = f"sequence gap: expected {expected_seq}, found {rec.seq}"
        elif rec.prev_hash != prev:
            broken = "prev_hash does not match the previous record's hash"
        else:
            content = hashed_content(
                seq=rec.seq,
                record_id=rec.id,
                rtype=rec.type,
                ts=rec.ts,
                user_id=rec.user_id,
                user_pseudonym=rec.user_pseudonym,
                session_id=rec.session_id,
                payload=rec.payload,
            )
            if record_hash(content, prev) != rec.hash:
                broken = "content hash mismatch (record modified)"
        if broken is not None:
            return ChainVerification(
                ok=False,
                records_checked=checked,
                head_seq=rec.seq,
                head_hash=rec.hash,
                first_broken_seq=rec.seq,
                reason=broken,
                verified_at=datetime.now(UTC),
            )
        checked += 1
        prev = rec.hash
        head_hash = rec.hash
        expected_seq += 1
    return ChainVerification(
        ok=True,
        records_checked=checked,
        head_seq=checked or None,
        head_hash=head_hash,
        first_broken_seq=None,
        reason=None,
        verified_at=datetime.now(UTC),
    )


def ensure_genesis(db: Session, *, app_version: str) -> DecisionRecord | None:
    """Create the genesis record if the chain is empty. Returns it, or None if one exists."""
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": CHAIN_LOCK_KEY})
    exists = db.execute(select(DecisionRecord.seq).limit(1)).first()
    if exists is not None:
        return None
    return append_record(
        db,
        DecisionRecordType.CHAIN_GENESIS,
        {
            "purpose": "Start of the Quantara decision-record chain",
            "hash_algorithm": "SHA-256(canonical_json(record_without_hash) || prev_hash)",
            "canonicalisation": "sorted keys, no whitespace, UTF-8, integral floats as ints",
            "app_version": app_version,
        },
    )
