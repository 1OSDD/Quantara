"""Provider adapters (docs/MARKET_DATA_RESEARCH.md §2, §5).

Each adapter turns one provider's HTTP API into validated ``DailyBar`` lists with provenance.
Adapters never invent values: a bar that fails validation is dropped and reported, a missing
symbol is reported as missing, and a provider without credentials raises
``ProviderNotConfiguredError``. Secrets are read from ``Settings`` and only ever placed in request
headers; they are never logged.

Rate budgets are enforced by the caller through ``RequestGate`` (persistent in
``provider_request``), so restarts cannot reset a quota.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Protocol
from zoneinfo import ZoneInfo

import httpx
from pydantic import ValidationError

from quantara.core.config import Settings
from quantara.core.types import Freshness, PriceBasis
from quantara.data.contracts import Adjustment, DailyBar, Provenance

ET = ZoneInfo("America/New_York")
# Alpaca's free plan refuses SIP queries that reach into the latest 15 minutes (HTTP 403
# "subscription does not permit querying recent SIP data"; verified 2026-12-03).
SIP_RECENT_BLOCK = timedelta(minutes=16)


def alpaca_stock_end(end: date, now: datetime) -> str:
    """``end`` for a stock-bars request. A bare date means the whole ET day, which reaches into
    the blocked recent window until midnight ET, so every evening update would fail and settled
    closes would look out of date. Cap it at a timestamp just outside that window."""
    cap = now.astimezone(UTC) - SIP_RECENT_BLOCK
    if datetime.combine(end, time(23, 59, 59), ET) <= cap:
        return end.isoformat()
    return cap.strftime("%Y-%m-%dT%H:%M:%SZ")


ALPACA_DATA = "https://data.alpaca.markets"
TIINGO_BASE = "https://api.tiingo.com"
FRED_API = "https://api.stlouisfed.org/fred/series/observations"
FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
USER_AGENT = "Quantara/0.1 (academic decision-support system)"


class ProviderNotConfiguredError(RuntimeError):
    """The provider needs credentials that are not present in the server's .env."""


class BudgetExhaustedError(RuntimeError):
    """The persistent request budget for this provider is used up for now."""


class ProviderError(RuntimeError):
    def __init__(self, provider: str, status: int, message: str) -> None:
        super().__init__(f"{provider} HTTP {status}: {message}")
        self.provider = provider
        self.status = status


class RequestGate(Protocol):
    """Checks and records outbound requests against a provider's documented limits."""

    def acquire(self, provider: str, symbol: str | None) -> None: ...  # raises BudgetExhaustedError
    def record(self, provider: str, symbol: str | None, status: int) -> None: ...


class OpenGate:
    """A gate that allows everything (tests, one-off scripts)."""

    def acquire(self, provider: str, symbol: str | None) -> None:
        return None

    def record(self, provider: str, symbol: str | None, status: int) -> None:
        return None


@dataclass
class FetchedSeries:
    symbol: str
    provider: str
    basis: PriceBasis
    bars: list[DailyBar]
    rejected: int = 0
    notes: list[str] = field(default_factory=list)


@dataclass
class FetchResult:
    provenance: Provenance
    series: dict[str, FetchedSeries]
    missing: list[str] = field(default_factory=list)


def _bar(raw: dict[str, Any], session: date, keys: tuple[str, str, str, str, str]) -> DailyBar:
    o, h, lo, c, v = keys
    return DailyBar(
        session_date=session,
        open=float(raw[o]),
        high=float(raw[h]),
        low=float(raw[lo]),
        close=float(raw[c]),
        volume=float(raw.get(v) or 0.0),
    )


def _parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class AlpacaProvider:
    """Alpaca Market Data v2 (stocks/ETFs, needs keys) and v1beta3 crypto (keyless)."""

    provider_id = "alpaca"

    def __init__(self, settings: Settings, client: httpx.Client, gate: RequestGate) -> None:
        self._key = settings.alpaca_api_key_id.get_secret_value()
        self._secret = settings.alpaca_api_secret_key.get_secret_value()
        self._client = client
        self._gate = gate

    @property
    def stocks_configured(self) -> bool:
        return bool(self._key and self._secret)

    def _get(self, path: str, params: dict[str, Any], *, auth: bool) -> dict[str, Any]:
        self._gate.acquire(self.provider_id, None)
        headers = {"User-Agent": USER_AGENT}
        if auth:
            headers["APCA-API-KEY-ID"] = self._key
            headers["APCA-API-SECRET-KEY"] = self._secret
        r = self._client.get(ALPACA_DATA + path, params=params, headers=headers)
        self._gate.record(self.provider_id, None, r.status_code)
        if r.status_code != httpx.codes.OK:
            raise ProviderError(self.provider_id, r.status_code, r.text[:200])
        body: dict[str, Any] = r.json()
        return body

    def _paged_bars(
        self, path: str, params: dict[str, Any], *, auth: bool
    ) -> dict[str, list[dict[str, Any]]]:
        out: dict[str, list[dict[str, Any]]] = {}
        token: str | None = None
        while True:
            body = self._get(
                path, {**params, **({"page_token": token} if token else {})}, auth=auth
            )
            for sym, bars in (body.get("bars") or {}).items():
                out.setdefault(sym, []).extend(bars)
            token = body.get("next_page_token")
            if not token:
                return out

    def daily_bars(
        self,
        symbols: Sequence[str],
        start: date,
        end: date,
        *,
        crypto: bool,
        total_return: bool = False,
        now: datetime | None = None,
    ) -> FetchResult:
        """Daily bars. Stocks use ``adjustment=all`` (splits and cash dividends, total return)
        when ``total_return`` is set: accepted by the ADR-032 reconciliation against Tiingo.
        Otherwise ``adjustment=split`` (price return). Crypto bars are raw, which equals total
        return because spot crypto has no splits or distributions."""
        if crypto:
            path, auth, basis, adj = (
                "/v1beta3/crypto/us/bars",
                False,
                PriceBasis.SPLIT_DIVIDEND,
                None,
            )
            params: dict[str, Any] = {}
        else:
            if not self.stocks_configured:
                msg = "Alpaca stock data needs ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY."
                raise ProviderNotConfiguredError(msg)
            path, auth = "/v2/stocks/bars", True
            if total_return:
                basis, adj = PriceBasis.SPLIT_DIVIDEND, Adjustment.SPLIT_DIVIDEND
                params = {"adjustment": "all", "feed": "sip"}
            else:
                basis, adj = PriceBasis.SPLIT_ONLY, Adjustment.SPLIT
                params = {"adjustment": "split", "feed": "sip"}
        params |= {
            "symbols": ",".join(symbols),
            "timeframe": "1Day",
            "start": start.isoformat(),
            "end": end.isoformat() if crypto else alpaca_stock_end(end, now or datetime.now(UTC)),
            "limit": 10000,
        }
        raw = self._paged_bars(path, params, auth=auth)
        series: dict[str, FetchedSeries] = {}
        for sym in symbols:
            fs = FetchedSeries(sym, self.provider_id, basis, [])
            for b in raw.get(sym, []):
                ts = _parse_ts(b["t"])
                session = ts.astimezone(UTC).date() if crypto else ts.astimezone(ET).date()
                try:
                    fs.bars.append(_bar(b, session, ("o", "h", "l", "c", "v")))
                except (ValidationError, KeyError, TypeError, ValueError):
                    fs.rejected += 1
            series[sym] = fs
        missing = [s for s in symbols if not series[s].bars]
        prov = Provenance(
            provider_id=self.provider_id,
            endpoint=path,
            fetched_at=datetime.now(UTC),
            as_of=end,
            adjustment=adj or Adjustment.RAW,
            licence_tag="alpaca-market-data",
            freshness=Freshness.END_OF_DAY,
        )
        return FetchResult(prov, series, missing)


class TiingoProvider:
    """Tiingo end-of-day prices; adjusted (split and dividend, CRSP method) closes."""

    provider_id = "tiingo"

    def __init__(self, settings: Settings, client: httpx.Client, gate: RequestGate) -> None:
        self._token = settings.tiingo_api_token.get_secret_value()
        self._client = client
        self._gate = gate

    @property
    def configured(self) -> bool:
        return bool(self._token)

    @staticmethod
    def ticker(symbol: str) -> str:
        return symbol.replace(".", "-").replace("/", "")

    def daily_bars(self, symbol: str, start: date, end: date) -> FetchResult:
        if not self.configured:
            raise ProviderNotConfiguredError("Tiingo needs TIINGO_API_TOKEN.")
        self._gate.acquire(self.provider_id, symbol)
        path = f"/tiingo/daily/{self.ticker(symbol)}/prices"
        r = self._client.get(
            TIINGO_BASE + path,
            params={"startDate": start.isoformat(), "endDate": end.isoformat(), "format": "json"},
            headers={"Authorization": f"Token {self._token}", "User-Agent": USER_AGENT},
        )
        self._gate.record(self.provider_id, symbol, r.status_code)
        fs = FetchedSeries(symbol, self.provider_id, PriceBasis.SPLIT_DIVIDEND, [])
        if r.status_code == httpx.codes.NOT_FOUND:
            missing = [symbol]
        elif r.status_code != httpx.codes.OK:
            raise ProviderError(self.provider_id, r.status_code, r.text[:200])
        else:
            for row in r.json():
                try:
                    session = _parse_ts(row["date"]).date()
                    fs.bars.append(
                        _bar(
                            row, session, ("adjOpen", "adjHigh", "adjLow", "adjClose", "adjVolume")
                        )
                    )
                except (ValidationError, KeyError, TypeError, ValueError):
                    fs.rejected += 1
            missing = [] if fs.bars else [symbol]
        prov = Provenance(
            provider_id=self.provider_id,
            endpoint=path,
            fetched_at=datetime.now(UTC),
            as_of=end,
            adjustment=Adjustment.SPLIT_DIVIDEND,
            licence_tag="tiingo-internal-use",
            freshness=Freshness.END_OF_DAY,
        )
        return FetchResult(prov, {symbol: fs}, missing)


@dataclass
class RateSeries:
    series_id: str
    provider: str
    observations: list[tuple[date, float]]
    missing_values: int


class FredProvider:
    """FRED observations: the keyed API when FRED_API_KEY is present, otherwise the public
    ``fredgraph.csv`` download (verified keyless in the P0 spike)."""

    provider_id = "fred"

    def __init__(self, settings: Settings, client: httpx.Client, gate: RequestGate) -> None:
        self._key = settings.fred_api_key.get_secret_value()
        self._client = client
        self._gate = gate

    def observations(self, series_id: str, start: date) -> RateSeries:
        self._gate.acquire(self.provider_id, series_id)
        if self._key:
            r = self._client.get(
                FRED_API,
                params={
                    "series_id": series_id,
                    "api_key": self._key,
                    "file_type": "json",
                    "observation_start": start.isoformat(),
                },
                headers={"User-Agent": USER_AGENT},
            )
            rows = (
                [(o["date"], o["value"]) for o in r.json().get("observations", [])]
                if (r.status_code == httpx.codes.OK)
                else []
            )
        else:
            r = self._client.get(
                FRED_CSV,
                params={"id": series_id, "cosd": start.isoformat()},
                headers={"User-Agent": USER_AGENT},
            )
            rows = []
            if r.status_code == httpx.codes.OK:
                reader = csv.reader(io.StringIO(r.text))
                next(reader, None)
                rows = [(row[0], row[1]) for row in reader if len(row) == 2]
        self._gate.record(self.provider_id, series_id, r.status_code)
        if r.status_code != httpx.codes.OK:
            raise ProviderError(self.provider_id, r.status_code, r.text[:200])
        obs: list[tuple[date, float]] = []
        missing = 0
        for d, v in rows:
            if v in {".", ""}:
                missing += 1  # FRED publishes "." for holidays: skipped, never filled
                continue
            day = date.fromisoformat(d)
            if day >= start:
                obs.append((day, float(v)))
        return RateSeries(series_id, self.provider_id, obs, missing)


def make_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(30.0), follow_redirects=True)


BarsFetcher = Callable[[Sequence[str], date, date], FetchResult]
