"""Versioned rule bases loaded from ``backend/knowledge/rules/*.yaml`` (KR p19 long-term memory)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from quantara.knowledge.engine.core import Rule

RULE_DIR = Path(__file__).resolve().parents[3] / "knowledge" / "rules"


@dataclass(frozen=True)
class RuleBase:
    name: str
    version: str
    content_hash: str
    rules: tuple[Rule, ...]

    @property
    def ref(self) -> str:
        return f"{self.name}@{self.version}#{self.content_hash[:12]}"

    def get(self, rule_id: str) -> Rule | None:
        return next((r for r in self.rules if r.id == rule_id), None)


@lru_cache(maxsize=8)
def load_rulebase(name: str) -> RuleBase:
    raw = (RULE_DIR / f"{name}.yaml").read_bytes()
    data = yaml.safe_load(raw)
    rules = tuple(Rule.from_dict(d) for d in data["rules"])
    ids = [r.id for r in rules]
    if len(set(ids)) != len(ids):
        msg = f"duplicate rule ids in {name}"
        raise ValueError(msg)
    return RuleBase(
        name=str(data.get("rulebase", name)),
        version=str(data["version"]),
        content_hash=hashlib.sha256(raw).hexdigest(),
        rules=rules,
    )
