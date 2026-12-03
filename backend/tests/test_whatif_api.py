"""What-if API: shocks, historical replays and backtests on seeded synthetic prices.

Price rows are synthetic test fixtures; they exercise the pipeline, not markets.
"""

from __future__ import annotations

import math
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from quantara.data.models import PriceBarDaily, RateObservation
from quantara.universe.catalog import sync_catalog
from tests.helpers import login, make_user

pytestmark = pytest.mark.db
START = date(2021, 6, 1)
N = 800


@pytest.fixture
def seeded(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    now = datetime.now(UTC)
    rng = np.random.default_rng(7)
    common = rng.standard_normal(N)
    with session_factory() as db:
        sync_catalog(db)
        db.flush()
        for sym, vol, load in (("BTC/USD", 0.03, 0.9), ("ETH/USD", 0.04, 0.8)):
            c = 100.0
            for i in range(N):
                z = load * common[i] + math.sqrt(1 - load**2) * rng.standard_normal()
                c *= 1 + 0.0005 + vol * z
                db.add(
                    PriceBarDaily(
                        symbol=sym,
                        session_date=START + timedelta(days=i),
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
        for i in range(N):
            db.add(
                RateObservation(
                    series_id="DGS3MO",
                    obs_date=START + timedelta(days=i),
                    value_pct=3.0,
                    provider="fred",
                    ingested_at=now,
                )
            )
        db.commit()
    return session_factory


def _pid(client: TestClient, h: dict[str, str]) -> str:
    holdings = [
        {"symbol": "BTC/USD", "weight": 0.4},
        {"symbol": "ETH/USD", "weight": 0.2},
        {"symbol": "CASH", "weight": 0.4},
    ]
    pr = client.post("/api/v1/portfolios", headers=h, json={"name": "Mix", "holdings": holdings})
    body = pr.json()
    client.post(f"/api/v1/proposals/{body['id']}/approve", headers=h)
    return str(body["portfolio_id"])


def test_shock_propagates_and_reports_unavailable_proxies(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _pid(client, h)
    url = f"/api/v1/portfolios/{pid}/scenarios/shock"
    v = client.post(url, headers=h, json={"preset": "bitcoin_falls"}).json()
    assert v["available"], v
    rows = {r["symbol"]: r for r in v["rows"]}
    assert rows["BTC/USD"]["change"]["value"] == pytest.approx(-0.5)
    assert rows["ETH/USD"]["change"]["value"] < -0.2  # strongly correlated in the fixture
    assert abs(rows["CASH"]["change"]["value"]) < 0.01
    total = sum(r["contribution"]["value"] for r in v["rows"])
    assert v["portfolio"]["value"] == pytest.approx(total)
    assert v["low"]["value"] <= v["portfolio"]["value"] <= v["high"]["value"]
    assert any("not a prediction" in a for a in v["assumptions"])
    spy = client.post(url, headers=h, json={"preset": "stocks_fall"}).json()
    assert not spy["available"]
    assert "price history" in spy["unavailable_reason"]
    assert client.post(url, headers=h, json={"shocks": {"BTC/USD": -5}}).status_code == 400


def test_history_only_shows_fully_covered_episodes(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _pid(client, h)
    v = client.get(f"/api/v1/portfolios/{pid}/scenarios/history", headers=h).json()
    by = {e["key"]: e for e in v["episodes"]}
    assert not by["covid"]["available"]
    assert "2021" in by["covid"]["unavailable_reason"]
    assert by["crypto2022"]["available"]
    path = by["crypto2022"]["path"]
    assert path[0][1] == pytest.approx(1.0)
    assert by["crypto2022"]["total_return"]["value"] == pytest.approx(path[-1][1] - 1)


def test_backtest_compares_strategies_without_look_ahead(
    client: TestClient, seeded: sessionmaker[Session]
) -> None:
    make_user(seeded, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    pid = _pid(client, h)
    url = f"/api/v1/portfolios/{pid}/backtest"
    v = client.post(url, headers=h, json={"rebalance": "monthly"}).json()
    assert v["available"], v
    keys = [s["key"] for s in v["strategies"]]
    assert keys[:2] == ["yours", "yours_hold"]
    assert {"equal", "min_var", "even_risk", "hrp"} <= set(keys)
    for s in v["strategies"]:
        assert s["curve"][0][1] <= 1.0  # starts at 1 less the first trading cost
        assert s["max_drawdown"]["value"] <= 0
        assert s["total_return"]["source"]["provider"] == "quantara-backtest"
    hold = next(s for s in v["strategies"] if s["key"] == "yours_hold")
    assert hold["turnover"] == pytest.approx(0.5)  # one purchase of 100%, reported one-way
