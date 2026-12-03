"""Roles and authorisation (docs/GOVERNANCE.md §2). Enforced at the API dependency layer;
every route must declare its access policy (tested)."""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum


class Role(StrEnum):
    INVESTOR = "investor"
    KNOWLEDGE_ENGINEER = "knowledge_engineer"
    AUDITOR = "auditor"
    ADMIN = "admin"


ALL_ROLES: frozenset[Role] = frozenset(Role)


def parse_roles(values: Iterable[str]) -> frozenset[Role]:
    roles: set[Role] = set()
    for v in values:
        try:
            roles.add(Role(v))
        except ValueError as exc:
            msg = f"unknown role: {v!r}"
            raise ValueError(msg) from exc
    if not roles:
        msg = "a user needs at least one role"
        raise ValueError(msg)
    return frozenset(roles)


def is_authorized(user_roles: Iterable[str], allowed: frozenset[Role]) -> bool:
    return any(r in allowed for r in user_roles)
