"""Seed the presentation accounts through Quantara's own API (no direct database writes).

Usage (from backend/, server running):  uv run python ../scripts/seed_demo.py [http://127.0.0.1:8001]

Reads the demo accounts from credentials.demo.json (gitignored; created once with random passwords)
and, for each account, idempotently:
  1. completes the investor-profile consultation (answers below; the rules decide the profile),
  2. creates the demo portfolio and APPROVES its first proposal (the same human-approval path a
     user takes in the UI),
  3. adds a watchlist.
The holdings are an illustrative mix chosen for the demonstration; every price, metric and finding
shown for them is computed from real stored market data. Nothing here prints a password.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8001"

# drop_reaction=hold → tolerance 3; horizon 5–10 years, no income need → capacity 3 ⇒ Balanced.
PROFILE = {"drop_reaction": "hold", "horizon": "5to10", "income_need": "no", "emergency_fund": "yes", "experience": "some"}
PORTFOLIO = {
    "name": "Family savings",
    "goal": "grow",
    "notional_usd": 50000,
    "holdings": [
        {"symbol": "VTI", "weight": 0.30},
        {"symbol": "NVDA", "weight": 0.15},
        {"symbol": "QQQ", "weight": 0.12},
        {"symbol": "AGG", "weight": 0.12},
        {"symbol": "AAPL", "weight": 0.08},
        {"symbol": "VEA", "weight": 0.08},
        {"symbol": "GLD", "weight": 0.07},
        {"symbol": "BTC/USD", "weight": 0.05},
        {"symbol": "CASH", "weight": 0.03},
    ],
}
WATCH = ["SPY", "GLD", "TLT", "MSFT", "ETH/USD"]


def seed(email: str, password: str) -> None:
    with httpx.Client(base_url=BASE, timeout=120) as c:
        r = c.post("/api/v1/auth/login", json={"email": email, "password": password})
        r.raise_for_status()
        csrf = c.get("/api/v1/auth/me").json()["csrf_token"]
        h = {"X-CSRF-Token": csrf}

        saved = c.get("/api/v1/profile").json()
        if not saved:
            a = c.post("/api/v1/profile/assess", headers=h, json={"answers": PROFILE, "save": True}).json()
            print(f"  profile: {a.get('profile_label')} (asked {len(PROFILE)} answers; saved={a.get('saved')})")
        else:
            print(f"  profile: already {saved.get('profile_label')}")

        names = {p["name"]: p for p in c.get("/api/v1/portfolios").json()}
        if PORTFOLIO["name"] not in names:
            pr = c.post("/api/v1/portfolios", headers=h, json=PORTFOLIO)
            pr.raise_for_status()
            ap = c.post(f"/api/v1/proposals/{pr.json()['id']}/approve", headers=h)
            ap.raise_for_status()
            print(f"  portfolio: created '{PORTFOLIO['name']}' and approved its first proposal")
        else:
            print(f"  portfolio: '{PORTFOLIO['name']}' already exists")

        for s in WATCH:
            c.post("/api/v1/watchlist", headers=h, json={"symbol": s})
        print(f"  watchlist: {', '.join(WATCH)}")


def main() -> None:
    creds = json.loads((ROOT / "credentials.demo.json").read_text(encoding="utf-8"))
    for role in ("investor", "presenter"):
        acct = creds[role]
        print(f"{role}: {acct['email']}")
        seed(acct["email"], acct["password"])


if __name__ == "__main__":
    main()
