"""Guided mode: deterministic answers without an LLM (CLAUDE.md rule 2: works with the LLM off).

A keyword router picks one engine tool and fills a plain-language template from its result. The
same evidence store and typed visuals are used as in AI mode.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from quantara.portfolio.whatif import PRESET_BY_KEY

ARABIC = re.compile(r"[؀-ۿ]")
SYMBOL_ALIASES = {
    "bitcoin": "BTC/USD",
    "btc": "BTC/USD",
    "ethereum": "ETH/USD",
    "eth": "ETH/USD",
    "ether": "ETH/USD",
    "gold": "GLD",
    "s&p": "SPY",
    "sp500": "SPY",
    "spy": "SPY",
    "nasdaq": "QQQ",
    "qqq": "QQQ",
    "bonds": "AGG",
    "treasury": "TLT",
    "tlt": "TLT",
    "apple": "AAPL",
    "nvidia": "NVDA",
    "microsoft": "MSFT",
}
STOP = {"I", "IS", "IT", "MY", "ETF", "AI", "OK", "US", "USD", "IF", "VS", "OR", "AND", "THE"}

# run(tool, args) -> (data, evidence id) or None when the tool failed (message already noted)
Runner = Callable[[str, dict[str, Any]], "tuple[dict[str, Any], str] | None"]


def _pct(v: float | None, signed: bool = False) -> str:
    if v is None:
        return "not available"
    return f"{v:+.1%}" if signed else f"{v:.1%}"


def symbols_in(q: str) -> list[str]:
    low = q.lower()
    out: list[str] = list(re.findall(r"\(([A-Z]{1,5}(?:[./][A-Z]{1,4})?)\)", q))
    for k, s in SYMBOL_ALIASES.items():
        if re.search(rf"(?<![a-z]){re.escape(k)}(?![a-z])", low) and s not in out:
            out.append(s)
    for tok in re.findall(r"\b[A-Z]{2,5}\b", q):
        if tok not in out and f"{tok}/USD" not in out and tok not in STOP:
            out.append(tok)
    return out


def answer(  # noqa: PLR0911, PLR0912, PLR0915 - one intent router, branches read top-down
    question: str, run: Runner, has_portfolio: bool
) -> tuple[str, list[str]]:
    """Returns (answer text, evidence ids to show)."""
    q = question.lower()
    no_pf = "You don't have a portfolio yet. Create one and I can check it for you."
    syms = symbols_in(question)

    def done(text: str, *ids: str) -> tuple[str, list[str]]:
        if ARABIC.search(question):
            text = (
                "الإجابات الموجّهة متاحة بالإنجليزية فقط عندما يكون الذكاء الاصطناعي متوقفاً.\n\n"
                + text
            )
        return text, [i for i in ids if i]

    if any(w in q for w in ("compare", " vs ", "versus", " or ")) and len(syms) >= 2:
        r = run("compare_investments", {"symbols": syms[:5], "period": "1Y"})
        if r is None:
            return done("I couldn't compare those investments.")
        d, eid = r
        parts = []
        for i in d["investments"]:
            if not i["has_prices"]:
                parts.append(f"{i['name']}: Quantara has no prices for it yet.")
            else:
                parts.append(
                    f"{i['name']}: {_pct(i['return_1y'], True)} over the past year, volatility "
                    f"{_pct(i['volatility_1y'])}, largest fall {_pct(i['largest_fall_1y'])}."
                )
        return done(" ".join(parts) + " Past results don't predict the future.", eid)

    if any(
        w in q
        for w in ("top perform", "best perform", "movers", "gainers", "losers", "sector perform")
    ):
        scope = "sectors" if "sector" in q else "all"
        direction = "down" if any(w in q for w in ("worst", "loser", "fell most")) else "up"
        r = run("market_movers", {"scope": scope, "direction": direction, "metric": "change_1d"})
        if r is None:
            return done("I couldn't rank the market right now.")
        d, eid = r
        top = ", ".join(f"{i['symbol']} {_pct(i['change_1d'], True)}" for i in d["items"][:5])
        when = d["as_of_dates"][-1] if d["as_of_dates"] else "the latest session"
        return done(f"Among the investments Quantara tracks, on {when}: {top}.", eid)

    if any(
        w in q
        for w in (
            "what if",
            "crash",
            "fall",
            "fell",
            "drop",
            "scenario",
            "shock",
            "plunge",
            "tumble",
        )
    ) and not any(w in q for w in ("past", "history", "2008", "2020", "2022", "would have")):
        if not has_portfolio:
            return done(no_pf)
        keyword = any(w in q for w in ("crypto", "bitcoin", "btc", "tech", "bond", "rate", "gold"))
        preset = (
            "crypto_falls"
            if "crypto" in q
            else "bitcoin_falls"
            if "bitcoin" in q or "btc" in q
            else "tech_fall"
            if "tech" in q
            else "bonds_fall"
            if "bond" in q or "rate" in q
            else "gold_rises"
            if "gold" in q
            else "stocks_fall"
        )
        size = re.search(r"(\d{1,2}(?:\.\d+)?)\s*(?:%|percent)", q)
        args: dict[str, Any] = {"preset": preset}
        if syms and not keyword:
            up = any(w in q for w in ("rise", "rose", "jump", "gain", "soar", "climb"))
            move = (float(size.group(1)) / 100) if size else 0.20
            args = {"shocks": {sym: (move if up else -move) for sym in syms[:3]}}
        elif size:
            sign = 1.0 if preset == "gold_rises" else -1.0
            args = {
                "shocks": {
                    k: sign * float(size.group(1)) / 100 for k in PRESET_BY_KEY[preset].shocks
                }
            }
        r = run("run_scenario", args)
        if r is None:
            return done("I couldn't run that what-if.")
        d, eid = r
        if not d["available"]:
            return done(f"{d['scenario']}: {d['reason']}")
        return done(
            f"{d['scenario']}: based on how your investments moved together in the past, your "
            f"portfolio would be expected to change by about {_pct(d['portfolio_change_estimate'], True)} "
            f"({_pct(d['direct_impact'], True)} directly, {_pct(d['modelled_knock_on_impact'], True)} "
            f"through knock-on moves), most likely between {_pct(d['range_low'], True)} and "
            f"{_pct(d['range_high'], True)}. This is a what-if, not a prediction.",
            eid,
        )

    if any(
        w in q
        for w in ("past", "history", "crisis", "crises", "2008", "2020", "2022", "would have")
    ):
        if not has_portfolio:
            return done(no_pf)
        r = run("past_crises", {})
        if r is None:
            return done("I couldn't replay past periods.")
        d, eid = r
        ok = [e for e in d["episodes"] if e["available"]]
        if not ok:
            return done(
                "Quantara doesn't have prices for your investments far enough back to replay past crises."
            )
        lines = [
            f"{e['title']}: {_pct(e['total_return'], True)} (largest fall {_pct(e['largest_fall'])})"
            for e in ok
        ]
        return done("Holding your current mix unchanged: " + "; ".join(lines) + ".", eid)

    if any(w in q for w in ("backtest", "strateg", "rebalanc")):
        if not has_portfolio:
            return done(no_pf)
        years = re.search(r"(\d{1,2})\s*years?", q)
        r = run("run_backtest", {"years": int(years.group(1))} if years else {})
        if r is None or not r[0].get("available"):
            return done(
                (r[0].get("reason") if r else None)
                or "A backtest isn't possible with the available prices."
            )
        d, eid = r
        yours = d["strategies"][0]
        best = max(d["strategies"], key=lambda s: s["yearly_return"] or -9)
        return done(
            f"From {d['period_evaluated']}, keeping your mix on target returned "
            f"{_pct(yours['yearly_return'], True)} a year with a largest fall of {_pct(yours['largest_fall'])}. "
            f"The strongest strategy in that period was '{best['title']}' at {_pct(best['yearly_return'], True)} a year.",
            eid,
        )

    if any(
        w in q
        for w in ("improve", "better", "optimi", "suggest", "should i change", "safer", "reduce")
    ):
        if not has_portfolio:
            return done(no_pf)
        r = run(
            "suggest_improvements", {"goal": "safer" if "safe" in q or "less risk" in q else "fit"}
        )
        if r is None:
            return done("I couldn't look for improvements.")
        d, eid = r
        if not d["available"]:
            return done(d["reason"] or "Not enough data to compare mixes.")
        if d["conflict"]:
            return done(f"Your limits can't all be met at once: {d['conflict']}")
        rec = next((a for a in d["alternatives"] if a["recommended"]), None)
        cur = next((a for a in d["alternatives"] if a["key"] == "current"), None)
        if rec is None or cur is None:
            return done("No better-fitting mix was found.")
        return done(
            f"For a {d['profile']} investor, '{rec['title']}' has an estimated volatility of "
            f"{_pct(rec['volatility_estimate'])} versus {_pct(cur['volatility_estimate'])} for your "
            f"current mix, moving about {_pct(rec['share_moved'])} of the portfolio. These are "
            "estimates; nothing changes unless you approve a proposal.",
            eid,
        )

    if any(w in q for w in ("exposure", "sector", "look through", "inside")) and has_portfolio:
        r = run("get_exposures", {})
        if r is None:
            return done("I couldn't work out the exposures.")
        d, eid = r
        top = d["sectors"][:3]
        txt = ", ".join(f"{s['sector']} {_pct(s['total_known'])}" for s in top) or "no sector data"
        unk = (
            f" {_pct(d['unknown_weight'])} is in funds whose contents Quantara doesn't have."
            if d["unknown_weight"]
            else ""
        )
        return done(f"Largest known sector exposures: {txt}.{unk}", eid)

    if any(
        w in q for w in ("risk", "risky", "safe", "danger", "diversif", "concentrat", "too much")
    ):
        if not has_portfolio:
            return done(no_pf)
        r = run("check_risk", {})
        if r is None:
            return done("I couldn't run the risk checks.")
        d, eid = r
        if not d["findings"]:
            return done(
                f"None of Quantara's {d['checks_run']} risk checks found a problem for a {d['profile']} "
                "investor. That doesn't mean the portfolio can't lose value.",
                eid,
            )
        top = d["findings"][:3]
        return done(
            "Here is what stands out: "
            + " ".join(f"{f['title']}. {f['explanation']}" for f in top),
            eid,
        )

    if "profile" in q or "risk tolerance" in q:
        r = run("get_profile", {})
        if r is None:
            return done("I couldn't read your profile.")
        d, _ = r
        extra = (
            " You haven't completed the profile questions yet, so this is a default."
            if d["assumed_because_not_completed"]
            else ""
        )
        return done(f"Your profile is {d['profile']}: {d['description']}{extra}")

    if len(syms) == 1:
        r = run("get_investment", {"symbol": syms[0]})
        if r is None:
            return done(f"I couldn't find {syms[0]}.")
        d, eid = r
        if not d["has_prices"]:
            return done(f"{d['name']}: {d['description']} Quantara has no prices for it yet.")
        return done(
            f"{d['name']} last closed at ${d['last_price_usd']:,.2f} ({d['as_of']}). Over the past "
            f"year it changed {_pct(d['return_1y'], True)}; its volatility is {_pct(d['volatility_1y'])}. {d['risk']}.",
            eid,
        )

    if has_portfolio and any(
        w in q for w in ("portfolio", "doing", "overview", "how am i", "holdings", "perform")
    ):
        r = run("portfolio_overview", {})
        if r is not None and r[0].get("available"):
            d, eid = r
            return done(
                f"{d['name']}: over {d['window']} it returned {_pct(d['return_over_window'], True)}, "
                f"with volatility of {_pct(d['volatility'])} and a largest fall of {_pct(d['largest_fall'])}.",
                eid,
            )
    return done(
        "I can check your portfolio's risk and exposures, suggest a better-fitting mix, run "
        "what-ifs, replay past crises, rank market movers, and compare investments. Conversational "
        "answers to general questions need the AI advisor, which is off right now."
    )
