"""Shared helpers for API tests."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from quantara.core.db import session_scope
from quantara.governance.auth import create_user

PASSWORD = "correct horse battery staple"


def make_user(factory: sessionmaker[Session], email: str, *roles: str) -> uuid.UUID:
    with session_scope(factory) as s:
        user = create_user(
            s, email=email, password=PASSWORD, display_name="Test", roles=list(roles)
        )
        return user.id


def login(client: TestClient, email: str) -> dict[str, str]:
    """Sign in and return headers carrying the CSRF token for mutating requests."""
    r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": str(r.json()["csrf_token"])}
