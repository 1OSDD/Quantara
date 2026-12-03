"""Agents (orchestrated review) and the Monitoring Agent (alerts, critic, bounded learning).

Price rows are synthetic test fixtures; they exercise the pipeline, not markets.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from quantara.data.models import PriceBarDaily, RateObservation
from quantara.governance.chain import verify_chain
from quantara.governance.models import DecisionRecord
from quantara.knowledge.policy import load_policy
from quantara.monitoring.models import Alert
from quantara.universe.catalog import sync_catalog
from tests.helpers import login, make_user

pytestmark = pytest.mark.db
N = 420


def _seed(factory: sessionmaker[Session], crash: bool) -> None:
    now = datetime.now(UTC)
    end = (now - timedelta(days=1)).date()
    with factory() as db:
        sync_catalog(db)
        db.flush()
        # VTI and AGG: synthetic diversifier funds (policy 1.5.0), so a suggestion can move out
        # of crypto without parking the rest in cash. They do not crash.
        for sym, vol in (("BTC/USD", 0.035), ("ETH/USD", 0.045), ("VTI", 0.01), ("AGG", 0.003)):
            c = 100.0
            for i in range(N):
                c *= 1 + (vol if i % 2 else -vol * 0.95)
                if crash and i >= N - 3 and sym in ("BTC/USD", "ETH/USD"):
                    c *= 0.85  # a sharp three-day fall at the end
                db.add(
                    PriceBarDaily(
                        symbol=sym,
                        session_date=end - timedelta(days=N - 1 - i),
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
        for i in range(N + 5):
            db.add(
                RateObservation(
                    series_id="DGS3MO",
                    obs_date=end - timedelta(days=N + 4 - i),
                    value_pct=4.0,
                    provider="fred",
                    ingested_at=now,
                )
            )
        db.commit()


def _portfolio(client: TestClient, h: dict[str, str], holdings: list[dict[str, object]]) -> str:
    pr = client.post("/api/v1/portfolios", headers=h, json={"name": "Mine", "holdings": holdings})
    body = pr.json()
    client.post(f"/api/v1/proposals/{body['id']}/approve", headers=h)
    return str(body["portfolio_id"])


@pytest.fixture
def crashed(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    _seed(session_factory, crash=True)
    return session_factory


def test_monitoring_raises_plain_alerts_once_and_learns_within_bounds(
    client: TestClient, crashed: sessionmaker[Session]
) -> None:
    make_user(crashed, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    _portfolio(client, h, [{"symbol": "BTC/USD", "weight": 0.6}, {"symbol": "CASH", "weight": 0.4}])
    first = client.post("/api/v1/alerts/check", headers=h).json()
    assert first["raised"] >= 1
    again = client.post("/api/v1/alerts/check", headers=h).json()
    assert again["raised"] == 0  # de-duplicated within the policy window
    alerts = client.get("/api/v1/alerts", headers=h).json()
    move = next(a for a in alerts if a["kind"] == "price_move")
    assert move["title"].startswith("Bitcoin fell")
    assert "%" in move["title"]
    risk = [a for a in alerts if a["kind"] == "risk_band"]
    assert risk  # 60% bitcoin swings far beyond a balanced profile's limit
    # ...and that is said once: the volatility finding is not raised again as a risk_finding.
    assert not [a for a in alerts if a["title"] == "Swings more than suits your profile"]
    pol = load_policy("monitoring").data["thresholds"]["price_move"]
    r = client.post(
        f"/api/v1/alerts/{move['id']}/feedback", headers=h, json={"feedback": "not_useful"}
    )
    assert r.status_code == 200
    assert r.json()["status"] == "done"
    with crashed() as db:
        logs = db.scalars(
            select(DecisionRecord).where(DecisionRecord.type == "learning_update")
        ).all()
        assert len(logs) == 1
        assert logs[0].payload["old"] == pytest.approx(pol["default"])
        assert logs[0].payload["new"] == pytest.approx(pol["default"] * 1.1)
        # Repeated "not useful" can never push the threshold beyond the policy maximum.
        from quantara.monitoring.service import _learn, _policy, threshold

        uid = logs[0].user_id
        assert uid is not None
        for _ in range(40):
            _learn(db, uid, "price_move", 1.0, "test", datetime.now(UTC), _policy())
        assert threshold(db, uid, "price_move") == pytest.approx(pol["max"])
        for _ in range(60):
            _learn(db, uid, "price_move", -1.0, "test", datetime.now(UTC), _policy())
        assert threshold(db, uid, "price_move") == pytest.approx(pol["min"])
        db.rollback()
        assert verify_chain(db).ok


def test_a_stale_price_alert_resolves_once_prices_catch_up(
    client: TestClient, crashed: sessionmaker[Session]
) -> None:
    make_user(crashed, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _portfolio(
        client, h, [{"symbol": "ETH/USD", "weight": 0.5}, {"symbol": "CASH", "weight": 0.5}]
    )
    with crashed() as db:  # an alert left over from a past delay
        a = Alert(
            user_id=_owner(db, pid),
            portfolio_id=uuid.UUID(pid),
            kind="stale",
            severity="medium",
            subject="ETH/USD",
            title="Prices for Ethereum haven't updated",
            text="old",
            evidence={},
            created_at=datetime.now(UTC) - timedelta(days=10),
        )
        db.add(a)
        db.commit()
    client.post("/api/v1/alerts/check", headers=h)
    alerts = client.get("/api/v1/alerts", headers=h).json()
    stale = [x for x in alerts if x["kind"] == "stale"]
    assert stale
    assert all(x["status"] == "resolved" for x in stale)  # prices are current now


def _owner(db: Session, pid: str) -> uuid.UUID:
    from quantara.portfolio.models import Portfolio

    p = db.get(Portfolio, uuid.UUID(pid))
    assert p is not None
    return p.user_id


def test_alerts_are_private(client: TestClient, crashed: sessionmaker[Session]) -> None:
    make_user(crashed, "a@example.test", "investor")
    make_user(crashed, "b@example.test", "investor")
    h = login(client, "a@example.test")
    _portfolio(client, h, [{"symbol": "BTC/USD", "weight": 1.0}])
    client.post("/api/v1/alerts/check", headers=h)
    aid = client.get("/api/v1/alerts", headers=h).json()[0]["id"]
    client.post("/api/v1/auth/logout", headers=h)
    h2 = login(client, "b@example.test")
    assert client.get("/api/v1/alerts", headers=h2).json() == []
    bad = client.post(f"/api/v1/alerts/{aid}/feedback", headers=h2, json={"feedback": "useful"})
    assert bad.status_code == 404


def test_outcome_critic_labels_old_alerts(
    crashed: sessionmaker[Session], client: TestClient
) -> None:
    make_user(crashed, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    _portfolio(client, h, [{"symbol": "ETH/USD", "weight": 1.0}])
    client.post("/api/v1/alerts/check", headers=h)
    with crashed() as db:
        a = db.scalars(select(Alert).where(Alert.kind == "risk_band")).first()
        assert a is not None
        a.created_at = datetime.now(UTC) - timedelta(days=200)  # 20+ sessions of later prices
        db.commit()
        from quantara.monitoring.service import label_outcomes

        assert label_outcomes(db, datetime.now(UTC)) >= 1
        db.refresh(a)
        assert a.outcome in {"adverse", "calm"}
        db.commit()


def test_review_coordinates_agents_and_never_changes_the_portfolio(
    client: TestClient, crashed: sessionmaker[Session]
) -> None:
    make_user(crashed, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _portfolio(
        client, h, [{"symbol": "BTC/USD", "weight": 0.7}, {"symbol": "CASH", "weight": 0.3}]
    )
    v = client.post(f"/api/v1/portfolios/{pid}/review", headers=h).json()
    assert v["plan"] == "review_and_improve"
    agents = [s["agent"] for s in v["steps"]]
    assert agents == ["MDA", "IPA", "RSK", "OPT", "MON"]
    assert {"M-ORCH-3", "M-ORCH-4"} <= set(v["meta_rules"])
    assert v["next_steps"][0]["key"] == "improve"
    acts = [(m["sender"], m["performative"]) for m in v["messages"]]
    assert ("OPT", "propose") in acts
    assert ("ORCH", "propose") in acts  # to the user: a suggestion awaiting approval
    assert client.get(f"/api/v1/portfolios/{pid}", headers=h).json()["current_version"] == 1
    with crashed() as db:
        kinds = [
            r.payload.get("kind")
            for r in db.scalars(
                select(DecisionRecord).where(DecisionRecord.type == "recommendation")
            )
        ]
        assert "agent_review" in kinds


def test_review_of_unpriced_holdings_is_blocked_honestly(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    with session_factory() as db:
        sync_catalog(db)
        db.commit()
    make_user(session_factory, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _portfolio(client, h, [{"symbol": "SPY", "weight": 1.0}])
    v = client.post(f"/api/v1/portfolios/{pid}/review", headers=h).json()
    assert v["plan"] == "data_first"
    assert v["steps"][0]["status"] == "blocked"
    assert "M-ORCH-2" in v["meta_rules"]


def test_lab_agent_views_are_role_gated(client: TestClient, crashed: sessionmaker[Session]) -> None:
    make_user(crashed, "inv@example.test", "investor")
    make_user(crashed, "ke@example.test", "knowledge_engineer")
    h = login(client, "inv@example.test")
    assert client.get("/api/v1/lab/agents", headers=h).status_code == 403
    client.post("/api/v1/auth/logout", headers=h)
    h = login(client, "ke@example.test")
    specs = client.get("/api/v1/lab/agents", headers=h).json()
    assert [s["key"] for s in specs] == ["ORCH", "MDA", "IPA", "RSK", "OPT", "MON", "CPL"]
    assert all(s["performance"] and s["sensors"] and s["actuators"] for s in specs)
    mon = client.get("/api/v1/lab/monitoring", headers=h).json()
    assert mon["policy"]["data"]["label"] == "Quantara policy assumption"
