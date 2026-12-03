"""R1 reconciliation (ADR-030 item 5, MARKET_DATA_RESEARCH.md §7): Alpaca vs Tiingo adjusted closes.

Acceptance: median absolute relative difference of adjusted closes <= 0.1% and daily-return
correlation >= 0.999 on the overlap, for every sampled series. The Tiingo side is the stored,
already-validated series; the Alpaca side is fetched fresh with ``adjustment=all`` (total return)
and, as a control, ``adjustment=split`` (price return) to show that dividends are included.

Run: cd backend && uv run python ../experiments/recon_alpaca_tiingo.py
Writes artifacts/experiments/recon_alpaca_tiingo.json. Never prints credentials.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
from sqlalchemy import select

from quantara.core.config import Settings
from quantara.core.db import make_engine, make_session_factory
from quantara.data.ingestion import DbRequestGate
from quantara.data.models import PriceBarDaily
from quantara.data.providers import AlpacaProvider, make_client

OUT = Path(__file__).resolve().parents[1] / "artifacts" / "experiments"
# Tier C ETFs across asset classes (bonds, REITs and high yield pay large distributions) plus
# dividend-paying stocks and one split (NVDA 10:1 on 2024-06-10).
SAMPLE = ["SPY", "AGG", "TLT", "HYG", "VNQ", "GLD", "QQQ", "KO", "JPM", "XOM", "O", "NVDA", "AAPL"]
START, END = date(2016, 1, 4), date(2026, 11, 27)


def main() -> None:
    settings = Settings()
    factory = make_session_factory(make_engine(settings.database_url.get_secret_value()))
    with make_client() as http:
        alpaca = AlpacaProvider(settings, http, DbRequestGate(factory))
        tr = alpaca.daily_bars(SAMPLE, START, END, crypto=False, total_return=True)
        pr = alpaca.daily_bars(SAMPLE, START, END, crypto=False, total_return=False)
    rows = []
    with factory() as db:
        for sym in SAMPLE:
            stored = {
                b.session_date: b.close
                for b in db.scalars(
                    select(PriceBarDaily).where(
                        PriceBarDaily.symbol == sym,
                        PriceBarDaily.session_date <= END,
                    )
                )
            }
            a_tr = {b.session_date: b.close for b in tr.series[sym].bars}
            a_pr = {b.session_date: b.close for b in pr.series[sym].bars}
            days = sorted(set(stored) & set(a_tr) & set(a_pr))
            t = np.array([stored[d] for d in days])
            a = np.array([a_tr[d] for d in days])
            p = np.array([a_pr[d] for d in days])
            rel = np.abs(a / t - 1)
            rt, ra = np.diff(t) / t[:-1], np.diff(a) / a[:-1]
            years = (days[-1] - days[0]).days / 365.25

            def cagr(x: np.ndarray) -> float:
                return float((x[-1] / x[0]) ** (1 / years) - 1)

            def window(since: date) -> dict[str, float]:
                """Anchor-normalised comparison: both series divided by their own last close, so a
                constant adjustment-date offset (which leaves every return unchanged) cancels."""
                k = [i for i, d in enumerate(days) if d >= since]
                tn, an = t[k] / t[k][-1], a[k] / a[k][-1]
                r1, r2 = np.diff(tn) / tn[:-1], np.diff(an) / an[:-1]
                return {
                    "days": len(k),
                    "median_abs_close_diff": float(np.median(np.abs(an / tn - 1))),
                    "daily_return_corr": float(np.corrcoef(r1, r2)[0, 1]),
                    "days_return_diff_over_0_5pct": int((np.abs(r1 - r2) > 0.005).sum()),
                }

            full_n, since_2021 = window(START), window(date(2021, 1, 4))
            rows.append(
                {
                    "symbol": sym,
                    "anchor_normalised_full": full_n,
                    "anchor_normalised_since_2021": since_2021,
                    "passes_since_2021": bool(
                        since_2021["median_abs_close_diff"] <= 0.001
                        and since_2021["daily_return_corr"] >= 0.999
                    ),
                    "overlap_days": len(days),
                    "tiingo_only_days": len(set(stored) - set(a_tr)),
                    "alpaca_only_days": len(set(a_tr) - set(stored)),
                    "median_abs_close_diff": float(np.median(rel)),
                    "p99_abs_close_diff": float(np.quantile(rel, 0.99)),
                    "daily_return_corr": float(np.corrcoef(rt, ra)[0, 1]),
                    "cagr_tiingo": cagr(t),
                    "cagr_alpaca_all": cagr(a),
                    "cagr_alpaca_split_only": cagr(p),
                    "passes": bool(np.median(rel) <= 0.001 and np.corrcoef(rt, ra)[0, 1] >= 0.999),
                }
            )
    result = {
        "generated": datetime.now(UTC).isoformat(timespec="seconds"),
        "window": [START.isoformat(), END.isoformat()],
        "criterion": "median |alpaca_all/tiingo - 1| <= 0.1% and daily-return corr >= 0.999",
        "all_pass": all(r["passes"] for r in rows),
        "all_pass_since_2021_anchor_normalised": all(r["passes_since_2021"] for r in rows),
        "series": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "recon_alpaca_tiingo.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print("all_pass", result["all_pass"])
    for r in rows:
        print(
            f"{r['symbol']:5} n={r['overlap_days']:5} med={r['median_abs_close_diff']:.5f} "
            f"p99={r['p99_abs_close_diff']:.4f} corr={r['daily_return_corr']:.5f} "
            f"CAGR T={r['cagr_tiingo']:.4f} A={r['cagr_alpaca_all']:.4f} "
            f"split={r['cagr_alpaca_split_only']:.4f} {'PASS' if r['passes'] else 'FAIL'}"
        )
        for k in ("anchor_normalised_full", "anchor_normalised_since_2021"):
            w = r[k]
            print(
                f"      {k:30} med={w['median_abs_close_diff']:.5f} "
                f"corr={w['daily_return_corr']:.5f} days>0.5%={w['days_return_diff_over_0_5pct']}"
            )
    print("all_pass_since_2021_anchor_normalised", result["all_pass_since_2021_anchor_normalised"])


if __name__ == "__main__":
    main()
