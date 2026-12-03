"""Rule-based risk diagnosis over real engine outputs, meta-rule suppression, lab access control.

Price rows are synthetic test fixtures; they exercise the rules, not markets.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from quantara.data.models import PriceBarDaily, RateObservation
from quantara.knowledge.policy import load_policy
from quantara.portfolio.analytics import portfolio_analytics
from quantara.portfolio.diagnosis import diagnose
from quantara.portfolio.models import InvestorProfile
from quantara.universe.catalog import sync_catalog
from tests.helpers import login, make_user

pytestmark = pytest.mark.db
N = 300
END = (datetime.now(UTC) - timedelta(days=1)).date()  # crypto expected bar is yesterday (UTC)


@pytest.fixture
def seeded(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    now = datetime.now(UTC)
    with session_factory() as db:
        sync_catalog(db)
        db.flush()
        for sym, drift, amp, ph in (("BTC/USD", 0.002, 0.05, 0.0), ("ETH/USD", 0.001, 0.08, 0.3)):
            for i in range(N):
                c = 100 * (1 + drift) ** i * (1 + amp * math.sin(i / 3 + ph))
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


def _ids(items: list[dict]) -> set[str]:
    return {i["rule_id"] for i in items}


def test_insights_follow_policy_and_engine(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pr = client.post(
        "/api/v1/portfolios",
        headers=h,
        json={
            "name": "Mix",
            "holdings": [{"symbol": "BTC/USD", "weight": 0.6}, {"symbol": "CASH", "weight": 0.4}],
        },
    ).json()
    client.post(f"/api/v1/proposals/{pr['id']}/approve", headers=h)
    r = client.get(f"/api/v1/portfolios/{pr['portfolio_id']}/risk")
    assert r.status_code == 200, r.text
    body = r.json()
    d, a = body["diagnosis"], body["analytics"]
    assert d["profile_class"] == "balanced"
    assert d["profile_is_default"] is True
    limits = load_policy("risk_limits").data["profiles"]["balanced"]
    ids = _ids(d["insights"])
    assert "RSK-FIT-002" in ids  # 60% crypto > 5% balanced limit
    crypto = next(i for i in d["insights"] if i["rule_id"] == "RSK-FIT-002")
    assert crypto["evidence"] == {"w": 0.6, "lim": limits["crypto_max"]}
    assert "60.0%" in crypto["text"]
    assert "Balanced" in crypto["text"]
    assert ("RSK-FIT-001" in ids) == (a["volatility"]["value"] > limits["vol_max"])
    assert "RSK-FIT-003" not in ids  # 40% cash >= 3% minimum
    assert "RSK-DIV-001" not in ids  # one risky asset plus cash: ratio is 1 by construction
    severities = [i["severity"] for i in d["insights"]]
    order = {"high": 3, "medium": 2, "low": 1, "info": 0}
    assert severities == sorted(severities, key=lambda s: -order[s])
    assert d["trace_id"] is not None
    assert "not that the portfolio is safe" in d["assumption"]


def test_profile_changes_limits(client: TestClient, seeded: sessionmaker[Session]) -> None:
    uid = make_user(seeded, "inv@example.test", "investor")
    with seeded() as db:
        db.add(InvestorProfile(user_id=uid, answers={}, risk_class="aggressive", trace={}))
        db.commit()
    h = login(client, "inv@example.test")
    d = client.post(
        "/api/v1/risk/preview",
        headers=h,
        json={
            "holdings": [{"symbol": "BTC/USD", "weight": 0.15}, {"symbol": "CASH", "weight": 0.85}]
        },
    ).json()["diagnosis"]
    assert d["profile_label"] == "Adventurous"
    assert d["profile_is_default"] is False
    assert "RSK-FIT-002" not in _ids(d["insights"])  # 15% <= 20% adventurous limit
    assert d["trace_id"] is None  # previews store nothing


def test_missing_data_and_concentration(client: TestClient, seeded: sessionmaker[Session]) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    d = client.post(
        "/api/v1/risk/preview",
        headers=h,
        json={
            "holdings": [{"symbol": "AAPL", "weight": 0.5}, {"symbol": "BTC/USD", "weight": 0.5}]
        },
    ).json()["diagnosis"]
    assert _ids(d["data_notes"]) == {"RSK-DQ-002"}
    assert {"RSK-CONC-001", "RSK-FIT-002"} <= _ids(d["insights"])
    assert "RSK-FIT-001" not in _ids(d["insights"])  # no volatility without full data
    conc = next(i for i in d["insights"] if i["rule_id"] == "RSK-CONC-001")
    assert conc["subject"] == "AAPL"
    assert "Apple" in conc["text"]


def test_stale_prices_suppress_dependent_checks(seeded: sessionmaker[Session]) -> None:
    holdings = [{"symbol": "BTC/USD", "weight": 0.5}, {"symbol": "ETH/USD", "weight": 0.5}]
    later = datetime.combine(END + timedelta(days=10), datetime.min.time(), tzinfo=UTC)
    with seeded() as db:
        a = portfolio_analytics(db, holdings)
        fresh = diagnose(db, holdings, a, user_id=None, now=datetime.now(UTC), persist=False)
        stale = diagnose(db, holdings, a, user_id=None, now=later, persist=False)
    assert _ids([i.model_dump() for i in stale.data_notes]) == {"RSK-DQ-003"}
    for rule in ("RSK-FIT-001", "RSK-CORR-001"):
        assert rule not in {i.rule_id for i in stale.insights}
    suppressed_any = {"RSK-FIT-001", "RSK-CORR-001"} & {i.rule_id for i in fresh.insights}
    assert bool(stale.limited) == bool(suppressed_any)


def test_lab_is_role_gated_and_explains(client: TestClient, seeded: sessionmaker[Session]) -> None:
    make_user(seeded, "inv@example.test", "investor")
    make_user(seeded, "ke@example.test", "knowledge_engineer")
    h = login(client, "inv@example.test")
    pr = client.post(
        "/api/v1/portfolios",
        headers=h,
        json={"name": "Mix", "holdings": [{"symbol": "BTC/USD", "weight": 1.0}]},
    ).json()
    client.post(f"/api/v1/proposals/{pr['id']}/approve", headers=h)
    tid = client.get(f"/api/v1/portfolios/{pr['portfolio_id']}/risk").json()["diagnosis"][
        "trace_id"
    ]
    assert client.get("/api/v1/lab/traces").status_code == 403
    assert client.get("/api/v1/lab/rulebases/risk").status_code == 403

    hk = login(client, "ke@example.test")
    t = client.get(f"/api/v1/lab/traces/{tid}").json()
    assert t["engine"] == "forward"
    assert t["rulebase_ref"].startswith("risk@")
    assert t["trace"]["cycles"][0]["selected"]["reason"]
    wn = client.post(
        "/api/v1/lab/why-not", headers=hk, json={"trace_id": tid, "rule_id": "RSK-CONC-001"}
    ).json()
    assert wn["would_fire"] is False
    assert wn["failed_condition"] == "asset_type(?a, equity)"
    rb = client.get("/api/v1/lab/rulebases/risk").json()
    assert any(r["id"] == "MR-DQ-01" and r["type"] == "meta" for r in rb["rules"])
    assert client.get("/api/v1/lab/policies/risk_limits").json()["data"]["label"] == (
        "Quantara policy assumption"
    )


def test_one_missing_session_is_not_material_but_two_are(seeded: sessionmaker[Session]) -> None:
    """stale_material_sessions (Quantara policy assumption): one late provider day does not raise
    a data finding or suppress checks; two missing days do."""
    from quantara.portfolio.diagnosis import stale_symbols

    assert load_policy("risk_limits").data["general"]["stale_material_sessions"] == 2
    noon = datetime.min.time().replace(hour=12)
    one_late = datetime.combine(END + timedelta(days=2), noon, tzinfo=UTC)  # expected END+1
    two_late = datetime.combine(END + timedelta(days=3), noon, tzinfo=UTC)
    holdings = [{"symbol": "BTC/USD", "weight": 0.5}, {"symbol": "ETH/USD", "weight": 0.5}]
    both = ["BTC/USD", "ETH/USD"]
    with seeded() as db:
        assert stale_symbols(db, both, one_late) == set()
        assert stale_symbols(db, both, one_late, min_lag=1) == set(both)
        assert stale_symbols(db, both, two_late) == set(both)
        a = portfolio_analytics(db, holdings)
        d = diagnose(db, holdings, a, user_id=None, now=one_late, persist=False)
    assert "RSK-DQ-003" not in _ids([i.model_dump() for i in d.data_notes])


def test_diagnosis_reports_the_profile_limits_it_used(seeded: sessionmaker[Session]) -> None:
    holdings = [{"symbol": "BTC/USD", "weight": 0.5}, {"symbol": "ETH/USD", "weight": 0.5}]
    with seeded() as db:
        a = portfolio_analytics(db, holdings)
        d = diagnose(db, holdings, a, user_id=None, now=datetime.now(UTC), persist=False)
    prof = load_policy("risk_limits").data["profiles"][d.profile_class]
    assert d.limits["vol_max"] == prof["vol_max"]
    assert "risk_aversion" not in d.limits
