"""Production-rule inference engine (docs/INTELLIGENCE_DESIGN.md §3.2-§3.4; KR p18-21, p82-104).

Pure: rules and facts in, conclusions and a full trace out. No I/O, no globals.

- Facts are ground atoms ``pred(a1, ..., an)`` held in working memory (KR p19 short-term memory).
- Rules are condition/action pairs (KR p82): conditions are patterns with variables ``?x``,
  negation-as-failure ``not`` and numeric ``test`` expressions; actions assert a fact.
- Forward chaining runs the match-select-resolve-fire cycle (KR p19, p95) with a configurable
  conflict-resolution strategy: salience (KR p85), specificity (KR p85), severity (KR p89),
  recency and refractoriness ([Ext] OPS5 / Russell & Norvig).
- Meta-rules (KR p84) assert ``suppress(category, subject)`` facts; a rule whose firing would be
  suppressed is recorded as suppressed rather than fired.
- Backward chaining (KR p93, p97-98) proves goals depth-first with unification ([Ext] Russell &
  Norvig ch. 9), caches sub-goals, detects loops and asks for "askable" facts.
- The explanation facility answers "how" (firing chain with evidence) and "why not" (first
  failing condition) (KR p21).
"""

from __future__ import annotations

import ast
import operator
import re
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

Atom = str | float | int | bool
Bindings = dict[str, Atom]
SEVERITY_RANK = {"info": 0, "low": 1, "medium": 2, "high": 3}
_PATTERN = re.compile(r"^\s*([a-z_][a-z0-9_]*)\s*\((.*)\)\s*$")


# ── Facts and patterns ────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Fact:
    predicate: str
    args: tuple[Atom, ...]

    def __str__(self) -> str:
        return f"{self.predicate}({', '.join(_fmt_atom(a) for a in self.args)})"


@dataclass(frozen=True)
class FactRecord:
    fact: Fact
    source: str  # data | analytics | user | policy | rule | default
    order: int  # assertion order (recency)
    derived_by: str | None = None
    evidence: tuple[Atom, ...] = ()


def _fmt_atom(a: Atom) -> str:
    if isinstance(a, float):
        return f"{a:.6g}"
    return str(a)


def _parse_atom(tok: str) -> Atom:
    tok = tok.strip()
    if tok.startswith("?"):
        return tok
    if (tok.startswith('"') and tok.endswith('"')) or (tok.startswith("'") and tok.endswith("'")):
        return tok[1:-1]
    if tok in {"true", "false"}:
        return tok == "true"
    try:
        return int(tok)
    except ValueError:
        pass
    try:
        return float(tok)
    except ValueError:
        return tok


def _split_args(s: str) -> list[str]:
    out, depth, cur, quote = [], 0, [], ""
    for ch in s:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = ""
            continue
        if ch in "\"'":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append("".join(cur))
            cur = []
            continue
        cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur))
    return out


@dataclass(frozen=True)
class Pattern:
    predicate: str
    args: tuple[Atom, ...]  # variables are strings starting with "?"

    @classmethod
    def parse(cls, text: str) -> Pattern:
        m = _PATTERN.match(text)
        if not m:
            msg = f"invalid pattern: {text!r}"
            raise ValueError(msg)
        return cls(m.group(1), tuple(_parse_atom(t) for t in _split_args(m.group(2))))

    @property
    def variables(self) -> set[str]:
        return {a for a in self.args if isinstance(a, str) and a.startswith("?")}

    def substitute(self, b: Mapping[str, Atom]) -> Fact:
        args = tuple(b[a] if isinstance(a, str) and a.startswith("?") else a for a in self.args)
        unbound = [a for a in args if isinstance(a, str) and a.startswith("?")]
        if unbound:
            msg = f"unbound variables {unbound} in {self}"
            raise ValueError(msg)
        return Fact(self.predicate, args)

    def __str__(self) -> str:
        return f"{self.predicate}({', '.join(_fmt_atom(a) for a in self.args)})"


def _equal(a: Atom, b: Atom) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, int | float) and isinstance(b, int | float):
        return float(a) == float(b)
    return a == b


def match(pattern: Pattern, fact: Fact, b: Bindings) -> Bindings | None:
    """One-way pattern matching of a pattern against a ground fact."""
    if pattern.predicate != fact.predicate or len(pattern.args) != len(fact.args):
        return None
    out = dict(b)
    for p, f in zip(pattern.args, fact.args, strict=True):
        if isinstance(p, str) and p.startswith("?"):
            if p == "?_":
                continue
            if p in out:
                if not _equal(out[p], f):
                    return None
            else:
                out[p] = f
        elif not _equal(p, f):
            return None
    return out


# ── Safe test expressions ─────────────────────────────────────────────────────────────────────

_BIN = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_CMP = {
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}
_FUNCS: dict[str, Callable[..., Any]] = {"abs": abs, "min": min, "max": max}


def _compile_test(expr: str) -> ast.Expression:
    tree = ast.parse(expr.replace("?", "v_"), mode="eval")
    for node in ast.walk(tree):
        allowed = (
            ast.Expression,
            ast.BinOp,
            ast.Compare,
            ast.BoolOp,
            ast.UnaryOp,
            ast.Name,
            ast.Constant,
            ast.Load,
            ast.And,
            ast.Or,
            ast.Not,
            ast.USub,
            ast.Call,
            *_BIN,
            *_CMP,
        )
        if not isinstance(node, allowed):
            msg = f"disallowed syntax in test {expr!r}: {type(node).__name__}"
            raise ValueError(msg)
        if isinstance(node, ast.Call) and not (
            isinstance(node.func, ast.Name) and node.func.id in _FUNCS
        ):
            msg = f"only {sorted(_FUNCS)} may be called in tests"
            raise ValueError(msg)
    return tree


def _eval(node: ast.AST, env: Mapping[str, Atom]) -> Any:  # noqa: PLR0911 (one case per node type)
    if isinstance(node, ast.Expression):
        return _eval(node.body, env)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in _FUNCS:
            return _FUNCS[node.id]
        return env[node.id[2:]] if node.id.startswith("v_") else env[node.id]
    if isinstance(node, ast.BinOp):
        return _BIN[type(node.op)](_eval(node.left, env), _eval(node.right, env))
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, env)
        return (not v) if isinstance(node.op, ast.Not) else -v
    if isinstance(node, ast.BoolOp):
        vals = (_eval(v, env) for v in node.values)
        return all(vals) if isinstance(node.op, ast.And) else any(vals)
    if isinstance(node, ast.Compare):
        left = _eval(node.left, env)
        for op, comp in zip(node.ops, node.comparators, strict=True):
            right = _eval(comp, env)
            if not _CMP[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        return _eval(node.func, env)(*(_eval(a, env) for a in node.args))
    msg = f"unsupported node {type(node).__name__}"
    raise ValueError(msg)


@dataclass(frozen=True)
class Test:
    expr: str
    tree: ast.Expression

    @classmethod
    def parse(cls, expr: str) -> Test:
        return cls(expr, _compile_test(expr))

    def holds(self, b: Bindings) -> bool:
        env = {k[1:]: v for k, v in b.items()}
        return bool(_eval(self.tree, env))

    def __str__(self) -> str:
        return self.expr


@dataclass(frozen=True)
class Not:
    pattern: Pattern

    def __str__(self) -> str:
        return f"not {self.pattern}"


Condition = Pattern | Test | Not


# ── Rules ─────────────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Rule:
    id: str
    version: str
    type: Literal["declarative", "procedural", "meta"]
    category: str
    salience: int
    severity: str
    description: str
    rationale: str
    conditions: tuple[Condition, ...]
    action: Pattern  # fact to assert
    subject: str | None = None  # variable naming the asset the conclusion is about
    title: str = ""  # plain-language headline for investors
    explain: str = ""
    advice: str = ""
    evidence: tuple[str, ...] = ()

    @property
    def specificity(self) -> int:
        return len(self.conditions)

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> Rule:
        conds: list[Condition] = []
        for c in d["when"]:
            if isinstance(c, str):
                conds.append(Pattern.parse(c))
            elif "test" in c:
                conds.append(Test.parse(str(c["test"])))
            elif "not" in c:
                conds.append(Not(Pattern.parse(str(c["not"]))))
            else:
                msg = f"{d['id']}: unknown condition {c!r}"
                raise ValueError(msg)
        then = d["then"]
        rule = cls(
            id=str(d["id"]),
            version=str(d.get("version", "1.0.0")),
            type=d.get("type", "declarative"),
            category=str(d.get("category", "general")),
            salience=int(d.get("salience", 0)),
            severity=str(d.get("severity", "info")),
            description=str(d.get("description", "")),
            rationale=str(d.get("rationale", "")).strip(),
            conditions=tuple(conds),
            action=Pattern.parse(str(then["assert"])),
            subject=then.get("subject"),
            explain=str(then.get("explain", "")),
            advice=str(then.get("advice", "")),
            evidence=tuple(then.get("evidence", ())),
            title=str(d.get("title", "")),
        )
        rule.validate()
        return rule

    def validate(self) -> None:
        if self.severity not in SEVERITY_RANK:
            msg = f"{self.id}: unknown severity {self.severity}"
            raise ValueError(msg)
        bound: set[str] = set()
        for c in self.conditions:
            if isinstance(c, Pattern):
                bound |= c.variables
            elif isinstance(c, Test):
                used = set(re.findall(r"\?[a-zA-Z_]\w*", c.expr))
                if used - bound:
                    msg = f"{self.id}: test uses unbound {sorted(used - bound)}"
                    raise ValueError(msg)
        bad_ev = [e for e in self.evidence if not (isinstance(e, str) and e.startswith("?"))]
        if bad_ev or set(self.evidence) - bound:
            msg = f"{self.id}: evidence must name bound variables, got {list(self.evidence)}"
            raise ValueError(msg)
        missing = self.action.variables - bound
        if missing:
            msg = f"{self.id}: action uses unbound {sorted(missing)}"
            raise ValueError(msg)


# ── Working memory ────────────────────────────────────────────────────────────────────────────


class WorkingMemory:
    @classmethod
    def from_trace(cls, initial: Iterable[Mapping[str, Any]]) -> WorkingMemory:
        """Rebuild the initial working memory recorded in a trace (for "why not" questions)."""
        wm = cls()
        for f in initial:
            wm.add(Fact(str(f["predicate"]), tuple(f["args"])), str(f.get("source", "data")))
        return wm

    def __init__(self) -> None:
        self._records: dict[Fact, FactRecord] = {}
        self._by_pred: dict[str, list[Fact]] = {}
        self._counter = 0

    def add(
        self,
        fact: Fact,
        source: str,
        *,
        derived_by: str | None = None,
        evidence: tuple[Atom, ...] = (),
    ) -> bool:
        if fact in self._records:
            return False
        self._counter += 1
        self._records[fact] = FactRecord(fact, source, self._counter, derived_by, evidence)
        self._by_pred.setdefault(fact.predicate, []).append(fact)
        return True

    def facts(self, predicate: str) -> list[Fact]:
        return list(self._by_pred.get(predicate, ()))

    def record(self, fact: Fact) -> FactRecord | None:
        return self._records.get(fact)

    def __contains__(self, fact: object) -> bool:
        return fact in self._records

    def __iter__(self) -> Iterator[FactRecord]:
        return iter(sorted(self._records.values(), key=lambda r: r.order))

    def __len__(self) -> int:
        return len(self._records)


def _solutions(
    conds: Sequence[Condition], wm: WorkingMemory, b: Bindings, used: tuple[Fact, ...] = ()
) -> Iterator[tuple[Bindings, tuple[Fact, ...]]]:
    if not conds:
        yield b, used
        return
    head, rest = conds[0], conds[1:]
    if isinstance(head, Pattern):
        for f in wm.facts(head.predicate):
            nb = match(head, f, b)
            if nb is not None:
                yield from _solutions(rest, wm, nb, (*used, f))
    elif isinstance(head, Not):
        if not any(match(head.pattern, f, b) is not None for f in wm.facts(head.pattern.predicate)):
            yield from _solutions(rest, wm, b, used)
    elif head.holds(b):
        yield from _solutions(rest, wm, b, used)


# ── Forward chaining ──────────────────────────────────────────────────────────────────────────

Strategy = Sequence[Literal["salience", "specificity", "severity", "recency"]]
DEFAULT_STRATEGY: Strategy = ("salience", "specificity", "severity", "recency")


@dataclass(frozen=True)
class Activation:
    rule: Rule
    bindings: Bindings
    facts: tuple[Fact, ...]
    recency: int

    @property
    def key(self) -> tuple[str, tuple[tuple[str, Atom], ...]]:
        return self.rule.id, tuple(sorted(self.bindings.items()))

    def to_json(self) -> dict[str, Any]:
        return {"rule": self.rule.id, "bindings": {k: v for k, v in self.bindings.items()}}


def _sort_key(a: Activation, strategy: Strategy) -> tuple[Any, ...]:
    parts: dict[str, Any] = {
        "salience": a.rule.salience,
        "specificity": a.rule.specificity,
        "severity": SEVERITY_RANK[a.rule.severity],
        "recency": a.recency,
    }
    # deterministic tie-break: rule id, then bindings
    return (*(parts[s] for s in strategy), a.rule.id, str(sorted(a.bindings.items())))


def _reason(win: Activation, runner_up: Activation | None, strategy: Strategy) -> str:
    if runner_up is None:
        return "only candidate"
    labels = {
        "salience": "salience",
        "specificity": "more conditions",
        "severity": "severity",
        "recency": "more recent facts",
    }
    for s in strategy:
        a, b = _sort_key(win, (s,))[0], _sort_key(runner_up, (s,))[0]
        if a != b:
            return f"{labels[s]} {a} > {b} (vs {runner_up.rule.id})"
    return f"tie broken by rule id (vs {runner_up.rule.id})"


@dataclass
class Conclusion:
    rule: Rule
    fact: Fact
    bindings: Bindings
    support: tuple[Fact, ...]
    text: str
    advice: str
    evidence: dict[str, Atom]
    cycle: int
    superseded_by: str | None = None


@dataclass
class ForwardResult:
    conclusions: list[Conclusion]
    suppressed: list[dict[str, Any]]
    trace: dict[str, Any]
    wm: WorkingMemory = field(repr=False)


def format_template(template: str, b: Mapping[str, Atom]) -> str:
    """``{?w:%}`` -> percent with one decimal, ``{?x:.2f}`` -> numeric format, ``{?a}`` -> text."""

    def repl(m: re.Match[str]) -> str:
        var, spec = m.group(1), m.group(2)
        v = b.get(var, m.group(0))
        if spec == "%" and isinstance(v, int | float):
            return f"{v * 100:.1f}%"
        if spec and isinstance(v, int | float):
            return format(v, spec)
        return str(v)

    return re.sub(r"\{(\?[a-zA-Z_]\w*)(?::([^}]+))?\}", repl, template)


def forward_chain(
    rules: Sequence[Rule],
    wm: WorkingMemory,
    *,
    strategy: Strategy = DEFAULT_STRATEGY,
    max_cycles: int = 500,
    clock: Callable[[], float] = time.perf_counter,
) -> ForwardResult:
    t0 = clock()
    initial = [
        {
            "fact": str(r.fact),
            "predicate": r.fact.predicate,
            "args": list(r.fact.args),
            "source": r.source,
        }
        for r in wm
    ]
    fired: set[tuple[str, tuple[tuple[str, Atom], ...]]] = set()  # refractoriness
    cycles: list[dict[str, Any]] = []
    conclusions: list[Conclusion] = []
    suppressed: list[dict[str, Any]] = []
    for n in range(1, max_cycles + 1):
        conflict: list[Activation] = []
        for rule in rules:
            for b, used in _solutions(rule.conditions, wm, {}):
                orders = [r.order for f in used if (r := wm.record(f)) is not None]
                act = Activation(rule, b, used, max(orders, default=0))
                if act.key not in fired:
                    conflict.append(act)
        if not conflict:
            break
        conflict.sort(key=lambda a: _sort_key(a, strategy), reverse=True)
        win = conflict[0]
        fired.add(win.key)
        cycle: dict[str, Any] = {
            "n": n,
            "conflict_set": [a.to_json() for a in conflict],
            "selected": {
                **win.to_json(),
                "reason": _reason(win, conflict[1] if len(conflict) > 1 else None, strategy),
            },
            "derived": [],
            "suppressed": [],
        }
        subject = win.bindings.get(win.rule.subject) if win.rule.subject else None
        blocked = win.rule.type != "meta" and any(
            match(Pattern("suppress", (win.rule.category, s)), f, {}) is not None
            for s in ([subject, "*"] if subject is not None else ["*"])
            for f in wm.facts("suppress")
        )
        if blocked:
            entry = {"rule": win.rule.id, "subject": subject, "reason": "suppressed by meta-rule"}
            cycle["suppressed"].append(entry)
            suppressed.append(entry)
            cycles.append(cycle)
            continue
        fact = win.rule.action.substitute(win.bindings)
        evidence = {e: win.bindings[e] for e in win.rule.evidence if e in win.bindings}
        if wm.add(fact, "rule", derived_by=win.rule.id, evidence=tuple(evidence.values())):
            cycle["derived"].append({"fact": str(fact), "evidence": evidence})
            if win.rule.type != "meta":
                conclusions.append(
                    Conclusion(
                        rule=win.rule,
                        fact=fact,
                        bindings=win.bindings,
                        support=win.facts,
                        text=format_template(win.rule.explain, win.bindings),
                        advice=format_template(win.rule.advice, win.bindings),
                        evidence=evidence,
                        cycle=n,
                    )
                )
        cycles.append(cycle)
    conflicts = _resolve_severity_conflicts(conclusions)
    return ForwardResult(
        conclusions=conclusions,
        suppressed=suppressed,
        trace={
            "engine": "forward",
            "strategy": list(strategy),
            "initial_facts": initial,
            "cycles": cycles,
            "conclusions": [str(c.fact) for c in conclusions if c.superseded_by is None],
            "conflicts": conflicts,
            "duration_ms": round((clock() - t0) * 1000, 3),
        },
        wm=wm,
    )


def _resolve_severity_conflicts(conclusions: list[Conclusion]) -> list[dict[str, Any]]:
    """MR-SEV-01 (KR p89): for the same subject and category keep the most severe finding and
    mark the others superseded (they remain visible in the trace)."""
    out: list[dict[str, Any]] = []
    groups: dict[tuple[str, Atom], list[Conclusion]] = {}
    for c in conclusions:
        if c.rule.subject:
            groups.setdefault((c.rule.category, c.bindings[c.rule.subject]), []).append(c)
    for (cat, subj), items in groups.items():
        if len(items) < 2:
            continue
        items.sort(key=lambda c: SEVERITY_RANK[c.rule.severity], reverse=True)
        for loser in items[1:]:
            loser.superseded_by = items[0].rule.id
            out.append(
                {
                    "category": cat,
                    "subject": subj,
                    "kept": items[0].rule.id,
                    "superseded": loser.rule.id,
                }
            )
    return out


# ── Explanation: "why not" ────────────────────────────────────────────────────────────────────


def why_not(rule: Rule, wm: WorkingMemory, partial: Bindings | None = None) -> dict[str, Any]:
    """Report the first condition that blocks ``rule`` (KR p21 explanation facility)."""
    best: tuple[int, Bindings] = (-1, dict(partial or {}))

    def walk(i: int, b: Bindings) -> bool:
        nonlocal best
        if i > best[0]:
            best = (i, b)
        if i == len(rule.conditions):
            return True
        c = rule.conditions[i]
        if isinstance(c, Pattern):
            return any(
                walk(i + 1, nb) for f in wm.facts(c.predicate) if (nb := match(c, f, b)) is not None
            )
        if isinstance(c, Not):
            ok = not any(match(c.pattern, f, b) is not None for f in wm.facts(c.pattern.predicate))
            return walk(i + 1, b) if ok else False
        return walk(i + 1, b) if c.holds(b) else False

    if walk(0, dict(partial or {})):
        return {"rule": rule.id, "would_fire": True}
    i, b = best
    cond = rule.conditions[i]
    return {
        "rule": rule.id,
        "would_fire": False,
        "failed_condition": str(cond),
        "position": i + 1,
        "bindings": b,
    }


# ── Backward chaining ─────────────────────────────────────────────────────────────────────────


@dataclass
class Proof:
    goal: str
    status: Literal["fact", "rule", "asked", "failed", "needs_input"]
    rule: str | None = None
    bindings: Bindings = field(default_factory=dict)
    children: list[Proof] = field(default_factory=list)
    reason: str = ""

    def to_json(self) -> dict[str, Any]:
        return {
            "goal": self.goal,
            "status": self.status,
            "rule": self.rule,
            "bindings": self.bindings,
            "reason": self.reason,
            "children": [c.to_json() for c in self.children],
        }


@dataclass
class BackwardResult:
    proved: bool
    bindings: Bindings
    proof: Proof
    questions: list[dict[str, Any]]  # askable goals that are still unanswered


def _rename(rule: Rule, depth: int) -> Rule:
    def ren(a: Atom) -> Atom:
        return f"{a}_{depth}" if isinstance(a, str) and a.startswith("?") else a

    def ren_p(p: Pattern) -> Pattern:
        return Pattern(p.predicate, tuple(ren(a) for a in p.args))

    conds: list[Condition] = []
    for c in rule.conditions:
        if isinstance(c, Pattern):
            conds.append(ren_p(c))
        elif isinstance(c, Not):
            conds.append(Not(ren_p(c.pattern)))
        else:
            conds.append(Test.parse(re.sub(r"(\?[a-zA-Z_]\w*)", rf"\1_{depth}", c.expr)))
    return Rule(**{**rule.__dict__, "conditions": tuple(conds), "action": ren_p(rule.action)})


def _walk(a: Atom, b: Bindings) -> Atom:
    while isinstance(a, str) and a.startswith("?") and a in b:
        a = b[a]
    return a


def unify(x: Pattern, y: Pattern, b: Bindings) -> Bindings | None:
    """Unification of two patterns (variables on both sides) [Ext: Russell & Norvig ch. 9]."""
    if x.predicate != y.predicate or len(x.args) != len(y.args):
        return None
    out = dict(b)
    for raw_p, raw_q in zip(x.args, y.args, strict=True):
        p, q = _walk(raw_p, out), _walk(raw_q, out)
        p_var = isinstance(p, str) and p.startswith("?")
        q_var = isinstance(q, str) and q.startswith("?")
        if p_var and q_var and p == q:
            continue
        if p_var:
            out[str(p)] = q
        elif q_var:
            out[str(q)] = p
        elif not _equal(p, q):
            return None
    return out


def _resolve(p: Pattern, b: Bindings) -> Pattern:
    return Pattern(p.predicate, tuple(_walk(a, b) for a in p.args))


def backward_chain(
    goal: Pattern,
    rules: Sequence[Rule],
    wm: WorkingMemory,
    *,
    askable: Iterable[str] = (),
    max_depth: int = 25,
) -> BackwardResult:
    """Prove ``goal``. Rules are tried in salience order; the first proof wins."""
    ask = set(askable)
    questions: list[dict[str, Any]] = []
    ordered = sorted(rules, key=lambda r: (-r.salience, r.id))

    def prove(
        g: Pattern, b: Bindings, depth: int, stack: tuple[str, ...], chain: tuple[str, ...]
    ) -> Iterator[tuple[Bindings, Proof]]:
        gr = _resolve(g, b)
        key = str(gr)
        if depth > max_depth or key in stack:
            return
        for f in wm.facts(gr.predicate):
            merged = unify(gr, Pattern(f.predicate, f.args), b)
            if merged is not None:
                yield merged, Proof(str(f), "fact")
        if gr.predicate in ask:
            # An askable fact is identified by its predicate and first argument (the question).
            # If the question has been answered, other values simply fail; otherwise record the
            # question with the rule chain that needs it ("why is this needed?", KR p21) and keep
            # searching alternatives.
            qid = gr.args[0] if gr.args else None
            answered = any(f.args[:1] == (qid,) for f in wm.facts(gr.predicate))
            if not answered and not any(q["question"] == qid for q in questions):
                questions.append({"goal": key, "question": qid, "why": list(chain)})
            return
        for rule in ordered:
            if rule.action.predicate != gr.predicate:
                continue
            r = _rename(rule, depth)
            nb = unify(r.action, gr, b)
            if nb is None:
                continue
            yield from prove_all(
                list(r.conditions), nb, depth + 1, (*stack, key), (*chain, rule.id), r, gr
            )

    def prove_all(  # noqa: PLR0917 (recursive helper carrying search state)
        conds: list[Condition],
        b: Bindings,
        depth: int,
        stack: tuple[str, ...],
        chain: tuple[str, ...],
        rule: Rule,
        goal_p: Pattern,
        kids: tuple[Proof, ...] = (),
    ) -> Iterator[tuple[Bindings, Proof]]:
        if not conds:
            yield b, Proof(str(_resolve(goal_p, b)), "rule", rule=rule.id, children=list(kids))
            return
        head, rest = conds[0], conds[1:]
        if isinstance(head, Pattern):
            for nb, pr in prove(head, b, depth, stack, chain):
                yield from prove_all(rest, nb, depth, stack, chain, rule, goal_p, (*kids, pr))
        elif isinstance(head, Not):
            p = _resolve(head.pattern, b)
            if not any(True for _ in prove(p, b, depth, stack, chain)):
                yield from prove_all(rest, b, depth, stack, chain, rule, goal_p, kids)
        else:
            env = {k: _walk(v, b) for k, v in b.items()}
            try:
                ok = head.holds(env)
            except KeyError:
                ok = False
            if ok:
                yield from prove_all(rest, b, depth, stack, chain, rule, goal_p, kids)

    for b, proof in prove(goal, {}, 0, (), ()):
        resolved = {v: _walk(v, b) for v in goal.variables}
        return BackwardResult(True, resolved, proof, questions)
    if questions:
        reason = "needs more information: " + ", ".join(str(q["question"]) for q in questions)
        return BackwardResult(False, {}, Proof(str(goal), "needs_input", reason=reason), questions)
    return BackwardResult(
        False, {}, Proof(str(goal), "failed", reason="no rule or fact proves it"), questions
    )
