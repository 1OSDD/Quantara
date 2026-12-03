"""Market list (categories, sort, search, pages) and the market overview (ADR-032 universe)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from quantara.data.models import PriceBarDaily, RateObservation
from quantara.universe.catalog import sync_catalog
from quantara.universe.reference import sp500
from tests.helpers import login, make_user

NOW = datetime.now(UTC)


@pytest.fixture
def catalog(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    with session_factory() as db:
        sync_catalog(db)
        db.commit()
    return session_factory


def _sessions(n: int) -> list[date]:
    out: list[date] = []
    d = NOW.date() - timedelta(days=1)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def _seed(factory: sessionmaker[Session], closes: dict[str, list[float]], volume: float) -> None:
    with factory() as db:
        for sym, path in closes.items():
            for d, c in zip(_sessions(len(path)), path, strict=True):
                db.add(
                    PriceBarDaily(
                        symbol=sym,
                        session_date=d,
                        open=c,
                        high=c,
                        low=c,
                        close=c,
                        volume=volume,
                        adj_basis="split_dividend",
                        provider="alpaca",
                        ingested_at=NOW,
                    )
                )
        db.commit()


def test_catalogue_holds_the_sp500_with_reference_sectors(catalog: sessionmaker[Session]) -> None:
    ref = sp500()
    assert len(ref.companies) >= 500
    assert ref.companies["AAPL"].sector == "Information Technology"
    assert ref.companies["LLY"].name == "Eli Lilly"  # display name normalised, never invented
    weights = sorted(c.index_weight for c in ref.companies.values())
    assert 0.99 < sum(weights) <= 1.0
    with catalog() as db:
        assert sync_catalog(db) >= 540


def test_market_page_filters_sorts_and_searches(
    client: TestClient, catalog: sessionmaker[Session]
) -> None:
    _seed(catalog, {"AAPL": [100.0, 101.0], "KO": [60.0, 59.0], "SPY": [500.0, 505.0]}, 1e6)
    make_user(catalog, "m@example.test", "investor")
    login(client, "m@example.test")

    page = client.get("/api/v1/market/instruments", params={"category": "stocks", "limit": 5})
    body = page.json()
    assert page.status_code == 200
    assert body["total"] >= 500
    assert len(body["items"]) == 5
    assert [i["symbol"] for i in body["items"][:3]] == ["AAPL", "MSFT", "NVDA"]  # index weight
    assert all(i["type"] == "EQUITY" for i in body["items"])
    assert "Information Technology" in body["sectors"]

    tech = client.get(
        "/api/v1/market/instruments",
        params={"category": "stocks", "sector": "Energy", "limit": 100},
    ).json()
    assert tech["items"]
    assert {i["sector"] for i in tech["items"]} == {"Energy"}

    movers = client.get(
        "/api/v1/market/instruments",
        params={"category": "stocks", "sort": "change_1d", "limit": 2},
    ).json()["items"]
    assert [m["symbol"] for m in movers] == ["AAPL", "KO"]  # only priced stocks carry a change
    assert movers[0]["change_1d"]["value"] == pytest.approx(0.01)
    assert movers[0]["spark"] == [100.0, 101.0]

    hit = client.get("/api/v1/market/instruments", params={"category": "all", "q": "apple"})
    assert hit.json()["items"][0]["symbol"] == "AAPL"  # name before anything containing it
    bonds = client.get("/api/v1/market/instruments", params={"category": "bonds"}).json()
    assert bonds["items"]
    assert all(i["asset_class"] == "bond" for i in bonds["items"])


def test_overview_labels_proxies_and_uses_only_current_closes(
    client: TestClient, catalog: sessionmaker[Session]
) -> None:
    _seed(catalog, {"SPY": [500.0, 510.0], "AAPL": [100.0, 103.0], "KO": [60.0, 57.0]}, 2e6)
    with catalog() as db:
        for i, d in enumerate(_sessions(2)):
            db.add(
                RateObservation(
                    series_id="DGS10",
                    obs_date=d,
                    value_pct=4.0 + 0.05 * i,
                    provider="fred",
                    ingested_at=NOW,
                )
            )
        db.commit()
    make_user(catalog, "o@example.test", "investor")
    login(client, "o@example.test")
    ov = client.get("/api/v1/market/overview").json()
    tiles = {t["key"]: t for t in ov["indicators"]}
    assert tiles["sp500"]["via"].startswith("SPY, an ETF")  # never presented as the index level
    assert tiles["sp500"]["value"]["value"] == pytest.approx(510.0)
    assert tiles["sp500"]["change"]["value"] == pytest.approx(0.02)
    assert tiles["nasdaq100"]["value"]["freshness"] == "UNAVAILABLE"  # no data: no number
    assert tiles["ust10y"]["value"]["value"] == pytest.approx(0.0405)
    assert tiles["ust10y"]["change"] == {**tiles["ust10y"]["change"], "value": 5.0, "unit": "bps"}
    assert tiles["ust2y"]["value"]["freshness"] == "UNAVAILABLE"
    assert [g["symbol"] for g in ov["gainers"]] == ["AAPL"]
    assert [x["symbol"] for x in ov["losers"]] == ["KO"]
    assert ov["largest"][0]["symbol"] == "AAPL"
    assert ov["largest"][0]["index_weight"]["source"]["provider"].startswith("State Street")
    assert any("not the index level" in n for n in ov["notes"])


def test_coverage_counts_priced_instruments_per_category(
    client: TestClient, catalog: sessionmaker[Session]
) -> None:
    _seed(catalog, {"SPY": [500.0, 510.0], "AAPL": [100.0, 103.0]}, 1e6)
    make_user(catalog, "c@example.test", "investor")
    login(client, "c@example.test")
    cov = client.get("/api/v1/data-sources/coverage").json()
    rows = {r["category"]: r for r in cov["rows"]}
    assert rows["stocks"]["priced"] == 1  # AAPL only; nothing is counted without a stored close
    assert rows["stocks"]["total"] >= 500
    assert rows["etfs"]["priced"] == 1  # SPY
    assert rows["all"]["priced"] == 2
    assert sum(rows["all"]["freshness"].values()) == rows["all"]["total"]
    assert cov["latest_session"] == _sessions(1)[0].isoformat()
    assert cov["runs"] == []
