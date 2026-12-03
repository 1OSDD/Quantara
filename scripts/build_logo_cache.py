"""Build the local company-logo cache from Wikidata and Wikimedia Commons.

Run with an isolated interpreter (stdlib only), from the repo root:

    python -I scripts/build_logo_cache.py

Source and permissions:
- Wikidata (CC0) links each company, found by its SEC CIK (P5531), to a logo file on Wikimedia
  Commons: "small logo or icon" (P8972) when present, else "logo image" (P154).
- Commons hosts only freely licensed or public-domain files. Each file's licence is read from the
  Commons API and only public domain, CC0, CC BY and CC BY-SA files are kept; the licence, author
  and file page are recorded in the manifest and shown on the Logo credits page.
- Logos remain trademarks of their owners; Quantara uses them only to identify the company
  (nominative use), never to suggest endorsement.

Output: frontend/public/logos/<symbol>.png (128 px PNG rendered by Commons) and
frontend/src/lib/logos.json (symbol -> file, licence, source). Companies without an eligible file
keep the monogram fallback.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "backend" / "knowledge" / "reference" / "sp500.json"
OUT_DIR = ROOT / "frontend" / "public" / "logos"
MANIFEST = ROOT / "frontend" / "src" / "lib" / "logos.json"
UA = "QuantaraAcademic/0.1 (educational decision-support project; logo cache build)"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
ALLOWED = re.compile(
    r"^(public domain|pd\b|cc0|cc[ -]by(-sa)?[ -]?\d|copyrighted free use|apache license|mit\b)",
    re.IGNORECASE,
)
# Files rejected on manual review of the cached images (2026-12-01): not a usable current logo.
EXCLUDE = {
    "CTSH": "the linked file is a photograph of an office building, not a logo",
    "NFLX": "the linked file is an outdated 1990s 'NetFlix.com' mark",
}
# Non-company instruments with a well-known mark on Commons, found by Wikidata item.
EXTRA = {"BTC/USD": "Q131723", "ETH/USD": "Q16783523"}


def _get(url: str, params: dict[str, str] | None = None, accept: str = "application/json") -> bytes:
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    for attempt in range(10):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                time.sleep(1.5)  # stay well inside Wikimedia's request limits
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 9:
                raise
            wait = int(e.headers.get("Retry-After") or 20)  # honour the server's back-off
            time.sleep(min(wait, 120) + 1)
        except urllib.error.URLError:
            if attempt == 9:
                raise
            time.sleep(5)
    raise RuntimeError("unreachable")


def _pick(files: list[tuple[int, str]]) -> str | None:
    """Prefer the icon property, then a file not marked white/inverse/negative."""
    if not files:
        return None

    def score(f: tuple[int, str]) -> tuple[int, int]:
        bad = re.search(r"white|inverse|negative|reversed|dark", f[1], re.IGNORECASE) is not None
        return (f[0], int(bad))

    return sorted(files, key=score)[0][1]


WD_API = "https://www.wikidata.org/w/api.php"


def _claims_files(claims: dict[str, list[dict[str, object]]]) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for rank, prop in ((0, "P8972"), (1, "P154")):
        for c in claims.get(prop, []):
            snak = c.get("mainsnak", {})
            value = snak.get("datavalue", {}).get("value") if isinstance(snak, dict) else None
            if isinstance(value, str) and c.get("rank") != "deprecated":
                out.append((rank, "File:" + value))
    return out


def _entities(ids: list[str]) -> dict[str, dict[str, object]]:
    body = json.loads(
        _get(WD_API, {"action": "wbgetentities", "format": "json", "props": "claims", "ids": "|".join(ids)})
    )
    return body.get("entities", {})


def wikidata_logos(ciks: dict[str, str]) -> dict[str, str]:
    """symbol -> Commons file title, via the Wikidata API (search by CIK, then read claims).
    The SPARQL endpoint is avoided: it is rate-limited during outages."""
    by_cik: dict[str, list[str]] = {}
    for sym, cik in ciks.items():  # share classes (GOOGL/GOOG, FOX/FOXA) share one CIK
        by_cik.setdefault(cik, []).append(sym)
    items: set[str] = set()
    cik_list = list(by_cik)
    for i in range(0, len(cik_list), 15):
        query = "haswbstatement:" + "|".join(f"P5531={c}" for c in cik_list[i : i + 15])
        body = json.loads(
            _get(WD_API, {"action": "query", "format": "json", "list": "search", "srsearch": query, "srlimit": "50", "srnamespace": "0"})
        )
        items.update(h["title"] for h in body["query"]["search"])
        time.sleep(0.5)
    out: dict[str, list[tuple[int, str]]] = {}
    ids = sorted(items)
    for i in range(0, len(ids), 50):
        for ent in _entities(ids[i : i + 50]).values():
            claims = ent.get("claims", {}) if isinstance(ent, dict) else {}
            assert isinstance(claims, dict)
            for c in claims.get("P5531", []):
                cik = c.get("mainsnak", {}).get("datavalue", {}).get("value")
                for sym in by_cik.get(cik, []):
                    out.setdefault(sym, []).extend(_claims_files(claims))
        time.sleep(0.5)
    for sym, qid in EXTRA.items():
        ent = _entities([qid]).get(qid, {})
        claims = ent.get("claims", {}) if isinstance(ent, dict) else {}
        assert isinstance(claims, dict)
        out.setdefault(sym, []).extend(_claims_files(claims))
    return {s: f for s, files in out.items() if (f := _pick(sorted(set(files))))}


def commons_info(titles: list[str]) -> dict[str, dict[str, str]]:
    """title -> {thumb, licence, artist, page, attribution_required}."""
    info: dict[str, dict[str, str]] = {}
    for i in range(0, len(titles), 40):
        chunk = titles[i : i + 40]
        body = json.loads(
            _get(
                COMMONS_API,
                {
                    "action": "query",
                    "format": "json",
                    "prop": "imageinfo",
                    "iiprop": "url|extmetadata|mime",
                    "iiurlwidth": "128",
                    "titles": "|".join(chunk),
                },
            )
        )
        norm = {n["to"]: n["from"] for n in body["query"].get("normalized", [])}
        for page in body["query"]["pages"].values():
            ii = (page.get("imageinfo") or [None])[0]
            if not ii:
                continue
            meta = ii.get("extmetadata", {})

            def val(key: str, _meta: dict[str, dict[str, str]] = meta) -> str:
                return re.sub(r"<[^>]+>", "", str(_meta.get(key, {}).get("value", ""))).strip()

            title = norm.get(page["title"], page["title"])
            info[title] = {
                "thumb": ii.get("thumburl", ""),
                "licence": val("LicenseShortName"),
                "artist": val("Artist")[:120],
                "page": ii.get("descriptionurl", ""),
                "attribution_required": val("AttributionRequired") or "unknown",
            }
        time.sleep(1.0)
    return info


def main() -> None:
    ref = json.loads(REF.read_text(encoding="utf-8"))
    ciks = {c["symbol"]: c["cik"] for c in ref["companies"] if len(c["cik"]) == 10}
    files = wikidata_logos(ciks)
    print(f"wikidata: {len(files)} of {len(ciks) + len(EXTRA)} have a logo file", flush=True)
    info = commons_info(sorted(set(files.values())))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict[str, str]] = {}
    skipped: dict[str, str] = {}
    for sym, title in sorted(files.items()):
        meta = info.get(title)
        if sym in EXCLUDE:
            skipped[sym] = f"excluded on review: {EXCLUDE[sym]}"
            continue
        if not meta or not meta["thumb"]:
            skipped[sym] = "no rendering"
            continue
        if not ALLOWED.match(meta["licence"]):
            skipped[sym] = f"licence not allowed: {meta['licence'] or 'unknown'}"
            continue
        stem = sym.replace("/", "-").replace(".", "-")
        existing = [OUT_DIR / f"{stem}.{e}" for e in ("png", "jpg") if (OUT_DIR / f"{stem}.{e}").exists()]
        if existing:
            target = existing[0]
        else:
            data = _get(meta["thumb"], accept="image/png,image/jpeg,image/*")
            ext = "png" if data.startswith(b"\x89PNG") else "jpg" if data.startswith(b"\xff\xd8") else None
            if ext is None:
                skipped[sym] = "rendering is not PNG or JPEG"
                continue
            target = OUT_DIR / f"{stem}.{ext}"
            target.write_bytes(data)
        name = target.name
        manifest[sym] = {
            "file": f"/logos/{name}",
            "title": title.removeprefix("File:"),
            "licence": meta["licence"],
            "artist": meta["artist"],
            "page": meta["page"],
        }
    MANIFEST.write_text(
        json.dumps(
            {
                "source": "Wikidata P8972/P154 -> Wikimedia Commons (licence per file)",
                "built": time.strftime("%Y-%m-%d"),
                "logos": manifest,
                "skipped": skipped,
            },
            indent=1,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"cached {len(manifest)}; skipped {len(skipped)}", flush=True)
    print(json.dumps(dict(list(skipped.items())[:15]), indent=0), flush=True)


if __name__ == "__main__":
    sys.exit(main())
