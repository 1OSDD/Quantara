"""Versioned policy files (``backend/knowledge/policies/*.yaml``; CLAUDE.md rule 7).

Policies hold thresholds that are Quantara's assumptions, not truths. Every loaded policy
exposes its id, version and a content hash so results can cite exactly which policy applied.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

POLICY_DIR = Path(__file__).resolve().parents[3] / "knowledge" / "policies"


@dataclass(frozen=True)
class Policy:
    policy_id: str
    version: str
    content_hash: str
    data: dict[str, Any]

    @property
    def ref(self) -> str:
        return f"{self.policy_id}@{self.version}#{self.content_hash[:12]}"


@lru_cache(maxsize=32)
def load_policy(name: str) -> Policy:
    raw = (POLICY_DIR / f"{name}.yaml").read_bytes()
    data = yaml.safe_load(raw)
    return Policy(
        policy_id=str(data["policy_id"]),
        version=str(data["version"]),
        content_hash=hashlib.sha256(raw).hexdigest(),
        data=data,
    )
