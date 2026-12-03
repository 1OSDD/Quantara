"""Authentication, sessions, CSRF, RBAC and throttling through the HTTP API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from quantara.core.db import session_scope
from quantara.governance.auth import create_user, hash_password

pytestmark = pytest.mark.db
PASSWORD = "correct horse battery staple"


def _user(factory: sessionmaker[Session], email: str, *roles: str) -> None:
    with session_scope(factory) as s:
        create_user(s, email=email, password=PASSWORD, display_name="Test", roles=list(roles))


def _login(client: TestClient, email: str, password: str = PASSWORD) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return str(r.json()["csrf_token"])


@pytest.fixture
def factory(client: TestClient) -> sessionmaker[Session]:
    return client.app.state.session_factory  # type: ignore[attr-defined, no-any-return]


def test_password_policy() -> None:
    with pytest.raises(ValueError, match="at least"):
        hash_password("short")


def test_login_sets_httponly_session_cookie(
    client: TestClient, factory: sessionmaker[Session]
) -> None:
    _user(factory, "ana@example.test", "investor")
    r = client.post("/api/v1/auth/login", json={"email": "ANA@example.test", "password": PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "quantara_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["roles"] == ["investor"]
    assert "password" not in me.text


def test_bad_credentials_return_problem_json(
    client: TestClient, factory: sessionmaker[Session]
) -> None:
    _user(factory, "ana@example.test", "investor")
    r = client.post(
        "/api/v1/auth/login", json={"email": "ana@example.test", "password": "wrong" * 3}
    )
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["code"] == "GOV_LOGIN_FAILED"
    assert body["trace_id"]


def test_unknown_email_gets_same_error(client: TestClient) -> None:
    r = client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.test", "password": PASSWORD}
    )
    assert r.status_code == 401
    assert r.json()["code"] == "GOV_LOGIN_FAILED"


def test_login_throttled_after_repeated_failures(
    client: TestClient, factory: sessionmaker[Session]
) -> None:
    _user(factory, "ana@example.test", "investor")
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": "ana@example.test", "password": "x" * 12})
    r = client.post("/api/v1/auth/login", json={"email": "ana@example.test", "password": PASSWORD})
    assert r.status_code == 429
    assert r.json()["code"] == "GOV_LOGIN_THROTTLED"


def test_unauthenticated_requests_are_rejected(client: TestClient) -> None:
    r = client.get("/api/v1/governance/chain/verify")
    assert r.status_code == 401
    assert r.json()["code"] == "GOV_UNAUTHENTICATED"


def test_mutation_requires_csrf_header(client: TestClient, factory: sessionmaker[Session]) -> None:
    _user(factory, "ana@example.test", "investor")
    csrf = _login(client, "ana@example.test")
    r = client.post("/api/v1/auth/logout")
    assert r.status_code == 403
    assert r.json()["code"] == "GOV_CSRF_FAILED"
    r = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": "forged"})
    assert r.status_code == 403
    r = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert r.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401  # session revoked


def test_role_enforcement_on_audit_log(client: TestClient, factory: sessionmaker[Session]) -> None:
    _user(factory, "inv@example.test", "investor")
    _user(factory, "aud@example.test", "auditor")
    _login(client, "inv@example.test")
    assert client.get("/api/v1/governance/audit").status_code == 403
    client.cookies.clear()
    _login(client, "aud@example.test")
    r = client.get("/api/v1/governance/audit")
    assert r.status_code == 200
    actions = {e["action"] for e in r.json()}
    assert {"user.created", "auth.login"} <= actions


def test_chain_verify_endpoint(client: TestClient, factory: sessionmaker[Session]) -> None:
    _user(factory, "ana@example.test", "investor")
    _login(client, "ana@example.test")
    r = client.get("/api/v1/governance/chain/verify")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["records_checked"] >= 1  # genesis created at startup
    assert "superuser" in body["limitation"]


def test_investor_sees_only_own_and_system_records(
    client: TestClient, factory: sessionmaker[Session]
) -> None:
    from quantara.governance.chain import DecisionRecordType, append_record
    from quantara.governance.models import AppUser

    _user(factory, "a@example.test", "investor")
    _user(factory, "b@example.test", "investor")
    with session_scope(factory) as s:
        other = s.query(AppUser).filter_by(email="b@example.test").one()
        append_record(
            s,
            DecisionRecordType.PROFILE_DERIVED,
            {"x": 1},
            user_id=other.id,
            user_pseudonym=other.pseudonym_id,
        )
    _login(client, "a@example.test")
    items = client.get("/api/v1/governance/decision-records").json()["items"]
    assert [i["type"] for i in items] == ["chain_genesis"]
