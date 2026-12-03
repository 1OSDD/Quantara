"""P0 verification spikes that need no credentials (docs/MARKET_DATA_RESEARCH.md §10).

Run from the repository root:

    uv run --project backend python experiments/spikes/public_spikes.py

Each check fetches a public endpoint with a generic User-Agent (no personal data), stores the raw
response under experiments/spikes/raw/ (gitignored: provider data may carry licence terms) and
prints a JSON summary of *observed* facts. Nothing here is used by the application.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import exchange_calendars as xcals
import httpx
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "experiments" / "spikes" / "raw"
# Generic identification only (SEC fair-access policy asks for a declared agent and contact);
# the contact is a reserved example domain, never the user's personal address.
UA = "Quantara-academic-spike/0.1 (contact: spike@example.com)"


def fetch(client: httpx.Client, name: str, url: str, **kw: Any) -> httpx.Response:
    r = client.get(url, **kw)
    (RAW / name).write_bytes(r.content)
    return r


def sec(client: httpx.Client) -> dict[str, Any]:
    r = fetch(
        client, "sec_submissions_AAPL.json", "https://data.sec.gov/submissions/CIK0000320193.json"
    )
    body = r.json() if r.status_code == 200 else {}
    t = fetch(
        client,
        "sec_company_tickers_exchange.json",
        "https://www.sec.gov/files/company_tickers_exchange.json",
    )
    tickers = t.json() if t.status_code == 200 else {}
    exchanges: dict[str, int] = {}
    for row in tickers.get("data", []):
        exchanges[str(row[3])] = exchanges.get(str(row[3]), 0) + 1
    return {
        "submissions_status": r.status_code,
        "has_sic": "sic" in body,
        "has_sicDescription": "sicDescription" in body,
        "sample": {"sic": body.get("sic"), "sicDescription": body.get("sicDescription")},
        "tickers_exchange_status": t.status_code,
        "tickers_fields": tickers.get("fields"),
        "tickers_rows": len(tickers.get("data", [])),
        "exchanges": dict(sorted(exchanges.items(), key=lambda kv: -kv[1])),
    }


def fred(client: httpx.Client) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for series in ("SP500", "NASDAQ100", "DJIA", "DGS3MO"):
        r = fetch(
            client,
            f"fred_{series}.csv",
            f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}",
        )
        rows = list(csv.reader(io.StringIO(r.text)))
        data = [row for row in rows[1:] if len(row) == 2]
        valid = [row for row in data if row[1] not in {".", ""}]
        out[series] = {
            "status": r.status_code,
            "header": rows[0] if rows else None,
            "first": data[0][0] if data else None,
            "last": data[-1][0] if data else None,
            "observations": len(data),
            "missing": len(data) - len(valid),
        }
        page = fetch(
            client, f"fred_{series}_page.html", f"https://fred.stlouisfed.org/series/{series}"
        )
        text = page.text
        idx = text.find("Copyright")
        out[series]["copyright_notice_present"] = idx >= 0
        if idx >= 0:
            snippet = text[idx : idx + 400]
            out[series]["copyright_snippet"] = " ".join(snippet.replace("<", " <").split())[:300]
    return out


def openrouter(client: httpx.Client) -> dict[str, Any]:
    r = fetch(client, "openrouter_models.json", "https://openrouter.ai/api/v1/models")
    models = r.json().get("data", []) if r.status_code == 200 else []
    params = [set(m.get("supported_parameters") or []) for m in models]
    both = [m for m, p in zip(models, params, strict=True) if {"tools", "structured_outputs"} <= p]
    free = [m for m in models if str(m.get("id", "")).endswith(":free")]
    return {
        "status": r.status_code,
        "models": len(models),
        "with_tools": sum("tools" in p for p in params),
        "with_structured_outputs": sum("structured_outputs" in p for p in params),
        "with_tools_and_structured_outputs": len(both),
        "free_models": len(free),
        "free_with_tools_and_structured": sum(
            1
            for m in free
            if {"tools", "structured_outputs"} <= set(m.get("supported_parameters") or [])
        ),
        "pricing_fields": sorted({k for m in models for k in (m.get("pricing") or {})}),
        "model_fields": sorted({k for m in models for k in m}),
    }


def alpaca_crypto(client: httpx.Client) -> dict[str, Any]:
    url = "https://data.alpaca.markets/v1beta3/crypto/us/bars"
    params = {"symbols": "BTC/USD,ETH/USD", "timeframe": "1Day", "start": "2010-01-01", "limit": 5}
    r = fetch(client, "alpaca_crypto_bars_head.json", url, params=params)
    body = r.json() if r.status_code == 200 else {"error": r.text[:200]}
    first = {s: (bars[0]["t"] if bars else None) for s, bars in (body.get("bars") or {}).items()}
    latest = fetch(
        client,
        "alpaca_crypto_latest.json",
        "https://data.alpaca.markets/v1beta3/crypto/us/latest/bars",
        params={"symbols": "BTC/USD"},
    )
    return {
        "keyless_status": r.status_code,
        "earliest_daily_bar": first,
        "latest_status": latest.status_code,
        "latest_bar_time": (latest.json().get("bars", {}).get("BTC/USD") or {}).get("t")
        if latest.status_code == 200
        else None,
        "stocks_keyless_status": fetch(
            client,
            "alpaca_stocks_keyless.json",
            "https://data.alpaca.markets/v2/stocks/bars",
            params={"symbols": "AAPL", "timeframe": "1Day", "start": "2024-01-02", "limit": 1},
        ).status_code,
    }


def coingecko(client: httpx.Client) -> dict[str, Any]:
    r = fetch(client, "coingecko_ping.json", "https://api.coingecko.com/api/v3/ping")
    return {"keyless_ping_status": r.status_code, "body": r.text[:120]}


def ishares(client: httpx.Client) -> dict[str, Any]:
    url = "https://www.ishares.com/us/products/239726/ishares-core-s-p-500-etf/latest-holdings.csv"
    r = fetch(client, "ishares_IVV_holdings.csv", url)
    lines = r.text.splitlines()
    header_idx = next((i for i, ln in enumerate(lines) if ln.startswith("Ticker,")), None)
    if header_idx is None:
        ctype = r.headers.get("content-type")
        return {"status": r.status_code, "content_type": ctype, "header": None}
    reader = csv.reader(lines[header_idx:])
    header = next(reader)
    rows: list[list[str]] = []
    trailer: list[str] = []
    for row in reader:
        if len(row) == len(header):
            rows.append(row)
        elif any(cell.strip() for cell in row):
            trailer.append(" ".join(row).strip())
    sector_i = header.index("Sector") if "Sector" in header else None
    class_i = header.index("Asset Class") if "Asset Class" in header else None
    equities = [r_ for r_ in rows if class_i is not None and r_[class_i] == "Equity"]
    sectors: dict[str, int] = {}
    for row in equities:
        if sector_i is not None:
            sectors[row[sector_i]] = sectors.get(row[sector_i], 0) + 1
    return {
        "status": r.status_code,
        "preamble": lines[:header_idx],
        "header": header,
        "rows": len(rows),
        "equity_rows": len(equities),
        "sectors": dict(sorted(sectors.items(), key=lambda kv: -kv[1])),
        "trailer_excerpt": [t[:240] for t in trailer[:4]],
    }


# NYSE published holidays and early closes for 2026-2028, transcribed from
# https://www.nyse.com/markets/hours-calendars (read 2026-11-30).
NYSE_HOLIDAYS = {
    2026: [
        "01-01",
        "01-19",
        "02-16",
        "04-03",
        "05-25",
        "06-19",
        "07-03",
        "09-07",
        "11-26",
        "12-25",
    ],
    2027: [
        "01-01",
        "01-18",
        "02-15",
        "03-26",
        "05-31",
        "06-18",
        "07-05",
        "09-06",
        "11-25",
        "12-24",
    ],
    2028: ["01-17", "02-21", "04-14", "05-29", "06-19", "07-04", "09-04", "11-23", "12-25"],
}
NYSE_EARLY_CLOSES = {2026: ["11-27", "12-24"], 2027: ["11-26"], 2028: ["07-03", "11-24"]}


def calendar_crosscheck() -> dict[str, Any]:
    cal = xcals.get_calendar("XNYS", start="2026-01-01", end="2028-12-31")
    sessions = {d.date() for d in cal.sessions}
    out: dict[str, Any] = {"library_version": xcals.__version__, "years": {}}
    for year, published in NYSE_HOLIDAYS.items():
        expected = {date.fromisoformat(f"{year}-{md}") for md in published}
        weekdays = pd.bdate_range(f"{year}-01-01", f"{year}-12-31")
        lib = {d.date() for d in weekdays if d.date() not in sessions}
        early_lib = {
            s.date()
            for s in cal.sessions
            if s.year == year and cal.session_close(s).tz_convert("America/New_York").hour < 16
        }
        early_pub = {date.fromisoformat(f"{year}-{md}") for md in NYSE_EARLY_CLOSES[year]}
        out["years"][year] = {
            "holidays_match": lib == expected,
            "missing_in_library": sorted(str(d) for d in expected - lib),
            "extra_in_library": sorted(str(d) for d in lib - expected),
            "early_closes_match": early_lib == early_pub,
            "early_library_only": sorted(str(d) for d in early_lib - early_pub),
            "early_published_only": sorted(str(d) for d in early_pub - early_lib),
        }
    return out


CHECKS: dict[str, Callable[[httpx.Client], dict[str, Any]]] = {
    "sec": sec,
    "fred": fred,
    "openrouter": openrouter,
    "alpaca_crypto": alpaca_crypto,
    "coingecko": coingecko,
    "ishares": ishares,
}


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {"run_at": datetime.now(UTC).isoformat(timespec="seconds")}
    with httpx.Client(headers={"User-Agent": UA}, timeout=30, follow_redirects=True) as client:
        for name, check in CHECKS.items():
            try:
                results[name] = check(client)
            except Exception as exc:  # report, never hide, a failed check
                results[name] = {"error": f"{type(exc).__name__}: {exc}"}
    try:
        results["calendar"] = calendar_crosscheck()
    except Exception as exc:
        results["calendar"] = {"error": f"{type(exc).__name__}: {exc}"}
    out = json.dumps(results, indent=2, default=str)
    (RAW / "public_spikes_summary.json").write_text(out, encoding="utf-8")
    sys.stdout.write(out + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
