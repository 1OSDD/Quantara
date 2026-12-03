"""Optimisation API: profile limits, alternatives, conflicts, Stage A, records; CSP lab access.

Price rows are synthetic test fixtures; they exercise the pipeline, not markets.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from quantara.data.models import PriceBarDaily, RateObservation
from quantara.governance.chain import verify_chain
from quantara.governance.models import DecisionRecord
from quantara.knowledge.policy import load_policy
from quantara.universe.catalog import sync_catalog
from tests.helpers import login, make_user

pytestmark = pytest.mark.db
N = 400
END = (datetime.now(UTC) - timedelta(days=1)).date()


@pytest.fixture
def seeded(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    now = datetime.now(UTC)
    rng = np.random.default_rng(487)
    with session_factory() as db:
        sync_catalog(db)
        db.flush()
        for sym, drift, vol in (
            ("BTC/USD", 0.0015, 0.03),
            ("ETH/USD", 0.001, 0.04),
            ("VTI", 0.0004, 0.01),  # diversifier funds (policy 1.5.0)
            ("AGG", 0.0001, 0.003),
        ):
            c = 100.0
            for i in range(N):
                c *= 1 + drift + vol * rng.standard_normal() + 0.002 * math.sin(i / 5)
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


def _portfolio(client: TestClient, h: dict[str, str], holdings: list[dict[str, object]]) -> str:
    pr = client.post(
        "/api/v1/portfolios", headers=h, json={"name": "Mix", "holdings": holdings}
    ).json()
    assert client.post(f"/api/v1/proposals/{pr['id']}/approve", headers=h).status_code == 200
    return str(pr["portfolio_id"])


def test_suggestions_respect_the_profile_and_change_nothing(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _portfolio(
        client, h, [{"symbol": "BTC/USD", "weight": 0.6}, {"symbol": "CASH", "weight": 0.4}]
    )
    r = client.post(
        f"/api/v1/portfolios/{pid}/optimize", headers=h, json={"goal": "fit", "add": ["ETH/USD"]}
    )
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["available"]
    assert v["profile_label"] == "Balanced"
    assert v["profile_assumed"]
    assert {a["key"] for a in v["alternatives"]} == {
        "current",
        "fit",
        "safer",
        "efficient",
        "equal",
        "even_risk",
    }
    assert v["recommended"] == "fit"
    limits = load_policy("risk_limits").data["profiles"]["balanced"]
    for alt in v["alternatives"]:
        if alt["key"] == "current" or alt["status"] != "OPTIMAL":
            continue
        w = {x["symbol"]: x["weight"] for x in alt["weights"]}
        assert sum(w.values()) == pytest.approx(1.0, abs=1e-9)
        assert w.get("BTC/USD", 0) + w.get("ETH/USD", 0) <= limits["crypto_max"] + 1e-4, alt["key"]
        assert limits["cash_min"] - 1e-4 <= w.get("CASH", 0) <= limits["cash_max"] + 1e-4, alt[
            "key"
        ]
        assert alt["expected_return"]["source"]["method"].startswith("estimate")
    fit = next(a for a in v["alternatives"] if a["key"] == "fit")
    assert fit["volatility"]["value"] <= limits["vol_max"] + 1e-6
    current = next(a for a in v["alternatives"] if a["key"] == "current")
    assert current["turnover"] == 0
    sources = {c["id"]: c["source"] for c in v["constraints"]}
    assert sources["group_max:crypto"] == "profile"
    assert sources["budget"] == "system"
    assert v["frontier"]
    assert v["cml"] is not None
    # Crypto and cash cannot reach 100% within the limits, so broad funds were considered (1.5.0).
    assert any("broad funds were considered" in n for n in v["notes"]), v["notes"]
    equal = next(a for a in v["alternatives"] if a["key"] == "equal")
    assert "adjusted to fit your limits" in equal["text"]  # crypto cap moved it off 1/n
    assert v["risk"] is not None
    assert v["record_id"]
    assert any("not forecasts" in a for a in v["assumptions"])
    # Nothing changed: still version 1, and the run is a verifiable recommendation record.
    assert client.get(f"/api/v1/portfolios/{pid}").json()["current_version"] == 1
    with seeded() as db:
        rec = db.scalars(
            select(DecisionRecord).where(DecisionRecord.type == "recommendation")
        ).all()
        assert len(rec) == 1
        assert rec[0].payload["recommended"] == "fit"
        assert verify_chain(db).ok


def test_conflicting_limits_are_explained_not_relaxed(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _portfolio(
        client, h, [{"symbol": "BTC/USD", "weight": 0.6}, {"symbol": "CASH", "weight": 0.4}]
    )
    r = client.post(f"/api/v1/portfolios/{pid}/optimize", headers=h, json={"keep": ["BTC/USD"]})
    v = r.json()
    assert r.status_code == 200
    assert v["conflict"] is not None
    assert {c["id"] for c in v["conflict"]["conflict"]} == {"lock:BTC/USD", "group_max:crypto"}
    # A kept holding is never proposed for relaxation; the profile cap is, and labelled as such.
    assert [x["constraint_id"] for x in v["conflict"]["relaxations"]] == ["group_max:crypto"]
    assert v["conflict"]["relaxations"][0]["source"] == "profile"
    fit = next(a for a in v["alternatives"] if a["key"] == "fit")
    assert fit["status"] == "INFEASIBLE"
    assert v["recommended"] is None


def test_stage_a_limits_the_number_of_holdings(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _portfolio(
        client, h, [{"symbol": "BTC/USD", "weight": 0.5}, {"symbol": "CASH", "weight": 0.5}]
    )
    body = {"goal": "safer", "add": ["ETH/USD"], "max_holdings": 2, "min_position": 0.02}
    v = client.post(f"/api/v1/portfolios/{pid}/optimize", headers=h, json=body).json()
    assert v["stage_a"]["status"] == "FEASIBLE"
    assert len(v["stage_a"]["support"]) <= 2
    safer = next(a for a in v["alternatives"] if a["key"] == "safer")

    held = [x for x in safer["weights"] if x["weight"] > 0]
    assert 1 <= len(held) <= 2
    assert all(x["weight"] >= 0.02 - 1e-4 for x in held)


def test_unknown_or_unpriced_candidates(client: TestClient, seeded: sessionmaker[Session]) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _portfolio(client, h, [{"symbol": "BTC/USD", "weight": 1.0}])
    bad = client.post(f"/api/v1/portfolios/{pid}/optimize", headers=h, json={"add": ["NOPE"]})
    assert bad.status_code == 400
    v = client.post(f"/api/v1/portfolios/{pid}/optimize", headers=h, json={"add": ["SPY"]}).json()
    assert [s["symbol"] for s in v["skipped"]] == ["SPY"]  # no price rows for SPY in this test
    assert v["available"]


def test_csp_lab_is_role_gated_and_runs_lecture_problems(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    make_user(seeded, "ke@example.test", "knowledge_engineer")
    h = login(client, "inv@example.test")
    assert (
        client.post("/api/v1/lab/csp/run", headers=h, json={"problem": "four_houses"}).status_code
        == 403
    )
    client.post("/api/v1/auth/logout", headers=h)
    h = login(client, "ke@example.test")
    r = client.post(
        "/api/v1/lab/csp/run",
        headers=h,
        json={"problem": "four_houses", "algorithms": ["A1", "A6"]},
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert all(x["solution"] == {"A": 3, "B": 4, "C": 2, "D": 1} for x in out["results"])
    assert out["results"][0]["preprocessing"] == [
        {"var": "C", "removed": [4]},
        {"var": "D", "removed": [2]},
    ]
    alloc = {"assets": ["A", "B", "C"], "grid": 0.1, "upper": {"A": 0.36, "B": 0.36, "C": 0.36}}
    r = client.post(
        "/api/v1/lab/csp/run",
        headers=h,
        json={"problem": "allocation", "algorithms": ["A5"], "allocation": alloc},
    )
    assert r.json()["allocation"]["status"] == "GRID_INFEASIBLE"
    bad = client.post(
        "/api/v1/lab/csp/run", headers=h, json={"problem": "queens", "algorithms": ["Z9"]}
    )
    assert bad.status_code == 400
