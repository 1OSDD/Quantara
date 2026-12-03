"""Every route declares an access policy; system endpoints, headers and secret hygiene."""

from __future__ import annotations

import pytest
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts
from fastapi.testclient import TestClient

from quantara.api.app import create_app
from quantara.api.deps import Access
from tests.conftest import make_test_settings

EXPECTED_PUBLIC = {
    ("GET", "/healthz"),
    ("GET", "/readyz"),
    ("GET", "/api/v1/system/info"),
    ("POST", "/api/v1/auth/login"),
    # Self-service accounts (ADR-037): investor-only sign-up and password reset.
    ("GET", "/api/v1/auth/registration"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/password-reset"),
    ("POST", "/api/v1/auth/password-reset/confirm"),
}


def _policies(dep: Dependant) -> set[int]:
    found: set[int] = set()
    if isinstance(dep.call, Access):
        found.add(id(dep.call))
    for sub in dep.dependencies:
        found |= _policies(sub)
    return found


def test_every_route_declares_exactly_one_access_policy() -> None:
    app = create_app(make_test_settings(), runtime_factory=None, spa_dist=None)
    public: set[tuple[str, str]] = set()
    routes = [c.route for c in iter_route_contexts(app.routes) if isinstance(c.route, APIRoute)]
    assert len(routes) >= 12  # guard against silently iterating nothing
    for route in routes:
        policies = _policies(route.dependant)
        assert len(policies) == 1, f"{route.path} declares {len(policies)} access policies"
        policy = next(d.call for d in _walk(route.dependant) if isinstance(d.call, Access))
        if policy.public:
            public |= {(m, route.path) for m in route.methods or ()}
    assert public == EXPECTED_PUBLIC


def _walk(dep: Dependant) -> list[Dependant]:
    out = [dep]
    for sub in dep.dependencies:
        out.extend(_walk(sub))
    return out


@pytest.mark.db
def test_health_ready_and_security_headers(client: TestClient) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
    r = client.get("/readyz")
    body = r.json()
    assert body["ready"] is True, body
    names = {c["name"] for c in body["checks"]}
    assert {"database", "singleton_lock", "singleton_duties"} <= names
    for header in (
        "X-Trace-Id",
        "X-Content-Type-Options",
        "Content-Security-Policy",
        "X-Frame-Options",
    ):
        assert header in r.headers


@pytest.mark.db
def test_unknown_route_is_problem_json(client: TestClient) -> None:
    r = client.get("/api/v1/does-not-exist")
    assert r.status_code == 404
    assert r.json()["code"] == "NOT_FOUND"


@pytest.mark.db
def test_data_sources_never_leak_credentials(clean_db: object) -> None:
    secret = "sk-test-SHOULD-NEVER-APPEAR-123456"
    settings = make_test_settings(TIINGO_API_TOKEN=secret)
    app = create_app(settings, spa_dist=None)
    from quantara.core.db import session_scope
    from quantara.governance.auth import create_user

    with TestClient(app) as c:
        with session_scope(app.state.session_factory) as s:
            create_user(
                s, email="ana@example.test", password="p" * 14, display_name="A", roles=["investor"]
            )
        c.post("/api/v1/auth/login", json={"email": "ana@example.test", "password": "p" * 14})
        r = c.get("/api/v1/data-sources")
        assert r.status_code == 200
        assert secret not in r.text
        tiingo = next(p for p in r.json() if p["provider_id"] == "tiingo")
        assert tiingo["credentials_configured"] is True
        assert tiingo["connection"] == "active"
        alpaca = next(p for p in r.json() if p["provider_id"] == "alpaca")
        assert alpaca["connection"] == "partial"  # keyless crypto still works
        edgar = next(p for p in r.json() if p["provider_id"] == "sec_edgar")
        assert edgar["connection"] == "not_built"
        assert alpaca["verification"]["dividends"] == "U"


def test_openapi_document_generates() -> None:
    app = create_app(make_test_settings(), runtime_factory=None, spa_dist=None)
    doc = app.openapi()
    assert "/api/v1/governance/chain/verify" in doc["paths"]
    assert "MarketStatusOut" in doc["components"]["schemas"]


def test_spa_fallback_never_masks_api_paths(tmp_path: object) -> None:
    from pathlib import Path

    dist = Path(str(tmp_path))
    (dist / "assets").mkdir()
    (dist / "index.html").write_text("<!doctype html><title>spa</title>", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    app = create_app(make_test_settings(), runtime_factory=None, spa_dist=dist)
    with TestClient(app) as c:
        assert "spa" in c.get("/governance").text  # client-side route -> index.html
        assert c.get("/favicon.svg").text == "<svg/>"
        r = c.get("/api/v1/nope")
        assert r.status_code == 404
        assert r.headers["content-type"].startswith("application/problem+json")
        assert c.get("/../pyproject.toml").status_code in {200, 404}
        assert "requires-python" not in c.get("/..%2fpyproject.toml").text
