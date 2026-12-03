"""Data platform: ingestion routing, validation, basis replacement, budgets, Explorer API.

Provider HTTP is replaced by ``httpx.MockTransport`` serving synthetic *test fixtures*; these
numbers exist only to check the pipeline and are never shown as market data.
"""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, timedelta

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from quantara.analytics import metrics as am
from quantara.core.config import Settings
from quantara.data.ingestion import run_ingestion
from quantara.data.models import IngestionRun, PriceBarDaily, ProviderRequest
from quantara.universe.catalog import sync_catalog
from tests.conftest import make_test_settings
from tests.helpers import login, make_user

pytestmark = pytest.mark.db

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=UTC)  # Monday; last settled session Fri 2026-11-27
CRYPTO_END = date(2026, 11, 29)


def _crypto_bars(n: int = 400) -> list[dict[str, object]]:
    out = []
    for i in range(n):
        d = CRYPTO_END - timedelta(days=n - 1 - i)
        c = 100 * 1.001**i * (1 + 0.02 * math.sin(i))
        o = 100 * 1.001 ** max(i - 1, 0) * (1 + 0.02 * math.sin(max(i - 1, 0)))
        out.append(
            {
                "t": f"{d.isoformat()}T00:00:00Z",
                "o": o,
                "h": max(o, c) * 1.01,
                "l": min(o, c) * 0.99,
                "c": c,
                "v": 10.0,
            }
        )
    return out


SPY_ROWS = [  # includes a Saturday (dropped) and a +60 % jump (flagged, kept)
    ("2026-11-20", 500.0),
    ("2026-11-21", 501.0),
    ("2026-11-23", 502.0),
    ("2026-11-24", 803.2),
    ("2026-11-25", 804.0),
    ("2026-11-27", 805.0),
]


def handler(request: httpx.Request) -> httpx.Response:
    url = request.url
    if url.host == "data.alpaca.markets" and url.path.endswith("/crypto/us/bars"):
        syms = url.params["symbols"].split(",")
        bars = {s: _crypto_bars() for s in syms if s == "BTC/USD"}
        return httpx.Response(200, json={"bars": bars, "next_page_token": None})
    if url.host == "api.tiingo.com":
        sym = url.path.split("/")[3]
        if sym != "SPY":
            return httpx.Response(404, json={"detail": "not found"})
        rows = [
            {
                "date": f"{d}T00:00:00.000Z",
                "adjOpen": c,
                "adjHigh": c * 1.01,
                "adjLow": c * 0.99,
                "adjClose": c,
                "adjVolume": 1e6,
            }
            for d, c in SPY_ROWS
        ]
        return httpx.Response(200, json=rows)
    if url.host == "fred.stlouisfed.org":
        return httpx.Response(200, text="observation_date,DGS3MO\n2026-11-25,4.10\n2026-11-26,.\n")
    return httpx.Response(500, text="unexpected request in test")


def _http() -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def catalog(session_factory: sessionmaker[Session]) -> sessionmaker[Session]:
    with session_factory() as db:
        sync_catalog(db)
        db.commit()
    return session_factory


def _ingest(factory: sessionmaker[Session], settings: Settings, **kw: object) -> object:
    return run_ingestion(factory, settings, trigger="test", now=NOW, client=_http(), **kw)  # type: ignore[arg-type]


def test_without_credentials_only_keyless_sources_load(catalog: sessionmaker[Session]) -> None:
    s = _ingest(catalog, make_test_settings(), symbols=["BTC/USD", "ETH/USD", "SPY"])
    assert s.status == "partial"  # type: ignore[attr-defined]
    assert s.updated == {"BTC/USD": 400}  # type: ignore[attr-defined]
    assert s.unavailable["SPY"] == "needs Tiingo or Alpaca credentials"  # type: ignore[attr-defined]
    assert s.unavailable["ETH/USD"] == "provider returned no bars"  # type: ignore[attr-defined]
    # FRED "." holiday values are skipped, never filled; the 2- and 10-year yields load too.
    assert s.rates == {"DGS3MO": 1, "DGS2": 1, "DGS10": 1}  # type: ignore[attr-defined]
    with catalog() as db:
        bases = set(db.scalars(select(PriceBarDaily.adj_basis)))
        run = db.scalars(select(IngestionRun)).one()
    assert bases == {"split_dividend"}
    assert run.status == "partial"
    assert run.rows_written == 403


def test_tiingo_route_validates_and_labels_total_return(catalog: sessionmaker[Session]) -> None:
    settings = make_test_settings(TIINGO_API_TOKEN="test-token-not-real")
    s = _ingest(catalog, settings, symbols=["SPY"])
    assert s.updated == {"SPY": 5}  # Saturday 2026-11-21 dropped  # type: ignore[attr-defined]
    assert s.flagged == {"SPY": 1}  # type: ignore[attr-defined]
    with catalog() as db:
        rows = db.scalars(select(PriceBarDaily).order_by(PriceBarDaily.session_date)).all()
    assert [r.session_date.isoformat() for r in rows] == [
        "2026-11-20",
        "2026-11-23",
        "2026-11-24",
        "2026-11-25",
        "2026-11-27",
    ]
    assert {r.adj_basis for r in rows} == {"split_dividend"}
    assert [r.quality for r in rows] == ["ok", "ok", "suspect", "ok", "ok"]
    assert rows[2].close == 803.2  # flagged values are never altered


def test_basis_change_replaces_whole_series(catalog: sessionmaker[Session]) -> None:
    with catalog() as db:
        db.add(
            PriceBarDaily(
                symbol="SPY",
                session_date=date(2026, 11, 26 - 8),
                open=1,
                high=1,
                low=1,
                close=1,
                volume=0,
                adj_basis="split_only",
                provider="alpaca",
                ingested_at=NOW,
            )
        )
        db.commit()
    _ingest(catalog, make_test_settings(TIINGO_API_TOKEN="test-token-not-real"), symbols=["SPY"])
    with catalog() as db:
        bases = set(db.scalars(select(PriceBarDaily.adj_basis)))
        n = len(db.scalars(select(PriceBarDaily)).all())
    assert bases == {"split_dividend"}
    assert n == 5


def test_persistent_budget_defers_instead_of_exceeding(catalog: sessionmaker[Session]) -> None:
    with catalog() as db:
        for i in range(45):
            db.add(
                ProviderRequest(
                    provider="tiingo",
                    ts=datetime.now(UTC) - timedelta(minutes=i),
                    symbol="X",
                    status=200,
                )
            )
        db.commit()
    s = _ingest(
        catalog, make_test_settings(TIINGO_API_TOKEN="test-token-not-real"), symbols=["SPY"]
    )
    assert s.deferred == ["SPY"]  # type: ignore[attr-defined]
    assert s.status == "partial"  # type: ignore[attr-defined]


def test_rerun_is_incremental(catalog: sessionmaker[Session]) -> None:
    settings = make_test_settings()
    _ingest(catalog, settings, symbols=["BTC/USD"])
    s = _ingest(catalog, settings, symbols=["BTC/USD"])
    assert s.up_to_date == ["BTC/USD"]  # type: ignore[attr-defined]
    assert s.rows_written == 0  # type: ignore[attr-defined]


def test_explorer_api_metrics_match_engine(
    client: TestClient, catalog: sessionmaker[Session]
) -> None:
    _ingest(catalog, make_test_settings(), symbols=["BTC/USD"])
    make_user(catalog, "inv@example.test", "investor")
    login(client, "inv@example.test")

    listing = client.get("/api/v1/instruments", params={"q": "bitcoin"}).json()
    assert [i["symbol"] for i in listing] == ["BTC/USD", "IBIT"]  # name search: the ETF too
    closes = np.array([b["c"] for b in _crypto_bars()])
    btc = listing[0]
    assert btc["last_close"]["value"] == pytest.approx(closes[-1])
    assert btc["last_close"]["source"]["provider"] == "alpaca"
    assert btc["change_1d"]["value"] == pytest.approx(closes[-1] / closes[-2] - 1)

    detail = client.get("/api/v1/instrument", params={"symbol": "BTC/USD"}).json()
    one_year = closes[-366:]  # close on 2025-11-29 (start) .. 2026-11-29
    assert detail["return_1y"]["value"] == pytest.approx(one_year[-1] / one_year[0] - 1)
    assert detail["volatility_1y"]["value"] == pytest.approx(
        am.volatility(am.simple_returns(one_year), 365)
    )
    assert detail["volatility_1y"]["source"]["basis"] == "split_dividend"
    assert detail["risk"]["policy"].startswith("market_labels@")
    perf = {p["period"]: p["metric"] for p in detail["performance"]}
    assert perf["3Y"]["freshness"] == "UNAVAILABLE"  # 400 days of history only
    assert perf["3Y"]["unavailable_reason"] == "Not enough price history yet."
    assert detail["beta_1y"]["freshness"] == "UNAVAILABLE"  # SPY not loaded: no proxy beta

    spy = client.get("/api/v1/instrument", params={"symbol": "SPY"}).json()
    assert spy["has_data"] is False
    assert spy["last_close"]["value"] is None

    hist = client.get("/api/v1/instrument/history", params={"symbol": "BTC/USD", "range": "1M"})
    points = hist.json()["points"]
    assert points[-1]["date"] == "2026-11-29"
    assert 28 <= len(points) <= 32


def test_watchlist_is_per_user(client: TestClient, catalog: sessionmaker[Session]) -> None:
    make_user(catalog, "a@example.test", "investor")
    make_user(catalog, "b@example.test", "investor")
    h = login(client, "a@example.test")
    assert client.post("/api/v1/watchlist", json={"symbol": "QQQ"}, headers=h).status_code == 204
    assert client.post("/api/v1/watchlist", json={"symbol": "NOPE"}, headers=h).status_code == 404
    mine = client.get("/api/v1/instruments", params={"watchlist": True}).json()
    assert [i["symbol"] for i in mine] == ["QQQ"]
    login(client, "b@example.test")
    assert client.get("/api/v1/instruments", params={"watchlist": True}).json() == []


def test_admin_ingestion_endpoints_need_admin(
    client: TestClient, catalog: sessionmaker[Session]
) -> None:
    make_user(catalog, "inv@example.test", "investor")
    h = login(client, "inv@example.test")
    assert client.get("/api/v1/admin/ingestion-runs").status_code == 403
    assert client.post("/api/v1/admin/ingest", headers=h).status_code == 403
    assert json.loads(client.get("/api/v1/instrument", params={"symbol": "ZZZ"}).text)["code"] == (
        "NOT_FOUND"
    )


def test_crypto_beta_uses_the_benchmark_calendar(
    client: TestClient, catalog: sessionmaker[Session]
) -> None:
    """A 24/7 asset overlaps the benchmark only on trading days (~250 a year). The overlap is
    judged against the benchmark's own sessions, so crypto beta is available (found with real
    data: it was always 'not enough history' because 365 or 252 overlapping days can't exist)."""
    _ingest(catalog, make_test_settings(), symbols=["BTC/USD"])
    bars = _crypto_bars()
    # Weekdays minus about one "holiday" in 24, like a real exchange year (~250 sessions).
    sessions = {
        str(b["t"])[:10]
        for i, b in enumerate(bars)
        if date.fromisoformat(str(b["t"])[:10]).weekday() < 5 and i % 24 != 7
    }
    with catalog() as db:
        for b in bars:
            d = date.fromisoformat(str(b["t"])[:10])
            if d.isoformat() in sessions:
                c = 50 * (float(b["c"]) / 100) ** 0.5  # correlated with BTC by construction
                db.add(
                    PriceBarDaily(
                        symbol="SPY",
                        session_date=d,
                        open=c,
                        high=c,
                        low=c,
                        close=c,
                        volume=0,
                        adj_basis="split_dividend",
                        provider="tiingo",
                        ingested_at=NOW,
                    )
                )
        db.commit()
    make_user(catalog, "beta@example.test", "investor")
    login(client, "beta@example.test")
    detail = client.get("/api/v1/instrument", params={"symbol": "BTC/USD"}).json()
    year = bars[-366:]
    btc = {str(b["t"])[:10]: float(b["c"]) for b in year}
    days = [d for d in btc if d in sessions]
    assert len(days) < 252  # the old fixed threshold could never be met
    joined = np.array([[btc[d], 50 * (btc[d] / 100) ** 0.5] for d in days])
    rets = am.simple_returns(joined)
    assert detail["beta_1y"]["freshness"] != "UNAVAILABLE"
    assert detail["beta_1y"]["value"] == pytest.approx(am.beta(rets[:, 0], rets[:, 1]))


# --- ADR-032: Alpaca total-return route and the overlap chain --------------------------------


def _stock_bar(d: str, c: float) -> dict[str, object]:
    return {"t": f"{d}T05:00:00Z", "o": c, "h": c * 1.01, "l": c * 0.99, "c": c, "v": 1e6}


def test_chain_at_overlap_preserves_every_provider_return() -> None:
    from quantara.data.contracts import DailyBar
    from quantara.data.ingestion import chain_at_overlap

    def bar(day: int, c: float) -> DailyBar:
        return DailyBar(
            session_date=date(2026, 11, day), open=c, high=c, low=c, close=c, volume=1.0
        )

    # The provider re-anchored after a 2% distribution: its overlap close is 2% below ours.
    fetched = [bar(24, 98.0), bar(25, 99.0), bar(27, 97.02)]
    out = chain_at_overlap(fetched, date(2026, 11, 24), 100.0)
    assert out is not None
    assert [b.session_date.day for b in out] == [25, 27]
    assert out[0].close / 100.0 - 1 == pytest.approx(99.0 / 98.0 - 1)
    assert out[1].close / out[0].close - 1 == pytest.approx(97.02 / 99.0 - 1)
    assert chain_at_overlap(fetched[1:], date(2026, 11, 24), 100.0) is None  # never guessed


def test_alpaca_total_return_route_and_chained_update(catalog: sessionmaker[Session]) -> None:
    seen: list[httpx.URL] = []
    state = {"anchor": 1.0}

    def alpaca(request: httpx.Request) -> httpx.Response:
        url = request.url
        if url.host == "data.alpaca.markets" and url.path == "/v2/stocks/bars":
            seen.append(url)
            days = [
                ("2026-11-23", 100.0),
                ("2026-11-24", 101.0),
                ("2026-11-25", 102.0),
                ("2026-11-27", 103.0),
            ]
            start, end = url.params["start"], url.params["end"]
            k = state["anchor"]
            bars = [_stock_bar(d, c * k) for d, c in days if start <= d <= end]
            return httpx.Response(200, json={"bars": {"KO": bars}, "next_page_token": None})
        return handler(request)

    settings = make_test_settings(
        ALPACA_API_KEY_ID="test-id-not-real",
        ALPACA_API_SECRET_KEY="test-secret-not-real",
        TIINGO_API_TOKEN="test-token-not-real",
    )
    client = httpx.Client(transport=httpx.MockTransport(alpaca))
    early = datetime(2026, 11, 25, 15, 0, tzinfo=UTC)  # 10:00 ET: last settled session Nov 24
    s = run_ingestion(catalog, settings, trigger="test", now=early, client=client, symbols=["KO"])
    assert s.updated == {"KO": 2}
    assert seen[0].params["adjustment"] == "all"  # total return, not split-only
    assert seen[0].params["start"] == "2021-01-04"  # ADR-032: no Alpaca bars before 2021
    with catalog() as db:
        rows = db.scalars(select(PriceBarDaily).where(PriceBarDaily.symbol == "KO")).all()
    assert {(r.provider, r.adj_basis) for r in rows} == {("alpaca", "split_dividend")}

    # A distribution re-anchors the provider's history by 3%; the update still continues the
    # stored series with the provider's own returns.
    state["anchor"] = 0.97
    s = run_ingestion(catalog, settings, trigger="test", now=NOW, client=client, symbols=["KO"])
    assert seen[-1].params["start"] == "2026-11-24"  # the overlap day is fetched again
    assert s.updated == {"KO": 2}
    with catalog() as db:
        closes = {
            r.session_date.isoformat(): r.close
            for r in db.scalars(select(PriceBarDaily).where(PriceBarDaily.symbol == "KO"))
        }
    assert closes["2026-11-24"] == pytest.approx(101.0)  # stored history untouched
    assert closes["2026-11-25"] == pytest.approx(102.0)
    assert closes["2026-11-27"] == pytest.approx(103.0)


def test_alpaca_stock_end_stays_outside_the_blocked_recent_window() -> None:
    from quantara.data.providers import alpaca_stock_end

    # 19:53 ET on Dec 2: the Dec 2 close is settled, but a bare "2026-12-02" covers the whole
    # day and Alpaca's free plan answers 403 (recent SIP data). A timestamp 16 minutes back works.
    evening = datetime(2026, 12, 3, 0, 53, tzinfo=UTC)
    assert alpaca_stock_end(date(2026, 12, 2), evening) == "2026-12-03T00:37:00Z"
    # Once the whole day is older than the window, the plain date is used.
    assert alpaca_stock_end(date(2026, 12, 1), evening) == "2026-12-01"
    morning = datetime(2026, 12, 3, 14, 0, tzinfo=UTC)
    assert alpaca_stock_end(date(2026, 12, 2), morning) == "2026-12-02"
