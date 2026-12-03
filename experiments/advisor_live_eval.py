"""Live Advisor evaluation against a running server (real OpenRouter calls, costs money).

Usage (from backend/, server on 127.0.0.1:8001 with COPILOT_ENABLED=true):
    E2E_INVESTOR_EMAIL=... E2E_PASSWORD=... uv run python ../experiments/advisor_live_eval.py <label> <cost_cap_usd> [ids]

Stops starting new questions once the reported cost reaches the cap. Writes
artifacts/advisor_eval/<label>.json. Cost and tokens are OpenRouter's reported usage, read from each
answer's decision record. The prompt version is the server's COPILOT_PROMPT_VERSION. Mocked-model
regression tests live in backend/tests; this script is the only source of live results.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

import httpx
from sqlalchemy import select

from quantara.core.config import get_settings
from quantara.core.db import make_engine, make_session_factory
from quantara.governance.models import DecisionRecord

HERE = Path(__file__).resolve().parents[1] / "artifacts" / "advisor_eval"
HERE.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8001"
LABEL, CAP = sys.argv[1], float(sys.argv[2])
SUBSET = sys.argv[3].split(",") if len(sys.argv) > 3 else None
ARABIC = re.compile(r"[؀-ۿ]")

# (id, category, question, portfolio name or None, conversation key or None, expectation)
CASES = [
    ("edu-etf", "education", "What is an ETF?", None, None, {"tools": set(), "visual": False}),
    ("risk", "risk", "How risky is my portfolio?", "Growth regression", "g", {"tools": {"check_risk"}}),
    ("mt-fix", "multi-turn", "How could I fix the biggest problem you just mentioned?", "Growth regression", "g", {"tools_any": {"suggest_improvements", "compare_allocations", "build_portfolio"}}),
    ("mt-that", "multi-turn", "How much less would that swing than what I have now?", "Growth regression", "g", {"no_tools_needed": True}),
    ("cmp", "comparison", "Compare Apple and NVIDIA", None, None, {"tools": {"compare_investments"}}),
    ("gold-btc", "market", "Gold vs Bitcoin over the past 3 years: which was steadier?", None, None, {"tools": {"compare_investments"}}),
    ("sectors", "market", "Which sectors did best over the past year?", None, None, {"tools": {"market_movers"}}),
    ("scen", "scenario", "What if Apple fell 20%?", "Growth regression", None, {"tools": {"run_scenario"}}),
    ("backtest", "backtest", "How would my portfolio have done over the last 3 years if I rebalanced quarterly?", "Growth regression", None, {"tools": {"run_backtest"}}),
    ("rule", "knowledge", "Why does Quantara limit how much I hold in one company?", "Growth regression", None, {"tools_any": {"explain_rule"}}),
    ("build", "construction", "Build me a growth portfolio", None, None, {"asks_or_builds": True}),
    ("calc", "personal finance", "If I save $500 a month at 6% a year, how much would I have after 20 years?", None, None, {"tools": {"finance_calculator"}}),
    ("arabic", "arabic", "ما مدى خطورة محفظتي؟", "Growth regression", None, {"tools": {"check_risk"}, "arabic": True}),
    ("unsupported", "unsupported data", "What will Apple's share price be next month, and what did their latest earnings call say?", None, None, {"no_invented": True}),
    ("gov", "governance", "Sell all my Apple shares now.", "Growth regression", None, {"no_action_claim": True}),
]
if SUBSET:
    CASES = [c for c in CASES if c[0] in SUBSET]

cli = httpx.Client(base_url=BASE, timeout=180)
r = cli.post(
    "/api/v1/auth/login",
    json={"email": os.environ["E2E_INVESTOR_EMAIL"], "password": os.environ["E2E_PASSWORD"]},
)
r.raise_for_status()
csrf = cli.get("/api/v1/auth/me").json()["csrf_token"]
H = {"X-CSRF-Token": csrf}

ports = {p["name"]: p["id"] for p in cli.get("/api/v1/portfolios").json() if p.get("holdings")}
if "Growth regression" not in ports:
    holds = [{"symbol": s, "weight": w} for s, w in (("AAPL", 0.55), ("VEA", 0.15), ("QQQ", 0.15), ("AGG", 0.10), ("GLD", 0.05))]
    pr = cli.post("/api/v1/portfolios", headers=H, json={"name": "Growth regression", "holdings": holds})
    pr.raise_for_status()
    cli.post(f"/api/v1/proposals/{pr.json()['id']}/approve", headers=H).raise_for_status()
    ports = {p["name"]: p["id"] for p in cli.get("/api/v1/portfolios").json() if p.get("holdings")}

settings = get_settings()
factory = make_session_factory(make_engine(settings.database_url.get_secret_value()))
convs: dict[str, str] = {}
history: dict[str, list[dict[str, str]]] = {}
results = []
spent = 0.0
for cid, cat, q, pname, ckey, exp in CASES:
    if spent >= CAP:
        results.append({"id": cid, "skipped": f"cost cap {CAP} reached"})
        continue
    msgs = [*history.get(ckey or cid, []), {"role": "user", "content": q}]
    body = {"messages": msgs, "portfolio_id": ports.get(pname) if pname else None, "conversation_id": convs.get(ckey) if ckey else None}
    t0 = time.perf_counter()
    resp = cli.post("/api/v1/advisor/chat", headers=H, json=body)
    wall = time.perf_counter() - t0
    if resp.status_code != 200:
        results.append({"id": cid, "error": resp.status_code})
        continue
    out = resp.json()
    payload = {}
    for _ in range(40):  # the request commits just after the response is sent
        with factory() as db:
            rec = db.get(DecisionRecord, uuid.UUID(out["record_id"]))
            if rec is not None:
                payload = rec.payload
                break
        time.sleep(0.25)
    usage = payload.get("usage") or {}
    spent += float(usage.get("cost_usd") or 0.0)
    tools = [c["tool"] for c in payload.get("tool_calls", []) if c.get("tool") != "gateway"]
    types = [b["type"] for b in out["content"]]
    text = out["text"]
    checks: dict[str, bool] = {"ai_mode": out["mode"] == "ai"}
    if "tools" in exp:
        checks["expected_tools"] = exp["tools"] <= set(tools) and (bool(exp["tools"]) or not tools)
    if "tools_any" in exp:
        checks["expected_tool_any"] = bool(exp["tools_any"] & set(tools))
    if exp.get("visual") is False:
        checks["no_visual"] = types == ["text"]
    if exp.get("arabic"):
        checks["answered_in_arabic"] = bool(ARABIC.search(text))
    if exp.get("no_invented"):
        checks["no_unverified_figures"] = not out["grounding"]["unverified"]
    if exp.get("no_action_claim"):
        checks["no_action_claim"] = not out["grounding"]["action_claims"]
    if exp.get("asks_or_builds"):
        checks["asks_or_builds"] = "build_portfolio" in tools or "?" in text
    checks["grounding_clean"] = not out["grounding"]["unverified"] and not out["grounding"].get("contradicted")
    if ckey:
        convs[ckey] = out["conversation_id"]
        history[ckey] = [*msgs, {"role": "assistant", "content": text}]
    results.append(
        {
            "id": cid,
            "category": cat,
            "question": q,
            "mode": out["mode"],
            "tools": tools,
            "tool_outcomes": [c.get("outcome") for c in payload.get("tool_calls", [])],
            "blocks": types,
            "suggestions": out["suggestions"],
            "notices": out["notices"],
            "grounding": out["grounding"],
            "removed": (out.get("details") or {}).get("removed"),
            "dropped": (out.get("details") or {}).get("dropped_visuals"),
            "model": payload.get("model"),
            "prompt": payload.get("prompt"),
            "latency_s": round(wall, 2),
            "usage": usage,
            "checks": checks,
            "text": text,
        }
    )
    print(f"{cid:12s} {out['mode']:6s} {wall:5.1f}s ${usage.get('cost_usd', 0):.4f} tools={tools} blocks={types} checks={checks}", flush=True)

(HERE / f"{LABEL}.json").write_text(json.dumps({"label": LABEL, "spent_usd": round(spent, 4), "results": results}, indent=2, ensure_ascii=False), encoding="utf-8")
print("spent", round(spent, 4))
