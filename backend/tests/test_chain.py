"""Decision-record hash chain: canonicalisation, verification, immutability, tamper detection,
and serialised concurrent appends (governance-concurrency finding)."""

from __future__ import annotations

import threading

import pytest
from hypothesis import given
from hypothesis import strategies as st
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from quantara.core.db import session_scope
from quantara.governance.canonical import (
    GENESIS_PREV_HASH,
    CanonicalJSONError,
    canonical_json,
    record_hash,
)
from quantara.governance.chain import (
    DecisionRecordType,
    append_record,
    ensure_genesis,
    verify_chain,
)

json_scalars = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(-(2**53), 2**53),
    st.floats(allow_nan=False, allow_infinity=False),
    st.text(max_size=20),
)
json_values = st.recursive(
    json_scalars,
    lambda inner: st.one_of(
        st.lists(inner, max_size=4), st.dictionaries(st.text(max_size=8), inner, max_size=4)
    ),
    max_leaves=12,
)


# ── canonical JSON (no DB) ───────────────────────────────────────────────────


def test_canonical_json_sorts_keys_and_strips_whitespace() -> None:
    assert canonical_json({"b": 1, "a": [1, 2]}) == b'{"a":[1,2],"b":1}'


def test_integral_floats_serialise_as_ints_for_jsonb_round_trip() -> None:
    assert canonical_json({"x": 100.0}) == canonical_json({"x": 100})


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_numbers_rejected(bad: float) -> None:
    with pytest.raises(CanonicalJSONError):
        canonical_json({"x": bad})


@given(st.dictionaries(st.text(max_size=8), json_values, max_size=6))
def test_hash_is_independent_of_key_insertion_order(d: dict[str, object]) -> None:
    reordered = dict(reversed(list(d.items())))
    assert record_hash(d, GENESIS_PREV_HASH) == record_hash(reordered, GENESIS_PREV_HASH)


def test_hash_depends_on_prev_hash() -> None:
    assert record_hash({"a": 1}, "0" * 64) != record_hash({"a": 1}, "1" * 64)


# ── chain against PostgreSQL ─────────────────────────────────────────────────

pytestmark_db = pytest.mark.db


@pytest.mark.db
def test_genesis_then_appends_verify(db: Session) -> None:
    assert ensure_genesis(db, app_version="test") is not None
    assert ensure_genesis(db, app_version="test") is None  # idempotent
    for i in range(5):
        append_record(db, DecisionRecordType.KB_RELEASE, {"version": f"t.{i}", "weight": 0.25})
    db.commit()
    result = verify_chain(db)
    assert result.ok, result.reason
    assert result.records_checked == 6
    assert result.head_seq == 6


@pytest.mark.db
def test_payload_survives_jsonb_round_trip(db: Session) -> None:
    payload = {"z": 1.0, "a": {"n": [1, 2.5, None, True]}, "s": "ünïcode"}
    append_record(db, DecisionRecordType.KB_RELEASE, payload)
    db.commit()
    db.expire_all()
    assert verify_chain(db).ok


@pytest.mark.db
@pytest.mark.parametrize(
    "stmt", ["UPDATE decision_record SET type = 'x'", "DELETE FROM decision_record"]
)
def test_records_are_append_only(db: Session, stmt: str) -> None:
    ensure_genesis(db, app_version="test")
    db.commit()
    with pytest.raises(DBAPIError, match="append-only"):
        db.execute(text(stmt))
    db.rollback()


@pytest.mark.db
def test_tamper_is_detected_at_first_broken_record(db: Session, clean_db: Engine) -> None:
    ensure_genesis(db, app_version="test")
    for i in range(4):
        append_record(db, DecisionRecordType.KB_RELEASE, {"i": i})
    db.commit()
    # Simulate an attacker with owner rights bypassing the trigger.
    with clean_db.begin() as conn:
        conn.execute(text("ALTER TABLE decision_record DISABLE TRIGGER USER"))
        conn.execute(text("UPDATE decision_record SET payload = '{\"i\": 99}' WHERE seq = 3"))
        conn.execute(text("ALTER TABLE decision_record ENABLE TRIGGER USER"))
    db.expire_all()
    result = verify_chain(db)
    assert not result.ok
    assert result.first_broken_seq == 3
    assert result.reason is not None
    assert "hash mismatch" in result.reason


@pytest.mark.db
def test_deleted_record_is_detected_as_gap(db: Session, clean_db: Engine) -> None:
    ensure_genesis(db, app_version="test")
    for i in range(3):
        append_record(db, DecisionRecordType.KB_RELEASE, {"i": i})
    db.commit()
    with clean_db.begin() as conn:
        conn.execute(text("ALTER TABLE decision_record DISABLE TRIGGER USER"))
        conn.execute(text("DELETE FROM decision_record WHERE seq = 2"))
        conn.execute(text("ALTER TABLE decision_record ENABLE TRIGGER USER"))
    db.expire_all()
    result = verify_chain(db)
    assert not result.ok
    assert result.first_broken_seq == 3
    assert "gap" in (result.reason or "")


@pytest.mark.db
def test_concurrent_appends_are_serialised(session_factory: sessionmaker[Session]) -> None:
    with session_scope(session_factory) as s:
        ensure_genesis(s, app_version="test")
    errors: list[BaseException] = []

    def writer(n: int) -> None:
        try:
            for i in range(10):
                with session_scope(session_factory) as s:
                    append_record(s, DecisionRecordType.KB_RELEASE, {"writer": n, "i": i})
        except BaseException as exc:  # collected and asserted below
            errors.append(exc)

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    with session_scope(session_factory) as s:
        result = verify_chain(s)
        seqs = [r[0] for r in s.execute(text("SELECT seq FROM decision_record ORDER BY seq"))]
    assert result.ok, result.reason
    assert seqs == list(range(1, 82))
