"""Canonical JSON and record hashing for the decision-record chain (ADR-019).

Canonical form (RFC 8785-style, documented deviations):
- object keys sorted by Unicode code point; no insignificant whitespace; UTF-8 output;
- integral floats serialise as integers (``100.0`` -> ``100``) so values survive a PostgreSQL
  ``jsonb`` round trip unchanged; other floats use Python's shortest round-trip ``repr``;
- NaN and +/-Infinity are rejected (they have no JSON representation);
- datetimes must be converted by the caller (records store ISO-8601 UTC strings).
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

GENESIS_PREV_HASH = "0" * 64


class CanonicalJSONError(ValueError):
    pass


def _normalise(value: Any) -> Any:
    if isinstance(value, bool) or value is None or isinstance(value, str):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            msg = "NaN/Infinity cannot be canonicalised"
            raise CanonicalJSONError(msg)
        if value.is_integer() and abs(value) < 2**53:
            return int(value)
        return value
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                msg = f"object keys must be strings, got {type(k).__name__}"
                raise CanonicalJSONError(msg)
            out[k] = _normalise(v)
        return out
    if isinstance(value, list | tuple):
        return [_normalise(v) for v in value]
    msg = f"unsupported type for canonical JSON: {type(value).__name__}"
    raise CanonicalJSONError(msg)


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        _normalise(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def record_hash(content: dict[str, Any], prev_hash: str) -> str:
    """``SHA-256(canonical_json(record_without_hash) || prev_hash)``."""
    if len(prev_hash) != 64:
        msg = "prev_hash must be a 64-char hex digest"
        raise ValueError(msg)
    digest = hashlib.sha256()
    digest.update(canonical_json(content))
    digest.update(prev_hash.encode("ascii"))
    return digest.hexdigest()
