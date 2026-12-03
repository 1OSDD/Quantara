"""Self-service accounts, password reset, per-user account data isolation, advisor usage guard."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from quantara.core.db import session_scope
from quantara.core.errors import QuantaraError
from quantara.governance import auth as auth_service
from quantara.governance.models import AppUser
from tests.conftest import make_test_settings
from tests.helpers import PASSWORD, login, make_user

pytestmark = pytest.mark.db
NEW_PASSWORD = "a different long passphrase"


def _client(clean_db: Engine, **overrides: object) -> TestClient:
    from quantara.api.app import create_app

    return TestClient(create_app(make_test_settings(**overrides), spa_dist=None))


@pytest.fixture
def coded(clean_db: Engine) -> Iterator[TestClient]:
    with _client(clean_db, QUANTARA_REGISTRATION_CODE="ics487-class") as c:
        yield c


def _register(c: TestClient, email: str, code: str = "", **extra: object) -> dict[str, object]:
    body: dict[str, object] = {
        "email": email,
        "password": PASSWORD,
        "display_name": "Sam",
        "code": code,
    }
    body.update(extra)
    r = c.post("/api/v1/auth/register", json=body)
    return {"status": r.status_code, "json": r.json() if r.content else None}


# ── Registration ─────────────────────────────────────────────────────────


def test_registration_creates_a_signed_in_investor(client: TestClient) -> None:
    info = client.get("/api/v1/auth/registration").json()
    assert info == {"open": True, "code_required": False, "email_reset": False}
    r = _register(client, "New.Student@Example.test")
    assert r["status"] == 200, r
    user = r["json"]["user"]  # type: ignore[index]
    assert user["roles"] == ["investor"]
    assert user["email"] == "new.student@example.test"
    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["roles"] == ["investor"]


def test_registration_can_never_grant_another_role(client: TestClient) -> None:
    r = _register(client, "mallory@example.test", roles=["admin"], role="admin")
    assert r["status"] == 200
    assert r["json"]["user"]["roles"] == ["investor"]  # type: ignore[index]
    assert client.get("/api/v1/governance/audit").status_code in {403, 404}


def test_registration_rules(client: TestClient) -> None:
    assert _register(client, "dup@example.test")["status"] == 200
    client.cookies.clear()
    again = _register(client, "DUP@example.test")
    assert again["status"] == 409
    weak = client.post(
        "/api/v1/auth/register", json={"email": "weak@example.test", "password": "short"}
    )
    assert weak.status_code == 400
    bad = client.post("/api/v1/auth/register", json={"email": "not-an-email", "password": PASSWORD})
    assert bad.status_code == 400


def test_class_code_is_required_when_configured(coded: TestClient) -> None:
    assert coded.get("/api/v1/auth/registration").json()["code_required"] is True
    assert _register(coded, "a@example.test")["status"] == 403
    assert _register(coded, "a@example.test", code="wrong")["status"] == 403
    assert _register(coded, "a@example.test", code=" ics487-class ")["status"] == 200
    assert "ics487" not in coded.get("/api/v1/auth/registration").text


def test_registration_can_be_closed(clean_db: Engine) -> None:
    with _client(clean_db, QUANTARA_REGISTRATION_ENABLED=False) as c:
        assert _register(c, "b@example.test")["status"] == 403


def test_registration_is_rate_limited_per_network(clean_db: Engine) -> None:
    with _client(clean_db, QUANTARA_REGISTRATIONS_PER_IP_PER_HOUR=3) as c:
        for i in range(3):
            c.cookies.clear()
            assert _register(c, f"s{i}@example.test")["status"] == 200
        c.cookies.clear()
        assert _register(c, "one-too-many@example.test")["status"] == 429


# ── Passwords ────────────────────────────────────────────────────────────


def test_change_password_signs_out_other_sessions(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "pat@example.test", "investor")
    other = TestClient(client.app)
    login(other, "pat@example.test")
    headers = login(client, "pat@example.test")
    wrong = client.post(
        "/api/v1/auth/password",
        json={"current_password": "nope nope nope", "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert wrong.status_code == 400
    ok = client.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=headers,
    )
    assert ok.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 200  # this session stays
    assert other.get("/api/v1/auth/me").status_code == 401  # the other is revoked
    client.cookies.clear()
    r = client.post(
        "/api/v1/auth/login", json={"email": "pat@example.test", "password": NEW_PASSWORD}
    )
    assert r.status_code == 200


def test_password_reset_is_single_use_and_never_reveals_accounts(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "lee@example.test", "investor")
    login(client, "lee@example.test")
    # The response is the same for a known and an unknown address.
    known = client.post("/api/v1/auth/password-reset", json={"email": "lee@example.test"})
    unknown = client.post("/api/v1/auth/password-reset", json={"email": "nobody@example.test"})
    assert known.status_code == unknown.status_code == 202
    assert known.content == unknown.content == b""
    with session_scope(session_factory) as s:
        issued = auth_service.issue_reset(s, "lee@example.test", ip=None)
        assert issued is not None
        token = issued[1]
    bad = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": "x" * 40, "new_password": NEW_PASSWORD},
    )
    assert bad.status_code == 400
    ok = client.post(
        "/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": NEW_PASSWORD}
    )
    assert ok.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401  # every session signed out
    reuse = client.post(
        "/api/v1/auth/password-reset/confirm", json={"token": token, "new_password": PASSWORD + "!"}
    )
    assert reuse.status_code == 400
    r = client.post(
        "/api/v1/auth/login", json={"email": "lee@example.test", "password": NEW_PASSWORD}
    )
    assert r.status_code == 200


def test_reset_requests_are_limited(session_factory: sessionmaker[Session]) -> None:
    make_user(session_factory, "kim@example.test", "investor")
    with session_scope(session_factory) as s:
        got = [auth_service.issue_reset(s, "kim@example.test", ip=None) for _ in range(5)]
    assert sum(g is not None for g in got) == auth_service.MAX_RESET_REQUESTS


def test_existing_accounts_keep_their_roles(session_factory: sessionmaker[Session]) -> None:
    make_user(session_factory, "teacher@example.test", "admin", "investor")
    with session_scope(session_factory) as s:
        roles = s.scalar(select(AppUser.roles).where(AppUser.email == "teacher@example.test"))
    assert sorted(roles or []) == ["admin", "investor"]


# ── Per-user account data ────────────────────────────────────────────────


def test_onboarding_and_preferences_persist_per_user(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "a@example.test", "investor")
    make_user(session_factory, "b@example.test", "investor")
    h = login(client, "a@example.test")
    fresh = client.get("/api/v1/account/settings").json()
    assert fresh["onboarding"]["completed_at"] is None
    r = client.put(
        "/api/v1/account/onboarding",
        json={"step": "horizon", "answers": {"experience": "some"}},
        headers=h,
    )
    assert r.status_code == 200
    client.put(
        "/api/v1/account/preferences",
        json={"goal": "grow_wealth", "exclusions": [" Crypto ", "crypto", ""], "theme": "dark"},
        headers=h,
    )
    done = client.put(
        "/api/v1/account/onboarding",
        json={"step": "done", "answers": {}, "completed_at": "2026-12-03T10:00:00Z"},
        headers=h,
    ).json()
    assert done["onboarding"]["completed_at"] is not None
    # Completion is never undone by a later save.
    again = client.put("/api/v1/account/onboarding", json={"step": "profile"}, headers=h).json()
    assert again["onboarding"]["completed_at"] is not None
    prefs = again["preferences"]
    assert prefs == {"goal": "grow_wealth", "exclusions": ["Crypto", "crypto"], "theme": "dark"}
    assert (
        client.put("/api/v1/account/preferences", json={"theme": "neon"}, headers=h).status_code
        == 422
    )
    # Another user sees nothing of this.
    client.cookies.clear()
    login(client, "b@example.test")
    other = client.get("/api/v1/account/settings").json()
    assert other["onboarding"]["completed_at"] is None
    assert other["preferences"]["goal"] is None


def test_saved_conversations_are_isolated(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    make_user(session_factory, "a@example.test", "investor")
    make_user(session_factory, "b@example.test", "investor")
    ha = login(client, "a@example.test")
    body = {
        "title": "Is my portfolio too risky?",
        "body": {"messages": [{"role": "user", "text": "hi"}]},
    }
    assert client.put("/api/v1/account/conversations/c-1", json=body, headers=ha).status_code == 200
    assert [c["id"] for c in client.get("/api/v1/account/conversations").json()] == ["c-1"]
    assert client.get("/api/v1/account/conversations/c-1").json()["body"] == body["body"]
    assert client.put("/api/v1/account/conversations/../x", json=body, headers=ha).status_code in {
        400,
        404,
    }

    client.cookies.clear()
    hb = login(client, "b@example.test")
    assert client.get("/api/v1/account/conversations").json() == []
    assert client.get("/api/v1/account/conversations/c-1").status_code == 404
    # B saving the same id creates B's own chat and leaves A's untouched.
    other = {"title": "B", "body": {"messages": []}}
    assert (
        client.put("/api/v1/account/conversations/c-1", json=other, headers=hb).status_code == 200
    )
    assert client.delete("/api/v1/account/conversations", headers=hb).status_code == 204

    client.cookies.clear()
    ha = login(client, "a@example.test")
    assert client.get("/api/v1/account/conversations/c-1").json()["title"] == body["title"]
    assert client.delete("/api/v1/account/conversations/c-1", headers=ha).status_code == 204
    assert client.get("/api/v1/account/conversations").json() == []


def test_account_endpoints_need_sign_in_and_csrf(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    assert client.get("/api/v1/account/settings").status_code == 401
    make_user(session_factory, "a@example.test", "investor")
    login(client, "a@example.test")
    assert client.put("/api/v1/account/preferences", json={}).status_code == 403  # no CSRF header


def test_deleting_a_user_removes_their_account_data(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    uid = make_user(session_factory, "gone@example.test", "investor")
    h = login(client, "gone@example.test")
    client.put("/api/v1/account/conversations/c1", json={"title": "t", "body": {}}, headers=h)
    client.put("/api/v1/account/preferences", json={"goal": "learn"}, headers=h)
    from quantara.account.models import AdvisorConversation, UserSettings

    with session_scope(session_factory) as s:
        s.delete(s.get(AppUser, uid))
    with session_scope(session_factory) as s:
        assert s.get(UserSettings, uid) is None
        assert s.scalars(select(AdvisorConversation)).first() is None


# ── Advisor usage guard ──────────────────────────────────────────────────


def _guard(**overrides: object):  # type: ignore[no-untyped-def]
    from quantara.copilot.limits import AdvisorGuard

    now = [0.0]
    g = AdvisorGuard(make_test_settings(**overrides), clock=lambda: now[0])
    return g, now


def test_guard_allows_one_answer_at_a_time_per_user() -> None:
    g, _ = _guard()
    a, b = uuid.uuid4(), uuid.uuid4()
    assert g.acquire(a) is None
    with pytest.raises(QuantaraError) as e:
        g.acquire(a)
    assert e.value.status == 429
    assert g.acquire(b) is None  # other users are not blocked
    g.release(a)
    assert g.acquire(a) is None


def test_guard_rate_limit_and_total_concurrency() -> None:
    g, now = _guard(ADVISOR_REQUESTS_PER_MINUTE=3, ADVISOR_CONCURRENT_TOTAL=2)
    u = uuid.uuid4()
    for _ in range(3):
        g.acquire(u)
        g.release(u)
    with pytest.raises(QuantaraError, match="Try again in"):
        g.acquire(u)
    now[0] = 61.0
    assert g.acquire(u) is None
    assert g.acquire(uuid.uuid4()) is None
    with pytest.raises(QuantaraError, match="busy"):
        g.acquire(uuid.uuid4())


def test_daily_limits_fall_back_to_guided_mode_instead_of_refusing() -> None:
    from quantara.copilot.limits import DAILY_BUDGET_NOTICE, DAILY_USER_NOTICE

    g, _ = _guard(ADVISOR_DAILY_REQUESTS_PER_USER=2, ADVISOR_REQUESTS_PER_MINUTE=0)
    u = uuid.uuid4()
    for _ in range(2):
        assert g.acquire(u) is None
        g.release(u, cost_usd=0.01)
    assert g.acquire(u) == DAILY_USER_NOTICE
    g.release(u)
    g2, _ = _guard(ADVISOR_DAILY_BUDGET_USD=0.05)
    v = uuid.uuid4()
    assert g2.acquire(v) is None
    g2.release(v, cost_usd=0.06)
    assert g2.acquire(v) == DAILY_BUDGET_NOTICE
    snap = g2.snapshot()
    assert snap["spend_today_usd"] == 0.06
    assert snap["users_today"] == 1


def test_advisor_over_daily_limit_answers_in_guided_mode(
    clean_db: Engine, session_factory: sessionmaker[Session]
) -> None:
    with _client(clean_db, ADVISOR_DAILY_REQUESTS_PER_USER=1) as c:
        make_user(session_factory, "q@example.test", "investor")
        h = login(c, "q@example.test")
        msg = {"messages": [{"role": "user", "content": "What is diversification?"}]}
        first = c.post("/api/v1/advisor/chat", json=msg, headers=h)
        assert first.status_code == 200
        second = c.post("/api/v1/advisor/chat", json=msg, headers=h).json()
        assert second["mode"] == "guided"
        assert any("today's AI answers" in n for n in second["notices"])
