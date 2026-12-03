"""Structured grounding verifier, version 2 (docs/AI_COPILOT.md §7).

Version 1 matched every number in an answer against any number in the turn's tool results, by
absolute value. That let a swapped value (Apple's figure attributed to NVIDIA), a reversed sign or
a wrong unit pass. Version 2 binds each claim to its context and checks the binding:

* Evidence is flattened into **facts**: value, unit (fraction, usd, ratio, count), subject (ticker
  and name, or portfolio reference and name), metric family (return, volatility, fall, weight,
  price, ...), period (1D, 1Y, 3Y, 5Y), evidence kind (past result, estimate, hypothetical,
  policy) and the evidence's dates.
* Each **claim** in the answer (a percentage, dollar amount or decimal) is read with its sentence:
  the subjects named in it, the metric words, the period words, an explicit or worded sign
  ("fell 12%"), dates, portfolio references, and whether it is a labelled educational example.
* A claim is **verified** when some fact agrees on value (display precision), unit, sign, and on
  subject, metric family and period when the sentence names them; **derived** when it is the sum
  or difference of two same-family facts; **given** when the person typed it; **example** when the
  sentence is a labelled illustration about no real investment. Otherwise it is **contradicted**
  (a fact of another subject, the opposite sign, the wrong unit or period matches) or
  **unverified** (nothing matches).
* Sentences claiming an action (bought, sold, rebalanced, saved...) and unsupported causal claims
  about market moves ("rose because of ...", which no Quantara tool provides) are flagged.

The service repairs flagged answers: one corrective model turn, then removal of any sentence that
still carries a contradicted, unverified, action or causal issue (listed in the answer details).
Ordinary explanations without figures, and labelled examples, are never rejected.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

from quantara.copilot.evidence import Evidence

_NUM = r"[-−+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?|[-−+]?\d+(?:\.\d+)?"
PERCENT = re.compile(
    rf"(?P<n>{_NUM})\s?(?:%|percent\b|per cent\b|percentage points?\b|points?\b|pp\b|٪)"
)
DOLLAR = re.compile(
    rf"(?:\$|US\$|USD\s?)\s?(?P<n>{_NUM})(?P<s>\s?(?:[kKmMbB]n?|thousand|million|billion)\b)?"
)
DECIMAL = re.compile(r"(?<![\w.$%/:-])(?P<n>[-−+]?\d+\.\d+)(?![\d%\w٪])")
ISO_DATE = re.compile(r"\b(20\d\d|19\d\d)-(\d\d)-(\d\d)\b")
TICKER = re.compile(r"\b[A-Z]{2,5}(?:/USD)?\b")
PORTFOLIO_REF = re.compile(r"\bP\d{1,2}\b")
SENTENCE = re.compile(r"(?<=[.!?؟])\s+(?=[A-Z0-9\"'(\[؀-ۿ*])|\n+")

ACTION = re.compile(
    r"\b(?:I|we)(?:'ve| have| just| already|'ll| will)*\s+(?:already\s+)?"
    r"(?:rebalanced|bought|sold|executed|placed|applied|changed|updated|moved|saved|invested|"
    r"purchased|transferred|switched|traded|reallocated|adjusted)\b"
    r"|\byour (?:portfolio|holdings|allocation) (?:has|have) (?:now )?been "
    r"(?:rebalanced|updated|changed|adjusted|reallocated|saved)\b"
    r"|\b(?:trade|order)s? (?:has|have) been (?:executed|placed)\b"
    r"|قمت\s+(?:بشراء|ببيع|بتعديل|بتنفيذ)",
    re.IGNORECASE,
)
NEGATED_ACTION = re.compile(
    r"\b(?:not|never|n't|cannot|can't|won't|nothing|no changes?)\b", re.IGNORECASE
)
EXAMPLE = re.compile(
    r"\b(?:for example|for instance|e\.g\.|suppose|say you|imagine|hypothetical(?:ly)?|"
    r"illustrat\w*|as an example|let's say|if you (?:invest|save|put|borrow))\b|مثال|مثلاً|مثلا|افترض",
    re.IGNORECASE,
)
CAUSAL = re.compile(
    r"\b(?:because of|due to|driven by|as a result of|thanks to|caused by|on (?:news|reports) of|"
    r"after (?:the )?(?:fed|earnings|announcement|report))\b",
    re.IGNORECASE,
)
MOVE_WORDS = re.compile(
    r"\b(?:rose|rallied|surged|jumped|soared|climbed|gained|fell|dropped|slumped|plunged|"
    r"tumbled|declined|sank|crashed)\b",
    re.IGNORECASE,
)
INTERNAL_CAUSE = re.compile(
    r"\b(?:limit|policy|rule|profile|constraint|correlat\w*|weight|holds?|holding|concentrat\w*|"
    r"diversif\w*|assum\w*|estimate\w*|optimi[sz]\w*|share|exposure|allocation|cash|"
    r"look-through|scenario|model)\b",
    re.IGNORECASE,
)
HEDGE = re.compile(r"\b(?:may|might|could|possibly|perhaps|one possible|not verified)\b", re.I)
NEG_WORDS = re.compile(
    # "lower"/"higher" compare two figures ("lower return (65%)"); they do not give a sign.
    r"\b(?:fell|fall|falls|falling|drop|dropped|drops|declin\w*|lost|loss|losses|down|"
    r"decrease\w*|negative|shrank|slump\w*|plung\w*|tumbl\w*|sank|crash\w*)\b|انخفض|تراجع|خسر",
    re.IGNORECASE,
)
POS_WORDS = re.compile(
    r"\b(?:rose|rise|rises|rising|gain\w*|grew|grow\w*|up|increase\w*|positive|"
    r"rall\w*|surg\w*|jump\w*|climb\w*|soar\w*|returned)\b|ارتفع|زاد|ربح",
    re.IGNORECASE,
)

# metric family -> words that signal it in a sentence
METRIC_WORDS: dict[str, re.Pattern[str]] = {
    "volatility": re.compile(r"\b(?:volatil\w*|swing\w*|ups and downs)\b|تقلب", re.I),
    "fall": re.compile(
        r"\b(?:largest|biggest|worst|deepest|maximum|max)\s+(?:fall|drop|drawdown|decline|loss)|\bdrawdown\b",
        re.I,
    ),
    "sharpe": re.compile(r"\bsharpe\b", re.I),
    "correlation": re.compile(r"\bcorrelat\w*|move(?:d|s)? together|in step\b", re.I),
    "price": re.compile(r"\b(?:price|closed|trad(?:es|ed|ing) at|costs?|last close)\b", re.I),
    "weight": re.compile(
        r"\b(?:of (?:the|this|your) portfolio|weight\w*|allocat\w*|share|held|holds?|in cash|of your money)\b",
        re.I,
    ),
    "return": re.compile(
        r"\b(?:return\w*|gain\w*|perform\w*|grew|rose|fell|up|down|change\w*)\b|عائد", re.I
    ),
    "rate": re.compile(r"\b(?:yield\w*|interest|rate)\b", re.I),
    "limit": re.compile(
        r"\b(?:limit|at most|at least|cap|suggests?|policy|minimum|maximum)\b", re.I
    ),
}
KEY_FAMILY = [
    ("correlation", "correlation"),
    ("sharpe", "sharpe"),
    ("sortino", "sharpe"),
    ("volatil", "volatility"),
    ("swing", "volatility"),
    ("largest_fall", "fall"),
    ("max_drawdown", "fall"),
    ("drawdown", "fall"),
    ("price", "price"),
    ("amount", "price"),
    ("balance", "price"),
    ("payment", "price"),
    ("interest", "price"),
    ("target", "price"),
    ("weight", "weight"),
    ("share_of_risk", "weight"),
    ("share_moved", "weight"),
    ("growth_assets", "weight"),
    ("direct", "weight"),
    ("through_funds", "weight"),
    ("total_known", "weight"),
    ("by_asset_class", "weight"),
    ("unknown", "weight"),
    ("cash_rate", "rate"),
    ("risk_free", "rate"),
    ("_rate", "rate"),
    ("inflation", "rate"),
    ("assumption", "return"),
    ("used", "return"),
    ("history", "return"),
    ("return", "return"),
    ("change", "return"),
    ("contribution", "return"),
    ("impact", "return"),
    ("range_", "return"),
    ("_max", "limit"),
    ("_min", "limit"),
    ("limit", "limit"),
    ("value_for_profile", "limit"),
]
USD_KEYS = (
    "usd",
    "price",
    "amount",
    "balance",
    "payment",
    "principal",
    "target",
    "total_paid",
    "total_interest",
    "total_contributed",
    "growth",
    "monthly",
    "expenses",
    "buying_power",
    "future_cost",
    "saving",
)
COUNT_KEYS = (
    "months",
    "years",
    "checks_run",
    "version",
    "horizon",
    "observations",
    "days",
    "ranked_out_of",
    "number_of_holdings",
    "count",
)
RATIO_KEYS = ("sharpe", "sortino", "correlation", "beta", "diversification_ratio", "matrix")
MAGNITUDE_FAMILIES = {
    "volatility",
    "fall",
    "weight",
    "limit",
    "price",
    "rate",
    "sharpe",
    "correlation",
}
PERIOD_WORDS = [
    (
        re.compile(
            r"\b(?:today|latest session|yesterday|last session|one day|1-day|daily change)\b", re.I
        ),
        "1D",
    ),
    (
        re.compile(
            r"\b(?:past|last|over the|one|1)[ -]?(?:year|12 months)\b|\b1Y\b|\bone-year\b|\b12-month\b",
            re.I,
        ),
        "1Y",
    ),
    (re.compile(r"\b(?:three|3)[ -]?years?\b|\b3Y\b", re.I), "3Y"),
    (re.compile(r"\b(?:five|5)[ -]?years?\b|\b5Y\b", re.I), "5Y"),
]
MAX_POOL = 60


@dataclass(frozen=True)
class Fact:
    value: float
    unit: str  # fraction | usd | ratio | count
    family: str | None
    subjects: frozenset[str]  # tickers, lower-case names, portfolio refs/names
    period: str | None
    evidence: str
    kind: str
    portfolio: str | None


@dataclass
class Claim:
    text: str
    value: float
    kind: str  # percent | dollar | decimal
    sentence: str
    status: str = "unverified"  # verified|derived|given|example|contradicted|unverified
    reason: str | None = None
    evidence: str | None = None


@dataclass
class Issue:
    sentence: str
    reason: str
    kind: str  # contradicted | unverified | action | causal | date


@dataclass
class Report:
    claims: list[Claim] = field(default_factory=list)
    action_claims: list[str] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)

    @property
    def unverified(self) -> list[Claim]:
        return [c for c in self.claims if c.status in ("unverified", "contradicted")]

    @property
    def score(self) -> float | None:
        checked = [c for c in self.claims if c.status not in ("given", "example")]
        if not checked:
            return None
        return 1.0 - sum(c.status in ("unverified", "contradicted") for c in checked) / len(checked)

    def summary(self) -> dict[str, Any]:
        return {
            "claims": len(self.claims),
            "verified": sum(c.status == "verified" for c in self.claims),
            "derived": sum(c.status == "derived" for c in self.claims),
            "given": sum(c.status == "given" for c in self.claims),
            "examples": sum(c.status == "example" for c in self.claims),
            "contradicted": [
                f"{c.text} ({c.reason})" for c in self.claims if c.status == "contradicted"
            ],
            "unverified": [c.text for c in self.claims if c.status == "unverified"],
            "action_claims": self.action_claims,
            "causal_claims": [i.sentence[:120] for i in self.issues if i.kind == "causal"],
            "score": self.score,
        }

    def problems(self) -> list[str]:
        return [f'"{i.sentence[:140]}": {i.reason}' for i in self.issues]


def _num(s: str) -> float:
    return float(s.replace(",", "").replace("−", "-").replace("+", ""))


def _decimals(s: str) -> int:
    return len(s.split(".")[1]) if "." in s else 0


def _unit_for(key: str) -> str:
    k = key.lower()
    if any(x in k for x in RATIO_KEYS):
        return "ratio"
    if any(x in k for x in COUNT_KEYS):
        return "count"
    if any(x in k for x in USD_KEYS):
        return "usd"
    return "fraction"


def _family(keys: list[str]) -> str | None:
    for k in reversed(keys):
        low = k.lower()
        for frag, fam in KEY_FAMILY:
            if frag in low:
                return fam
    return None


def _period(obj: dict[str, Any], inherited: str | None) -> str | None:
    for k in ("lookback", "period"):
        v = obj.get(k)
        if isinstance(v, str) and v in ("1Y", "3Y", "5Y"):
            return v
    return inherited


def _subjects(obj: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for k in ("symbol", "ref", "subject"):
        v = obj.get(k)
        if isinstance(v, str):
            out.add(v.upper())
    for k in ("name", "title"):
        v = obj.get(k)
        if isinstance(v, str) and len(v) >= 3:
            out.add(v.lower())
    return out


def facts_from(evidence: list[Evidence]) -> list[Fact]:
    facts: list[Fact] = []
    for ev in evidence:
        base = set()
        if ev.portfolio_ref:
            base.add(ev.portfolio_ref)
        if len(ev.symbols) == 1:
            base.add(ev.symbols[0].upper())
        _walk(ev.data, [], frozenset(base), None, ev, facts)
    return facts


def _walk(  # noqa: PLR0917
    obj: Any,
    keys: list[str],
    subj: frozenset[str],
    period: str | None,
    ev: Evidence,
    out: list[Fact],
) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, int | float):
        if math.isfinite(obj):
            key = keys[-1] if keys else ""
            unit = _unit_for(".".join(keys[-2:]) if keys else key)
            out.append(
                Fact(
                    float(obj), unit, _family(keys), subj, period, ev.id, ev.kind, ev.portfolio_ref
                )
            )
        return
    if isinstance(obj, dict):
        here = subj | _subjects(obj)
        per = _period(obj, period)
        for k, v in obj.items():
            ks = str(k)
            # dicts keyed by ticker ({"AAPL": 0.55}) bind the ticker as subject
            child = here | {ks.upper()} if ks.isupper() or "/" in ks else here
            _walk(v, [*keys, ks], frozenset(child), per, ev, out)
    elif isinstance(obj, list | tuple):
        for v in obj:
            _walk(v, keys, subj, period, ev, out)


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.split(text) if s and s.strip()]


def _sign(sentence: str, raw: str, start: int) -> int:
    if raw.startswith(("-", "−")):
        return -1
    if raw.startswith("+"):
        return 1
    window = sentence[max(0, start - 40) : start]
    neg, pos = NEG_WORDS.search(window), POS_WORDS.search(window)
    if neg and (not pos or neg.end() > pos.end()):
        return -1
    if pos:
        return 1
    return 0


def _close(a: float, b: float, dp: int) -> bool:
    tol = max(0.5 * 10 ** (-dp) + 1e-9, abs(a) * 0.005)
    return bool(abs(a - b) <= tol)


@dataclass
class Context:
    subjects: dict[str, set[str]]  # mention token -> canonical subject keys
    portfolios: dict[str, str]  # lower name -> ref


def context_from(evidence: list[Evidence]) -> Context:
    """Names and tickers that can be mentioned, from the evidence itself."""
    subjects: dict[str, set[str]] = {}
    portfolios: dict[str, str] = {}

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            sym, name, ref = o.get("symbol"), o.get("name"), o.get("ref")
            if isinstance(sym, str):
                subjects.setdefault(sym.upper(), set()).add(sym.upper())
                if isinstance(name, str):
                    first = re.split(r"[\s,.(]", name.strip())[0].lower()
                    if len(first) >= 4:
                        subjects.setdefault(first, set()).add(sym.upper())
            if isinstance(ref, str) and isinstance(name, str):
                portfolios[name.lower()] = ref
            for k, v in o.items():
                if isinstance(k, str) and (k.isupper() and 2 <= len(k) <= 9):
                    subjects.setdefault(k, set()).add(k)
                walk(v)
        elif isinstance(o, list | tuple):
            for v in o:
                walk(v)

    for ev in evidence:
        walk(ev.data)
        for s in ev.symbols:
            subjects.setdefault(s.upper(), set()).add(s.upper())
    return Context(subjects, portfolios)


def _mentions(sentence: str, ctx: Context) -> tuple[set[str], set[str]]:
    subs: set[str] = set()
    for tok in TICKER.findall(sentence):
        if tok in ctx.subjects:
            subs |= ctx.subjects[tok]
    low = sentence.lower()
    for name, keys in ctx.subjects.items():
        if name.islower() and re.search(rf"\b{re.escape(name)}\b", low):
            subs |= keys
    refs = set(PORTFOLIO_REF.findall(sentence))
    for name, ref in ctx.portfolios.items():
        if name in low:
            refs.add(ref)
    return subs, refs


def _metric_families(sentence: str) -> set[str]:
    fams = {f for f, rx in METRIC_WORDS.items() if rx.search(sentence)}
    # "fell" also reads as a return word; keep "return" only when the sentence names it.
    if "fall" in fams and not re.search(r"\breturn", sentence, re.I):
        fams.discard("return")
    return fams


def _periods(sentence: str) -> set[str]:
    return {p for rx, p in PERIOD_WORDS if rx.search(sentence)}


def _judge(  # noqa: PLR0917 - one check per binding
    claim: Claim, cands: list[tuple[Fact, float]], sentence: str, ctx: Context, sign: int, dp: int
) -> None:
    subs, refs = _mentions(sentence, ctx)
    fams = _metric_families(sentence)
    pers = _periods(sentence)
    value_hits = [(f, sv) for f, sv in cands if _close(abs(claim.value), abs(sv), dp)]
    if not value_hits:
        return
    signed_ok = [
        (f, sv)
        for f, sv in value_hits
        if sign == 0 or (f.family in MAGNITUDE_FAMILIES) or sv == 0 or (sv > 0) == (sign > 0)
    ]
    if not signed_ok:
        claim.status, claim.reason = "contradicted", "the sign is reversed"
        claim.evidence = value_hits[0][0].evidence
        return
    pool = signed_ok
    if refs:
        same_pf = [x for x in pool if x[0].portfolio is None or x[0].portfolio in refs]
        if not same_pf:
            claim.status, claim.reason = (
                "contradicted",
                "this figure belongs to a different portfolio",
            )
            claim.evidence = pool[0][0].evidence
            return
        pool = same_pf
    if subs:
        low = sentence.lower()
        same = [
            x
            for x in pool
            # A subject named literally in the sentence (a sector, fund or company name the
            # mention list does not know) binds the figure too.
            if x[0].subjects & subs or any(len(s) > 3 and s.lower() in low for s in x[0].subjects)
        ]
        if not same:
            other = sorted(
                {
                    s
                    for f, _ in pool
                    for s in f.subjects
                    if s.isupper() and len(s) <= 9 and not PORTFOLIO_REF.fullmatch(s)
                }
            )
            if other:
                claim.status = "contradicted"
                claim.reason = (
                    f"this figure belongs to {', '.join(other[:3])}, not the investment named"
                )
                claim.evidence = pool[0][0].evidence
                return
        else:
            pool = same
    if fams:
        fam_ok = [
            x
            for x in pool
            if x[0].family is None
            or x[0].family in fams
            or (x[0].family == "limit" and "weight" in fams)
        ]
        if not fam_ok:
            claim.status = "unverified"
            claim.reason = f"no matching {'/'.join(sorted(fams))} figure"
            return
        pool = fam_ok
    if pers:
        per_ok = [x for x in pool if x[0].period is None or x[0].period in pers]
        if not per_ok:
            claim.status = "contradicted"
            claim.reason = f"the figure is for {pool[0][0].period}, not {'/'.join(sorted(pers))}"
            claim.evidence = pool[0][0].evidence
            return
        pool = per_ok
    claim.status, claim.evidence = "verified", pool[0][0].evidence


def verify(  # noqa: PLR0912, PLR0915 - one pass over sentences, claim kinds commented
    text: str, evidence: list[Evidence], given: list[float] | None = None
) -> Report:
    facts = facts_from(evidence)
    ctx = context_from(evidence)
    given = given or []
    dates = {s for ev in evidence for s in _strings(ev.data) if ISO_DATE.search(s)} | {
        ev.as_of for ev in evidence if ev.as_of
    }
    date_text = " ".join(d for d in dates if d)
    report = Report()
    frac = [(f, f.value * 100) for f in facts if f.unit == "fraction"]
    ratio_as_pct = [(f, f.value * 100) for f in facts if f.unit == "ratio"]
    raw_frac = [(f, f.value) for f in facts if f.unit == "fraction"]
    usd = [(f, f.value) for f in facts if f.unit in ("usd", "count")]
    plain = [(f, f.value) for f in facts if f.unit in ("ratio", "count", "usd")]

    for sentence in _sentences(text):
        if ACTION.search(sentence) and not NEGATED_ACTION.search(sentence):
            report.action_claims.append(sentence[:160])
            report.issues.append(
                Issue(sentence, "claims an action; Quantara only proposes changes", "action")
            )
        if (
            CAUSAL.search(sentence)
            and MOVE_WORDS.search(sentence)
            and not INTERNAL_CAUSE.search(sentence)
            and not HEDGE.search(sentence)
        ):
            report.issues.append(
                Issue(
                    sentence,
                    "gives a cause for a market move that no Quantara data supports",
                    "causal",
                )
            )
        for m in ISO_DATE.finditer(sentence):
            if m.group(0) not in date_text:
                report.issues.append(
                    Issue(sentence, f"the date {m.group(0)} is not in Quantara's results", "date")
                )
        example = bool(EXAMPLE.search(sentence))
        spans: list[tuple[int, int]] = []

        def taken(a: int, b: int, sp: list[tuple[int, int]] = spans) -> bool:
            return any(a < e and b > s for s, e in sp)

        found: list[tuple[Claim, list[tuple[Fact, float]], int, int, list[tuple[Fact, float]]]] = []
        for m in PERCENT.finditer(sentence):
            raw = m.group("n")
            c = Claim(m.group(0), _num(raw), "percent", sentence)
            found.append(
                (c, frac, _decimals(raw), _sign(sentence, raw, m.start()), raw_frac + ratio_as_pct)
            )
            spans.append(m.span())
        for m in DOLLAR.finditer(sentence):
            if taken(*m.span()):
                continue
            raw = m.group("n")
            suffix = (m.group("s") or "").strip().lower()
            mult = (
                1e3
                if suffix.startswith(("k", "thousand"))
                else 1e6
                if suffix.startswith(("m", "million"))
                else 1e9
                if suffix.startswith(("b", "billion"))
                else 1.0
            )
            c = Claim(m.group(0), _num(raw) * mult, "dollar", sentence)
            found.append(
                (
                    c,
                    usd,
                    _decimals(raw) if mult == 1.0 else -int(math.log10(mult)) + _decimals(raw),
                    _sign(sentence, raw, m.start()),
                    [],
                )
            )
            spans.append(m.span())
        for m in DECIMAL.finditer(sentence):
            if taken(*m.span()):
                continue
            raw = m.group("n")
            c = Claim(raw, _num(raw), "decimal", sentence)
            found.append((c, plain + raw_frac, _decimals(raw), _sign(sentence, raw, m.start()), []))

        for c, cands, dp, sign, wrong_unit in found:
            if any(_close(abs(c.value), abs(g), max(dp, 0)) for g in given):
                c.status = "given"
            else:
                _judge(c, cands, sentence, ctx, sign, max(dp, 0))
                if c.status == "unverified" and c.reason is None:
                    if wrong_unit and any(
                        _close(abs(c.value), abs(v), max(dp, 0)) for _, v in wrong_unit
                    ):
                        c.status, c.reason = (
                            "contradicted",
                            "the unit is wrong (a ratio shown as a percentage, or the reverse)",
                        )
                    elif _derived(c, cands, max(dp, 0)):
                        c.status = "derived"
                    elif example and not _mentions(sentence, ctx)[0]:
                        c.status = "example"
            report.claims.append(c)
            if c.status in ("contradicted", "unverified"):
                report.issues.append(
                    Issue(
                        sentence,
                        f"{c.text}: {c.reason or 'not found in Quantara results'}",
                        c.status,
                    )
                )
    return report


def _derived(c: Claim, cands: list[tuple[Fact, float]], dp: int) -> bool:
    by_family: dict[str | None, list[float]] = {}
    for f, v in cands:
        by_family.setdefault(f.family, []).append(v)
    for vals in by_family.values():
        pool = sorted({round(v, 8) for v in vals}, key=abs)[-MAX_POOL:]
        for a, b in combinations(pool, 2):
            if _close(abs(c.value), abs(a - b), dp) or _close(abs(c.value), abs(a + b), dp):
                return True
    return False


def _strings(o: Any) -> list[str]:
    if isinstance(o, str):
        return [o]
    if isinstance(o, dict):
        return [s for v in o.values() for s in _strings(v)] + [str(k) for k in o]
    if isinstance(o, list | tuple):
        return [s for v in o for s in _strings(v)]
    return []


def repair(text: str, report: Report) -> tuple[str, list[str]]:
    """Remove sentences that still carry an issue. Returns (text, removed sentence notes)."""
    bad = {i.sentence for i in report.issues}
    if not bad:
        return text, []
    removed: list[str] = []
    out_lines = []
    for line in text.split("\n"):
        kept = line
        for s in bad:
            if s and s in kept:
                kept = kept.replace(s, "").strip()
                removed.append(s[:140])
        if kept or not line.strip():
            out_lines.append(kept)
    cleaned = re.sub(r"\n{3,}", "\n\n", "\n".join(out_lines)).strip()
    return cleaned, removed
