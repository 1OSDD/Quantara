"""EXP-05 (risk expert system vs baselines, hybrid resolution) and EXP-05b (backward-chaining profiling).

Both use SYNTHETIC labelled cases (experiments/cases/). EXP-05 computes every analytic from the real
stored prices; nothing is written to the database (the session is rolled back, decision records are
not appended, and the investor profile is injected per case instead of being read from a user).
"""

from __future__ import annotations

import itertools
import uuid
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

CASES = Path(__file__).resolve().parent / "cases"

RULE_LABEL = {
    "RSK-CONC-001": "conc",
    "RSK-CONC-002": "conc",
    "RSK-CONC-003": "sector",
    "RSK-CONC-004": "div",
    "RSK-DIV-001": "div",
    "RSK-CORR-001": "corr",
    "RSK-FIT-001": "vol",
    "RSK-FIT-002": "crypto",
    "RSK-AC-002": "equity",
    "RSK-FIT-003": "cash",
}
LABELS = ["conc", "sector", "corr", "vol", "crypto", "equity", "cash", "div"]


def _prf(tp: int, fp: int, fn: int) -> dict[str, float | int | None]:
    p = tp / (tp + fp) if tp + fp else None
    r = tp / (tp + fn) if tp + fn else None
    f = 2 * p * r / (p + r) if p and r else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f}


def _naive(holdings: dict[str, float], insts: dict[str, Any], prof: dict[str, Any]) -> set[str]:
    """Threshold-only checker on the direct holdings: no meta-rules, no look-through, no
    broad-fund exemption, no data-dependent checks (volatility, correlation, diversification)."""
    out: set[str] = set()
    cls: Counter[str] = Counter()
    for s, w in holdings.items():
        i = insts[s]
        cls[i.asset_class] += w
        if (i.type == "EQUITY" and w > prof["single_stock_max"]) or (i.type == "ETF" and w > prof["single_fund_max"]):
            out.add("conc")
    if cls["crypto"] > prof["crypto_max"]:
        out.add("crypto")
    if cls["equity"] > prof["equity_max"]:
        out.add("equity")
    if cls["cash"] < prof["cash_min"] and "CASH" in holdings:
        out.add("cash")
    return out


def _score(rows: list[dict[str, Any]], key: str) -> dict[str, Any]:
    per = {}
    tot = [0, 0, 0]
    for lab in LABELS:
        tp = fp = fn = 0
        for r in rows:
            exp, got, unc = set(r["expect"]), set(r[key]), set(r["uncertain"])
            if lab in unc:
                continue  # judgement-call labels are excluded from scoring (reported separately)
            tp += lab in exp and lab in got
            fp += lab not in exp and lab in got
            fn += lab in exp and lab not in got
        per[lab] = _prf(tp, fp, fn)
        tot[0] += tp
        tot[1] += fp
        tot[2] += fn
    exact = sum(1 for r in rows if (set(r[key]) - set(r["uncertain"])) == (set(r["expect"]) - set(r["uncertain"])))
    return {"micro": _prf(*tot), "per_label": per, "exact_case_match": exact, "cases": len(rows)}


def exp05() -> dict[str, Any]:  # noqa: PLR0915
    from sqlalchemy import select

    import quantara.portfolio.diagnosis as diag_mod
    import quantara.portfolio.optimize as opt_mod
    from quantara.core.config import Settings
    from quantara.core.db import make_engine, make_session_factory
    from quantara.data.models import Instrument
    from quantara.knowledge.policy import load_policy
    from quantara.portfolio.analytics import portfolio_analytics
    from quantara.portfolio.optimize import OptimizeIn, optimize

    spec = yaml.safe_load((CASES / "risk_cases.yaml").read_text(encoding="utf-8"))
    policy = load_policy("risk_limits")
    current_profile = {"cls": "balanced"}
    diag_mod.profile_for = lambda db, uid, pol: (current_profile["cls"], False)  # type: ignore[assignment]
    opt_mod.profile_for = lambda db, uid, pol: (current_profile["cls"], False)  # type: ignore[assignment]

    class _Rec:
        id = "not-recorded (experiment)"

    opt_mod.append_record = lambda *a, **k: _Rec()  # type: ignore[assignment]

    settings = Settings()
    factory = make_session_factory(make_engine(settings.database_url.get_secret_value()))
    now = datetime.now(UTC)
    rows: list[dict[str, Any]] = []
    with factory() as db:
        try:
            for case in spec["cases"]:
                current_profile["cls"] = case["profile"]
                prof = policy.data["profiles"][case["profile"]]
                holdings = [{"symbol": s, "weight": float(w)} for s, w in case["holdings"].items()]
                insts = {i.symbol: i for i in db.scalars(select(Instrument).where(Instrument.symbol.in_(list(case["holdings"]))))}
                a = portfolio_analytics(db, holdings, lookback="3Y")
                d = diag_mod.diagnose(db, holdings, a, user_id=None, now=now, persist=False)
                fired = [i.rule_id for i in d.insights]
                got = sorted({RULE_LABEL[r] for r in fired if r in RULE_LABEL})
                complete = sum(1 for i in d.insights if i.text and i.evidence) / len(d.insights) if d.insights else None
                row: dict[str, Any] = {
                    "id": case["id"],
                    "profile": case["profile"],
                    "expect": sorted(case.get("expect", [])),
                    "uncertain": sorted(case.get("uncertain", [])),
                    "rules": got,
                    "fired": fired,
                    "naive": sorted(_naive(case["holdings"], insts, prof)),
                    "explanation_complete": complete,
                    "volatility": None if a.volatility.value is None else float(a.volatility.value),
                    "data_notes": [n.rule_id for n in d.data_notes],
                }
                if got:
                    v = optimize(
                        db,
                        user_id=uuid.uuid4(),
                        portfolio_id=uuid.uuid4(),
                        version=1,
                        holdings=holdings,
                        body=OptimizeIn(goal="fit", lookback="3Y"),
                        now=now,
                    )
                    rec = next((x for x in v.alternatives if x.key == v.recommended), None)
                    if rec is not None and rec.status == "OPTIMAL" and v.risk is not None:
                        after = sorted({RULE_LABEL[i.rule_id] for i in v.risk.insights if i.rule_id in RULE_LABEL})
                        row["hybrid"] = {
                            "status": "OPTIMAL",
                            "alternative": rec.key,
                            "after": after,
                            "resolved": sorted(set(got) - set(after)),
                            "new": sorted(set(after) - set(got)),
                            "turnover": rec.turnover,
                        }
                    else:
                        row["hybrid"] = {
                            "status": rec.status if rec else ("CONFLICT" if v.conflict else "UNAVAILABLE"),
                            "reason": (rec.reason if rec else None) or (v.conflict.message if v.conflict else v.unavailable_reason),
                        }
                rows.append(row)
        finally:
            db.rollback()

    hyb = [r["hybrid"] for r in rows if "hybrid" in r]
    solved = [h for h in hyb if h["status"] == "OPTIMAL"]
    before_n = sum(len(h["resolved"]) + len(set(h["after"]) - set(h["new"])) for h in solved)
    resolved_n = sum(len(h["resolved"]) for h in solved)
    rule_disagreements = [
        {"id": r["id"], "missed": sorted(set(r["expect"]) - set(r["rules"]) - set(r["uncertain"])), "extra": sorted(set(r["rules"]) - set(r["expect"]) - set(r["uncertain"]))}
        for r in rows
        if (set(r["rules"]) - set(r["uncertain"])) != (set(r["expect"]) - set(r["uncertain"]))
    ]
    uncertain = [{"id": r["id"], "label": u, "fired": u in r["rules"]} for r in rows for u in r["uncertain"]]
    data = {
        "synthetic": True,
        "labels_note": "Hand-labelled synthetic portfolios; labels written before running the rules by the implementing agent; two-member review not done (deviation).",
        "lookback": "3Y",
        "cases": len(rows),
        "rules": _score(rows, "rules"),
        "naive": _score(rows, "naive"),
        "explanation_completeness": sum(r["explanation_complete"] for r in rows if r["explanation_complete"] is not None) / max(1, sum(1 for r in rows if r["explanation_complete"] is not None)),
        "hybrid": {
            "cases_with_findings": len(hyb),
            "optimal": len(solved),
            "not_solved": [{"status": h["status"], "reason": h.get("reason")} for h in hyb if h["status"] != "OPTIMAL"],
            "finding_resolution_rate": resolved_n / before_n if before_n else None,
            "cases_fully_resolved": sum(1 for h in solved if not h["after"]),
            "cases_with_new_findings": sum(1 for h in solved if h["new"]),
            "new_findings": Counter(x for h in solved for x in h["new"]),
            "remaining_findings": Counter(x for h in solved for x in h["after"]),
        },
        "rule_disagreements": rule_disagreements,
        "uncertain_labels": uncertain,
        "rows": rows,
    }
    return data


# ── EXP-05b: backward-chaining profiling vs the fixed questionnaire ─────────────────────────


def _oracle(ans: dict[str, str], levels: list[str]) -> str:
    """Independent re-statement of the written profile policy (docs/INTELLIGENCE_DESIGN.md §4):
    tolerance from the reaction to a fall (experience lifts 'buy more' to the top level); capacity
    from horizon, the need for income soon and the emergency fund; profile = the more careful."""
    tol = {"sell": 1, "sell_some": 2, "hold": 3}.get(ans["drop_reaction"])
    if tol is None:
        tol = 5 if ans["experience"] == "experienced" else 4
    h = ans["horizon"]
    if h == "lt2":
        cap = 1
    elif ans["income_need"] == "yes_soon" or h == "2to5":
        cap = 2
    elif h == "5to10":
        cap = 3
    else:
        cap = 5 if ans["emergency_fund"] == "yes" else 4
    return levels[min(tol, cap) - 1]


def exp05b() -> dict[str, Any]:
    from quantara.knowledge.engine.core import Fact, WorkingMemory, backward_chain
    from quantara.knowledge.policy import load_policy
    from quantara.knowledge.rulebase import load_rulebase
    from quantara.portfolio.profiling import GOAL

    policy = load_policy("profile")
    rb = load_rulebase("profile")
    levels = list(policy.data["levels"])
    qs = {q["id"]: [o["value"] for o in q["options"]] for q in policy.data["questions"]}
    order = list(qs)

    def wm_for(answered: dict[str, str]) -> Any:
        wm = WorkingMemory()
        for k, v in answered.items():
            wm.add(Fact("answer", (k, v)), "user")
        for t in range(1, len(levels) + 1):
            for c in range(1, len(levels) + 1):
                wm.add(Fact("combine", (t, c, levels[min(t, c) - 1])), "policy")
        return wm

    rows = []
    for combo in itertools.product(*(qs[q] for q in order)):
        full = dict(zip(order, combo, strict=True))
        answered: dict[str, str] = {}
        rounds = 0
        while True:
            res = backward_chain(GOAL, rb.rules, wm_for(answered), askable={"answer"})
            if res.proved:
                got = str(res.bindings["?p"])
                break
            pending = [str(q["question"]) for q in res.questions if q["question"] not in answered]
            if not pending:
                got = None
                break
            answered[pending[0]] = full[pending[0]]  # the investor answers the one question asked
            rounds += 1
        rows.append({"answers": full, "asked": rounds, "asked_ids": list(answered), "profile": got, "oracle": _oracle(full, levels)})

    n = len(rows)
    asked = [r["asked"] for r in rows]
    agree = sum(r["profile"] == r["oracle"] for r in rows)
    return {
        "synthetic": True,
        "design": f"Exhaustive: every combination of the {len(order)} questionnaire answers ({n} answer sets), each simulated as an interactive consultation that answers only the question the engine asks next.",
        "deviation": "EVALUATION_PLAN.md names a ~40-case profiles.yaml and a 20-question form; the implemented questionnaire has 5 questions, so the full answer space was enumerated instead of sampled.",
        "answer_sets": n,
        "full_form_questions": len(order),
        "mean_questions": sum(asked) / n,
        "share_of_full_form": sum(asked) / n / len(order),
        "distribution": dict(sorted(Counter(asked).items())),
        "agreement": agree / n,
        "disagreements": [r for r in rows if r["profile"] != r["oracle"]][:10],
        "class_counts": dict(Counter(r["profile"] for r in rows)),
        "question_usage": {q: sum(q in r["asked_ids"] for r in rows) / n for q in order},
    }
