"""Portfolio lifecycle (proposal -> approval -> version + decision record) and analytics.

Price rows are synthetic test fixtures inserted directly; they test computation, not markets.
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from quantara.analytics import metrics as am
from quantara.data.models import PriceBarDaily, RateObservation
from quantara.governance.chain import verify_chain
from quantara.universe.catalog import sync_catalog
from tests.helpers import login, make_user

pytestmark = pytest.mark.db
END = date(2026, 11, 29)
N = 300


def _path(i: int, drift: float, amp: float, phase: float) -> float:
    return 100 * (1 + drift) ** i * (1 + amp * math.sin(i / 3 + phase))


@pytest.fixture
def seeded(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    now = datetime.now(UTC)
    with session_factory() as db:
        sync_catalog(db)
        db.flush()
        for sym, drift, amp, ph in (("BTC/USD", 0.002, 0.05, 0.0), ("ETH/USD", 0.001, 0.08, 1.0)):
            for i in range(N):
                c = _path(i, drift, amp, ph)
                db.add(
                    PriceBarDaily(
                        symbol=sym,
                        session_date=END - timedelta(days=N - 1 - i),
                        open=c,
                        high=c,
                        low=c,
                        close=c,
                        volume=1.0,
                        adj_basis="split_dividend",
                        provider="alpaca",
                        ingested_at=now,
                    )
                )
        for i in range(N + 10):
            db.add(
                RateObservation(
                    series_id="DGS3MO",
                    obs_date=END - timedelta(days=N + 9 - i),
                    value_pct=4.0,
                    provider="fred",
                    ingested_at=now,
                )
            )
        db.commit()
    return session_factory


def _create(client: TestClient, h: dict[str, str], holdings: list[dict[str, object]]) -> dict:
    r = client.post(
        "/api/v1/portfolios",
        json={"name": "My mix", "goal": "grow", "holdings": holdings},
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_nothing_is_held_until_approved(client: TestClient, seeded: sessionmaker[Session]) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pr = _create(
        client, h, [{"symbol": "BTC/USD", "weight": 0.6}, {"symbol": "CASH", "weight": 0.4}]
    )
    assert pr["status"] == "pending"
    assert [c["kind"] for c in pr["changes"]] == ["add", "add"]
    pid = pr["portfolio_id"]
    before = client.get(f"/api/v1/portfolios/{pid}").json()
    assert before["current_version"] == 0
    assert before["holdings"] == []
    assert before["pending_proposals"] == 1

    approved = client.post(f"/api/v1/proposals/{pr['id']}/approve", headers=h).json()
    assert approved["status"] == "approved"
    after = client.get(f"/api/v1/portfolios/{pid}").json()
    assert after["current_version"] == 1
    assert {x["symbol"]: x["weight"] for x in after["holdings"]} == {"BTC/USD": 0.6, "CASH": 0.4}
    assert after["versions"][0]["decision_seq"] is not None
    # decided proposals cannot be decided again
    assert client.post(f"/api/v1/proposals/{pr['id']}/reject", headers=h).status_code == 409
    with seeded() as db:
        assert verify_chain(db).ok


def test_stale_proposal_cannot_be_approved(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pr = _create(client, h, [{"symbol": "BTC/USD", "weight": 1.0}])
    pid = pr["portfolio_id"]
    client.post(f"/api/v1/proposals/{pr['id']}/approve", headers=h)
    a = client.post(
        f"/api/v1/portfolios/{pid}/proposals",
        headers=h,
        json={"holdings": [{"symbol": "ETH/USD", "weight": 1.0}]},
    ).json()
    b = client.post(
        f"/api/v1/portfolios/{pid}/proposals",
        headers=h,
        json={"holdings": [{"symbol": "CASH", "weight": 1.0}]},
    ).json()
    assert client.post(f"/api/v1/proposals/{a['id']}/approve", headers=h).status_code == 200
    r = client.post(f"/api/v1/proposals/{b['id']}/approve", headers=h)
    assert r.status_code == 409
    assert r.json()["code"] == "GOV_PROPOSAL_STALE"


def test_validation_and_isolation(client: TestClient, seeded: sessionmaker[Session]) -> None:
    make_user(seeded, "a@example.test", "investor")
    make_user(seeded, "b@example.test", "investor")
    h = login(client, "a@example.test")
    bad = client.post(
        "/api/v1/portfolios",
        headers=h,
        json={"name": "x", "holdings": [{"symbol": "BTC/USD", "weight": 0.5}]},
    )
    assert bad.status_code == 422
    assert "100%" in bad.text
    idx = client.post(
        "/api/v1/portfolios",
        headers=h,
        json={"name": "x", "holdings": [{"symbol": "NOT-A-THING", "weight": 1.0}]},
    )
    assert idx.status_code == 400
    pr = _create(client, h, [{"symbol": "BTC/USD", "weight": 1.0}])
    hb = login(client, "b@example.test")
    assert client.get(f"/api/v1/portfolios/{pr['portfolio_id']}").status_code == 404
    assert client.post(f"/api/v1/proposals/{pr['id']}/approve", headers=hb).status_code == 404
    assert client.get("/api/v1/portfolios").json() == []


def test_analytics_match_engine(client: TestClient, seeded: sessionmaker[Session]) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pr = _create(
        client,
        h,
        [
            {"symbol": "BTC/USD", "weight": 0.5},
            {"symbol": "ETH/USD", "weight": 0.3},
            {"symbol": "CASH", "weight": 0.2},
        ],
    )
    client.post(f"/api/v1/proposals/{pr['id']}/approve", headers=h)
    resp = client.get(f"/api/v1/portfolios/{pr['portfolio_id']}/analytics")
    a = resp.json()
    assert resp.status_code == 200, resp.text
    assert a["available"] is True

    btc = np.array([_path(i, 0.002, 0.05, 0.0) for i in range(N)])
    eth = np.array([_path(i, 0.001, 0.08, 1.0) for i in range(N)])
    # crypto-only priced assets -> calendar-day annualisation; 1Y window covers all 300 days
    rf = 0.04 / 365
    r = np.column_stack([am.simple_returns(btc), am.simple_returns(eth), np.full(N - 1, rf)])
    port = r @ np.array([0.5, 0.3, 0.2])
    assert a["observations"] == N - 1
    assert a["volatility"]["value"] == pytest.approx(am.volatility(port, 365))
    assert a["period_return"]["value"] == pytest.approx(np.prod(1 + port) - 1)
    assert a["sharpe"]["value"] == pytest.approx(am.sharpe_ratio(port, rf, 365))
    assert a["var_95"]["value"] == pytest.approx(am.historical_var(port, 0.95))
    shares = {x["symbol"]: x["risk_share"]["value"] for x in a["holdings"]}
    assert sum(shares.values()) == pytest.approx(1.0)
    assert a["concentration_hhi"]["value"] == pytest.approx(0.25 + 0.09 + 0.04)
    assert a["return_class"] == "total_return"
    assert {e["key"] for e in a["by_asset_class"]} == {"crypto", "cash"}
    assert a["growth"][0]["value"] == pytest.approx(100.0)
    assert a["beta"]["freshness"] == "UNAVAILABLE"


def test_missing_data_makes_portfolio_figures_unavailable(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    r = client.post(
        "/api/v1/analytics/preview",
        headers=h,
        json={"holdings": [{"symbol": "BTC/USD", "weight": 0.5}, {"symbol": "SPY", "weight": 0.5}]},
    )
    a = r.json()
    assert a["available"] is False
    assert a["missing_data"] == ["SPY"]
    assert a["volatility"]["value"] is None
    assert "SPY" in a["volatility"]["unavailable_reason"]
    assert a["concentration_hhi"]["value"] == pytest.approx(0.5)  # weights-only, still valid


def test_every_owned_resource_is_isolated_between_users(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    """A second investor can neither see nor act on anything the first one owns."""
    make_user(seeded, "a@example.test", "investor")
    make_user(seeded, "b@example.test", "investor")
    ha = login(client, "a@example.test")
    pr = _create(
        client, ha, [{"symbol": "BTC/USD", "weight": 0.6}, {"symbol": "CASH", "weight": 0.4}]
    )
    pid = pr["portfolio_id"]
    assert client.post(f"/api/v1/proposals/{pr['id']}/approve", headers=ha).status_code == 200
    pending = _create(client, ha, [{"symbol": "ETH/USD", "weight": 1.0}])
    assert (
        client.post("/api/v1/watchlist", json={"symbol": "BTC/USD"}, headers=ha).status_code == 204
    )
    answers = {
        "drop_reaction": "hold",
        "horizon": "5to10",
        "income_need": "no",
        "emergency_fund": "yes",
        "experience": "some",
    }
    saved = client.post(
        "/api/v1/profile/assess", json={"answers": answers, "save": True}, headers=ha
    )
    assert saved.status_code == 200
    client.put("/api/v1/account/preferences", json={"goal": "learn"}, headers=ha)

    client.cookies.clear()
    hb = login(client, "b@example.test")
    assert client.get("/api/v1/portfolios").json() == []
    for path in ("", "/analytics", "/risk", "/scenarios/history"):
        assert client.get(f"/api/v1/portfolios/{pid}{path}").status_code == 404, path
    for path, body in (
        ("/optimize", {"objective": "min_variance"}),
        ("/scenarios/shock", {"shocks": {"BTC/USD": -0.2}}),
        ("/backtest", {}),
    ):
        r = client.post(f"/api/v1/portfolios/{pid}{path}", json=body, headers=hb)
        assert r.status_code == 404, (path, r.status_code, r.text[:200])
    assert client.get(f"/api/v1/proposals/{pending['id']}").status_code == 404
    assert client.post(f"/api/v1/proposals/{pending['id']}/approve", headers=hb).status_code == 404
    assert client.post(f"/api/v1/proposals/{pending['id']}/reject", headers=hb).status_code == 404
    assert client.delete(f"/api/v1/portfolios/{pid}", headers=hb).status_code == 404
    assert client.get("/api/v1/instruments", params={"watchlist": True}).json() == []
    assert client.get("/api/v1/profile").json() is None
    assert client.get("/api/v1/alerts").json() == []
    assert client.get("/api/v1/account/settings").json()["preferences"]["goal"] is None

    # A's data is intact.
    client.cookies.clear()
    login(client, "a@example.test")
    assert {p["id"] for p in client.get("/api/v1/portfolios").json()} == {
        pid,
        pending["portfolio_id"],
    }
    assert [
        i["symbol"] for i in client.get("/api/v1/instruments", params={"watchlist": True}).json()
    ] == ["BTC/USD"]
    assert client.get("/api/v1/profile").json()["profile_class"]
