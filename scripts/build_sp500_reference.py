"""Build backend/knowledge/reference/sp500.json: S&P 500 constituents with sector and index weight.

Inputs (downloaded by hand into their own folders; treated as untrusted data):
  1. State Street SPDR S&P 500 ETF (SPY) daily holdings workbook:
     https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx
     Gives the constituents and each one's weight in the fund (a float-adjusted market-cap weight).
  2. Wikipedia "List of S&P 500 companies" wikitext (CC BY-SA 4.0):
     https://en.wikipedia.org/w/index.php?title=List_of_S%26P_500_companies&action=raw
     Gives display names, GICS sector and sub-industry (GICS is owned by MSCI and S&P DJI,
     ADR-013), headquarters and SEC CIK.

Only companies present in both sources are written; every mismatch is reported, never guessed.

Run with an isolated interpreter:
  python -I scripts/build_sp500_reference.py <spy.xlsx> <sp500.wiki> <holdings-as-of YYYY-MM-DD>
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from datetime import UTC, datetime
from pathlib import Path

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
OUT = Path(__file__).resolve().parents[1] / "backend" / "knowledge" / "reference" / "sp500.json"


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):  # type: ignore[union-attr]
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_rows(path: str) -> list[list[str | None]]:
    z = zipfile.ZipFile(path)
    shared: list[str] = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(f"{NS}si"):
            shared.append("".join(t.text or "" for t in si.iter(f"{NS}t")))
    sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
    rows = []
    for row in ET.fromstring(z.read(sheet)).iter(f"{NS}row"):
        cells: dict[int, str | None] = {}
        for c in row.findall(f"{NS}c"):
            v = c.find(f"{NS}v")
            val = None if v is None else v.text
            if c.get("t") == "s" and val is not None:
                val = shared[int(val)]
            cells[_col(c.get("r", "A1"))] = val
        if cells:
            rows.append([cells.get(i) for i in range(max(cells) + 1)])
    return rows


def spy_holdings(path: str) -> dict[str, float]:
    rows = xlsx_rows(path)
    head = next(i for i, r in enumerate(rows) if r[:2] == ["Name", "Ticker"])
    cols = rows[head]
    ti, wi = cols.index("Ticker"), cols.index("Weight")
    out: dict[str, float] = {}
    for r in rows[head + 1 :]:
        if len(r) <= wi or not r[ti] or not r[wi]:
            continue
        ticker = r[ti].strip().upper()
        if ticker in {"-", "CASH_USD", "USD"} or not re.fullmatch(r"[A-Z]{1,5}(\.[A-Z])?", ticker):
            continue
        out[ticker] = float(r[wi]) / 100.0
    return out


def _unlink(text: str) -> str:
    text = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]]+)\]\]", r"\1", text)
    text = re.sub(r"\{\{[^}]*\}\}", "", text)
    text = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^>]*/>", "", text)
    return text.replace("&amp;", "&").strip()


def display_name(name: str) -> str:
    """Wikipedia sorts some names by surname or drops the article: "Lilly (Eli)" -> "Eli Lilly",
    "Home Depot (The)" -> "Home Depot". Share classes such as "(Class A)" are kept."""
    name = re.sub(r"\s*\(The\)$", "", name)
    return re.sub(r"^(\w+) \((\w+)\)$", r"\2 \1", name)


def wiki_constituents(path: str) -> dict[str, dict[str, str]]:
    raw = Path(path).read_text(encoding="utf-8")
    start = raw.index('id="constituents"')
    table = raw[start : raw.index("\n|}", start)]
    out: dict[str, dict[str, str]] = {}
    for chunk in table.split("\n|-")[1:]:
        cells = [c.strip() for c in chunk.split("\n||")[1:]]
        cells = [c for part in cells for c in part.split("||")]
        cells = [c.strip() for c in cells]
        if len(cells) < 7:
            continue
        m = re.search(r"\{\{(\w+)Symbol\|([^}|]+)\}\}", cells[0])
        if not m:
            continue
        exchange = {"Nyse": "NYSE", "Nasdaq": "Nasdaq", "BZX": "Cboe BZX"}.get(m.group(1), m.group(1))
        sym = m.group(2).strip().upper()
        out[sym] = {
            "name": display_name(_unlink(cells[1])),
            "sector": _unlink(cells[2]),
            "sub_industry": _unlink(cells[3]),
            "headquarters": _unlink(cells[4]),
            # The CIK is exactly 10 digits; a following "Founded" cell written with a single
            # "|" can share the cell, so take the first 10-digit run only.
            "cik": (re.search(r"\d{10}", cells[6]) or re.search(r"\d+", cells[6]) or [""])[0],
            "exchange": exchange,
        }
    return out


def main() -> None:
    spy_path, wiki_path, as_of = sys.argv[1], sys.argv[2], sys.argv[3]
    weights = spy_holdings(spy_path)
    meta = wiki_constituents(wiki_path)
    both = sorted(set(weights) & set(meta), key=lambda s: -weights[s])
    only_spy = sorted(set(weights) - set(meta))
    only_wiki = sorted(set(meta) - set(weights))
    companies = [
        {"symbol": s, **meta[s], "index_weight": round(weights[s], 8), "weight_rank": i + 1}
        for i, s in enumerate(both)
    ]
    doc = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "sources": {
            "constituents_and_weights": {
                "name": "State Street SPDR S&P 500 ETF Trust (SPY) daily holdings",
                "url": "https://www.ssga.com/us/en/intermediary/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx",
                "as_of": as_of,
                "note": "Weight in the fund, which tracks the S&P 500 (float-adjusted market-cap weight).",
            },
            "names_sectors_identifiers": {
                "name": "Wikipedia, List of S&P 500 companies",
                "url": "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
                "licence": "CC BY-SA 4.0",
                "retrieved": datetime.now(UTC).date().isoformat(),
                "note": "GICS sector names are owned by MSCI and S&P Dow Jones Indices (ADR-013).",
            },
        },
        "only_in_spy_holdings": only_spy,
        "only_in_wikipedia": only_wiki,
        "companies": companies,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(companies)} companies; only in SPY: {only_spy}; only in Wikipedia: {only_wiki}")
    sectors: dict[str, int] = {}
    for c in companies:
        sectors[c["sector"]] = sectors.get(c["sector"], 0) + 1
    print(sectors)


if __name__ == "__main__":
    main()
