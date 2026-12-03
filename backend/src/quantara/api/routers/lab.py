"""Technical / academic area: inference traces, rule bases, policies, "why not" explanations.

Restricted to knowledge engineers, auditors and admins; investors see only plain-language results.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select

from quantara.api.deps import LAB_USERS, DbSession
from quantara.core.errors import ErrorCode, QuantaraError
from quantara.csp.allocation import AllocationSpec, Group, build_csp, solve_allocation
from quantara.csp.core import ALGORITHMS, CSP, SearchOptions, solve
from quantara.csp.examples import australia, four_houses, queens
from quantara.knowledge.engine.core import Rule, WorkingMemory, why_not
from quantara.knowledge.models import InferenceTrace
from quantara.knowledge.policy import load_policy
from quantara.knowledge.rulebase import load_rulebase

router = APIRouter(prefix="/api/v1/lab", tags=["lab"])
RULEBASES = ("risk", "profile")
POLICIES = ("risk_limits", "market", "profile")


class TraceSummary(BaseModel):
    id: uuid.UUID
    subject_type: str
    subject_id: str | None
    engine: str
    rulebase_ref: str
    policy_ref: str | None
    summary: dict[str, Any]
    created_at: datetime


class TraceDetail(TraceSummary):
    trace: dict[str, Any]


class RuleOut(BaseModel):
    id: str
    version: str
    type: str
    category: str
    salience: int
    severity: str
    title: str
    description: str
    rationale: str
    conditions: list[str]
    action: str
    explain: str


class RuleBaseOut(BaseModel):
    name: str
    version: str
    ref: str
    rules: list[RuleOut]


class WhyNotIn(BaseModel):
    trace_id: uuid.UUID
    rule_id: str


def _rule_out(r: Rule) -> RuleOut:
    return RuleOut(
        id=r.id,
        version=r.version,
        type=r.type,
        category=r.category,
        salience=r.salience,
        severity=r.severity,
        title=r.title,
        description=r.description,
        rationale=r.rationale,
        conditions=[str(c) for c in r.conditions],
        action=str(r.action),
        explain=r.explain,
    )


def _summary(t: InferenceTrace) -> dict[str, Any]:
    return {
        "id": t.id,
        "subject_type": t.subject_type,
        "subject_id": t.subject_id,
        "engine": t.engine,
        "rulebase_ref": t.rulebase_ref,
        "policy_ref": t.policy_ref,
        "summary": t.summary,
        "created_at": t.created_at,
    }


def _known(name: str, allowed: tuple[str, ...]) -> str:
    if name not in allowed:
        raise QuantaraError(ErrorCode.NOT_FOUND, f"Unknown name '{name}'.", status=404)
    return name


@router.get("/traces", response_model=list[TraceSummary], dependencies=[Depends(LAB_USERS)])
def list_traces(db: DbSession, limit: int = Query(50, ge=1, le=200)) -> list[TraceSummary]:
    rows = db.scalars(
        select(InferenceTrace).order_by(InferenceTrace.created_at.desc()).limit(limit)
    )
    return [TraceSummary(**_summary(t)) for t in rows]


@router.get("/traces/{trace_id}", response_model=TraceDetail, dependencies=[Depends(LAB_USERS)])
def get_trace(db: DbSession, trace_id: uuid.UUID) -> TraceDetail:
    t = db.get(InferenceTrace, trace_id)
    if t is None:
        raise QuantaraError(ErrorCode.NOT_FOUND, "Trace not found.", status=404)
    return TraceDetail(**_summary(t), trace=t.trace)


@router.post("/why-not", dependencies=[Depends(LAB_USERS)])
def explain_why_not(db: DbSession, body: WhyNotIn) -> dict[str, Any]:
    """Which condition stopped a rule from firing in a recorded run (KR p21)."""
    t = db.get(InferenceTrace, body.trace_id)
    if t is None or t.engine != "forward":
        raise QuantaraError(ErrorCode.NOT_FOUND, "Trace not found.", status=404)
    name = t.rulebase_ref.split("@", 1)[0]
    rb = load_rulebase(_known(name, RULEBASES))
    if rb.ref != t.rulebase_ref:
        raise QuantaraError(
            ErrorCode.KB_VERSION_MISMATCH,
            "The rule base has changed since this trace was recorded.",
            status=409,
        )
    rule = rb.get(body.rule_id)
    if rule is None:
        raise QuantaraError(ErrorCode.NOT_FOUND, "Rule not found.", status=404)
    wm = WorkingMemory.from_trace(t.trace.get("initial_facts", []))
    return why_not(rule, wm)


@router.get("/rulebases/{name}", response_model=RuleBaseOut, dependencies=[Depends(LAB_USERS)])
def get_rulebase(name: str) -> RuleBaseOut:
    rb = load_rulebase(_known(name, RULEBASES))
    return RuleBaseOut(
        name=rb.name, version=rb.version, ref=rb.ref, rules=[_rule_out(r) for r in rb.rules]
    )


@router.get("/policies/{name}", dependencies=[Depends(LAB_USERS)])
def get_policy(name: str) -> dict[str, Any]:
    p = load_policy(_known(name, POLICIES))
    return {"policy_id": p.policy_id, "version": p.version, "ref": p.ref, "data": p.data}


# ── CSP explorer (FR-CSP-01..05) ──────────────────────────────────────


class GroupIn(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    label: str = Field(min_length=1, max_length=80)
    members: list[str] = Field(min_length=1, max_length=25)
    lo: float | None = Field(default=None, ge=0, le=1)
    hi: float | None = Field(default=None, ge=0, le=1)


class AllocationIn(BaseModel):
    assets: list[str] = Field(min_length=1, max_length=25)
    grid: float = 0.05
    upper: dict[str, float] = Field(default_factory=dict)
    lower: dict[str, float] = Field(default_factory=dict)
    min_position: float | None = Field(default=None, gt=0, le=1)
    locked: dict[str, float] = Field(default_factory=dict)
    excluded: list[str] = Field(default_factory=list)
    groups: list[GroupIn] = Field(default_factory=list, max_length=20)
    min_holdings: int | None = Field(default=None, ge=0, le=25)
    max_holdings: int | None = Field(default=None, ge=1, le=25)

    def spec(self) -> AllocationSpec:
        return AllocationSpec(
            assets=tuple(self.assets),
            grid=self.grid,
            upper=self.upper,
            lower=self.lower,
            min_position=self.min_position,
            locked=self.locked,
            excluded=frozenset(self.excluded),
            groups=tuple(Group(g.id, g.label, tuple(g.members), g.lo, g.hi) for g in self.groups),
            min_holdings=self.min_holdings,
            max_holdings=self.max_holdings,
        )


class CspRunIn(BaseModel):
    problem: Literal["four_houses", "australia", "queens", "allocation"]
    n: int = Field(default=4, ge=1, le=12, description="Board size for queens")
    algorithms: list[str] = Field(
        default_factory=lambda: ["A1", "A4", "A5", "A6"], min_length=1, max_length=9
    )
    max_nodes: int = Field(default=50_000, ge=1, le=200_000)
    trace_limit: int = Field(default=500, ge=0, le=5_000)
    seed: int = 0
    allocation: AllocationIn | None = None


class CspResultOut(BaseModel):
    algorithm: str
    label: str
    status: str
    solution: dict[str, int | str] | None
    cost: float | None
    optimal: bool | None
    counters: dict[str, float]
    tree: list[dict[str, Any]]
    tree_truncated: bool
    preprocessing: list[dict[str, Any]]


class CspRunOut(BaseModel):
    problem: str
    variables: list[str]
    domains: dict[str, list[int | str]]
    constraints: list[str]
    results: list[CspResultOut]
    allocation: dict[str, Any] | None = None


def _csp_for(body: CspRunIn) -> CSP:
    if body.problem == "four_houses":
        return four_houses()
    if body.problem == "australia":
        return australia()
    if body.problem == "queens":
        return queens(body.n)
    if body.allocation is None:
        raise QuantaraError(
            ErrorCode.VALIDATION_FAILED, "An allocation problem needs its constraints."
        )
    try:
        return build_csp(body.allocation.spec())
    except ValueError as exc:
        raise QuantaraError(ErrorCode.VALIDATION_FAILED, str(exc)) from exc


@router.post("/csp/run", response_model=CspRunOut, dependencies=[Depends(LAB_USERS)])
def run_csp(body: CspRunIn) -> CspRunOut:
    """Run lecture or allocation CSPs with chosen algorithms (counters and search trees)."""
    unknown = [a for a in body.algorithms if a not in ALGORITHMS]
    if unknown:
        raise QuantaraError(
            ErrorCode.VALIDATION_FAILED, f"Unknown algorithm(s): {', '.join(unknown)}."
        )
    csp = _csp_for(body)
    opts = SearchOptions(max_nodes=body.max_nodes, max_ms=5_000.0, trace_limit=body.trace_limit)
    results = []
    for alg in dict.fromkeys(body.algorithms):
        r = solve(csp, alg, opts, seed=body.seed)
        results.append(
            CspResultOut(
                algorithm=alg,
                label=ALGORITHMS[alg][0],
                status=r.status,
                solution=r.solution,
                cost=r.cost,
                optimal=r.optimal,
                counters={k: float(v) for k, v in asdict(r.counters).items()},
                tree=[asdict(t) for t in r.tree],
                tree_truncated=r.tree_truncated,
                preprocessing=[{"var": v, "removed": vals} for v, vals in r.preprocessing],
            )
        )
    alloc: dict[str, Any] | None = None
    if body.problem == "allocation" and body.allocation is not None:
        a = solve_allocation(body.allocation.spec(), "A5", opts)
        alloc = {
            "status": a.status,
            "message": a.message,
            "weights": a.weights,
            "quick": a.quick,
            "conflict": [{"id": c.id, "label": c.label} for c in a.conflict],
            "relaxations": [asdict(x) for x in a.relaxations],
            "explanation_checks": a.explanation_checks,
        }
    return CspRunOut(
        problem=body.problem,
        variables=csp.variables,
        domains=csp.domains,
        constraints=[c.describe() for c in csp.constraints],
        results=results,
        allocation=alloc,
    )
