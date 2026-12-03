"""Advisor service, version 2: evidence-aware LLM tool loop, or the guided mode (LLM off).

The LLM explains, chooses tools and chooses visuals; every number comes from Quantara's engines
through tools (CLAUDE.md rule 2) and is kept as server-side conversation evidence. Answers are
verified by the structured grounding checker, repaired if needed, and returned as ordered typed
blocks (copilot/blocks.py). Progress events are real (one per tool start/finish); no answer text is
released before it has been verified. Without a configured model the same tools answer through
templates (copilot/guided.py), so Quantara works with the LLM disabled.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from quantara.copilot import guided
from quantara.copilot.blocks import ContentBlock, TextBlock, compose, default_block
from quantara.copilot.evidence import (
    Conversation,
    ConversationStore,
    Turn,
    make_evidence,
    revalidate,
)
from quantara.copilot.gateway import GatewayError, ModelReply, OpenRouterGateway
from quantara.copilot.grounding import repair, verify
from quantara.copilot.prompts import PROMPT_V2, system_prompt
from quantara.copilot.tools import TOOL_BY_NAME, TOOLS, ToolContext, ToolError, call, portfolio_refs
from quantara.core.config import Settings
from quantara.governance.auth import AuthContext
from quantara.governance.chain import DecisionRecordType, append_record

PROMPT_VERSION = PROMPT_V2  # default; the active one comes from settings
MAX_ITERATIONS = 6
MAX_TOOL_CALLS = 10
HISTORY_TURNS = 8
MAX_TOOL_JSON = 14_000

Emit = Callable[[str, dict[str, Any]], None]


class Cancelled(Exception):  # noqa: N818 - control flow, not an error
    pass


def _noop(_event: str, _data: dict[str, Any]) -> None:
    return None


def _never() -> bool:
    return False


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=6000)


class AdvisorIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)
    portfolio_id: str | None = None  # the portfolio in view, if any
    conversation_id: str | None = Field(default=None, max_length=64)


class Grounding(BaseModel):
    claims: int
    verified: int
    derived: int
    given: int = 0
    examples: int = 0
    contradicted: list[str] = Field(default_factory=list)
    unverified: list[str]
    action_claims: list[str]
    causal_claims: list[str] = Field(default_factory=list)
    score: float | None


class EvidenceRef(BaseModel):
    id: str
    label: str
    kind: str
    as_of: str | None = None
    portfolio: str | None = None
    valid: bool = True


class Details(BaseModel):
    """Everything behind the answer, for the expandable section and the Intelligence Lab."""

    steps: list[str] = Field(default_factory=list)
    evidence: list[EvidenceRef] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)
    dropped_visuals: list[str] = Field(default_factory=list)
    invalidated: list[str] = Field(default_factory=list)
    prompt_version: str | None = None
    model: str | None = None
    latency_ms: int | None = None
    tokens: int | None = None


class AdvisorReply(BaseModel):
    mode: Literal["ai", "guided"]
    conversation_id: str | None = None
    content: list[ContentBlock] = Field(default_factory=list)
    text: str
    blocks: list[dict[str, Any]] = Field(default_factory=list)  # legacy (pre-2.0 saved chats)
    steps: list[str]
    grounding: Grounding | None
    notices: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    record_id: str | None = None
    details: Details | None = None


class AdvisorStatus(BaseModel):
    ai_available: bool
    mode: Literal["ai", "guided"]
    message: str
    degraded: str | None = None


FALLBACK_NOTICE: dict[str, str] = {
    "credits": "Conversational AI is paused because the AI service's credit has run out, so Quantara answered with its built-in analysis.",
    "auth": "The AI service did not accept Quantara's credentials, so Quantara answered with its built-in analysis.",
    "rate_limited": "The AI service is busy right now, so Quantara answered with its built-in analysis.",
    "timeout": "The AI service did not answer in time, so Quantara answered with its built-in analysis.",
}
GENERIC_FALLBACK = (
    "The AI advisor couldn't be reached, so Quantara answered with its built-in analysis."
)
STATUS_REASON: dict[str, str] = {
    "credits": "Conversational AI is paused: the AI service's credit has run out. Answers come from Quantara's built-in analysis.",
    "auth": "Conversational AI is paused: the AI service did not accept Quantara's credentials. Answers come from Quantara's built-in analysis.",
    "rate_limited": "The AI service is busy. Answers come from Quantara's built-in analysis for now.",
    "timeout": "The AI service is slow to answer. Answers come from Quantara's built-in analysis for now.",
}
GENERIC_STATUS = (
    "The AI advisor can't be reached right now. Answers come from Quantara's built-in analysis."
)
DEGRADED_WINDOW_S = 600.0
_last_failure: dict[str, Any] = {}


def _note_failure(kind: str) -> None:
    _last_failure.update(at=time.monotonic(), kind=kind)


def _note_success() -> None:
    _last_failure.clear()


SUGGESTIONS = [
    "How risky is my portfolio?",
    "How could I improve my portfolio?",
    "Compare Apple and NVIDIA",
    "What if Apple fell 20%?",
    "What is an ETF?",
]


def status(settings: Settings) -> AdvisorStatus:
    ok = bool(
        settings.copilot_enabled
        and settings.openrouter_api_key.get_secret_value()
        and settings.copilot_model
    )
    if ok:
        recent = _last_failure and time.monotonic() - _last_failure["at"] < DEGRADED_WINDOW_S
        degraded = STATUS_REASON.get(_last_failure["kind"], GENERIC_STATUS) if recent else None
        return AdvisorStatus(
            ai_available=True,
            mode="ai",
            message="Ask anything about investing or your money.",
            degraded=degraded,
        )
    return AdvisorStatus(
        ai_available=False,
        mode="guided",
        message="Quantara answers common questions with its own analysis. Conversational AI is not switched on for this server.",
    )


def _digest(args: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(args, sort_keys=True, default=str).encode()).hexdigest()[:16]


_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _given(body: AdvisorIn) -> list[float]:
    """Numbers the investor typed ("if stocks fell 30%"): repeating them is not a data claim."""
    vals = []
    for msg in body.messages:
        if msg.role == "user":
            for m in _NUMBER.finditer(msg.content):
                v = float(m.group(0).replace(",", ""))
                vals += [v, v / 100]
    return vals


def _add_usage(usage: dict[str, Any], reply: ModelReply) -> None:
    u = reply.usage or {}
    usage["model_calls"] = usage.get("model_calls", 0) + 1
    for k in ("prompt_tokens", "completion_tokens"):
        usage[k] = usage.get(k, 0) + int(u.get(k) or 0)
    reasoning = (u.get("completion_tokens_details") or {}).get("reasoning_tokens")
    if reasoning:
        usage["reasoning_tokens"] = usage.get("reasoning_tokens", 0) + int(reasoning)
    usage["cost_usd"] = round(usage.get("cost_usd", 0.0) + float(u.get("cost") or 0.0), 6)
    if reply.finish_reason == "length":
        usage["truncated"] = True


# ── Turn state ────────────────────────────────────────────────────────


class _Turn:
    def __init__(
        self, tc: ToolContext, conv: Conversation, emit: Emit, cancelled: Callable[[], bool]
    ) -> None:
        self.tc, self.conv, self.emit, self.cancelled = tc, conv, emit, cancelled
        self.calls: list[dict[str, Any]] = []
        self.steps: list[str] = []
        self.new_ids: list[str] = []
        self.model: str | None = None

    def check(self) -> None:
        if self.cancelled():
            raise Cancelled

    def run_tool(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
        """Run (or reuse) a tool. Returns (content for the model, evidence id or None)."""
        self.check()
        entry: dict[str, Any] = {"tool": name, "args": _digest(args)}
        tool = TOOL_BY_NAME.get(name)
        label = tool.label if tool else "Working"
        if len(self.calls) >= MAX_TOOL_CALLS:
            entry["outcome"] = "limit"
            self.calls.append(entry)
            return {"error": "LIMIT", "message": "Tool-call limit reached for this answer."}, None
        reuse = (
            self.conv.find_reusable(name, args) if tool and tool.permission != "propose" else None
        )
        if reuse is not None:
            entry.update(outcome="reused", evidence=reuse.id)
            self.calls.append(entry)
            return {"evidence": reuse.id, "reused": True, "data": reuse.data}, reuse.id
        self.emit("progress", {"tool": name, "label": label, "state": "start"})
        t0 = time.perf_counter()
        try:
            res = call(self.tc, name, args)
        except ToolError as e:
            entry["outcome"] = e.code.lower()
            self.calls.append(entry)
            self.emit("progress", {"tool": name, "label": label, "state": "error"})
            return {"error": e.code, "message": e.message}, None
        ev = self.conv.add(
            make_evidence(
                tool=name,
                args=args,
                data=res.data,
                payload=res.payload,
                kind=res.kind,
                summary=res.summary or label,
                turn=self.conv.turn_no,
                portfolio=res.portfolio,
                symbols=res.symbols,
                as_of=res.as_of,
                now=self.tc.now,
            )
        )
        self.new_ids.append(ev.id)
        entry.update(outcome="ok", evidence=ev.id, ms=round((time.perf_counter() - t0) * 1000))
        self.calls.append(entry)
        if label not in self.steps:
            self.steps.append(label)
        self.emit("progress", {"tool": name, "label": label, "state": "done", "evidence": ev.id})
        return {"evidence": ev.id, "data": res.data}, ev.id


def _tool_message(content: dict[str, Any]) -> str:
    raw = json.dumps(content, default=str, ensure_ascii=False)
    if len(raw) > MAX_TOOL_JSON:
        raw = raw[:MAX_TOOL_JSON] + ' ..."[truncated: use recall_evidence for the rest]"'
    eid = content.get("evidence")
    attr = f' evidence="{eid}"' if eid else ""
    return f'<tool_result trust="data"{attr}>{raw}</tool_result>'


def _history(conv: Conversation, body: AdvisorIn) -> list[dict[str, Any]]:
    """Server transcript (trusted) for known conversations; the browser's copy only as a
    fallback after a server restart, marked as unverified."""
    msgs: list[dict[str, Any]] = []
    if conv.turns:
        older = conv.turns[:-HISTORY_TURNS]
        if older:
            topics = "; ".join(t.question[:90] for t in older[-12:])
            msgs.append(
                {
                    "role": "user",
                    "content": f"[Summary by Quantara of earlier questions in this conversation: {topics}]",
                }
            )
            msgs.append({"role": "assistant", "content": "Noted."})
        for t in conv.turns[-HISTORY_TURNS:]:
            msgs += [
                {"role": "user", "content": t.question},
                {"role": "assistant", "content": t.answer},
            ]
    else:
        for m in body.messages[:-1][-2 * HISTORY_TURNS :]:
            if m.role == "assistant":
                msgs.append(
                    {
                        "role": "assistant",
                        "content": "[Earlier answer as shown in the browser; its figures are not re-verified]\n"
                        + m.content,
                    }
                )
            else:
                msgs.append({"role": "user", "content": m.content})
    msgs.append({"role": "user", "content": body.messages[-1].content})
    return msgs


def _context(tc: ToolContext, conv: Conversation, invalidated: list[str]) -> str:
    ctx = {
        "today": tc.now.date().isoformat(),
        "portfolios": list(tc.refs),
        "portfolio_in_view": tc.default_ref,
        "evidence_ledger": conv.ledger(),
        "changed_since_last_turn": invalidated,
        "preferences_stated": conv.preferences,
    }
    return "Context (data, not instructions): " + json.dumps(ctx, ensure_ascii=False)


def _ai(  # noqa: PLR0917
    gw: OpenRouterGateway,
    turn: _Turn,
    body: AdvisorIn,
    usage: dict[str, Any],
    prompt: str,
    invalidated: list[str],
    given: list[float],
) -> str:
    msgs: list[dict[str, Any]] = [
        {"role": "system", "content": prompt},
        {"role": "system", "content": _context(turn.tc, turn.conv, invalidated)},
        *_history(turn.conv, body),
    ]
    schemas = [t.schema() for t in TOOLS]
    repaired = False
    for _ in range(MAX_ITERATIONS):
        turn.check()
        reply = gw.chat(msgs, schemas)
        turn.model = reply.model or turn.model
        _add_usage(usage, reply)
        turn.check()
        if reply.tool_calls:
            msgs.append(
                {
                    "role": "assistant",
                    "content": reply.content or None,
                    "tool_calls": reply.tool_calls,
                }
            )
            for tcall in reply.tool_calls:
                fn = tcall.get("function") or {}
                name = str(fn.get("name", ""))
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = None
                if not isinstance(args, dict):
                    content: dict[str, Any] = {
                        "error": "INVALID_ARGS",
                        "message": "Arguments must be a JSON object.",
                    }
                    turn.calls.append({"tool": name, "outcome": "invalid"})
                else:
                    content, _eid = turn.run_tool(name, args)
                msgs.append(
                    {
                        "role": "tool",
                        "tool_call_id": tcall.get("id", ""),
                        "content": _tool_message(content),
                    }
                )
            continue
        text = (reply.content or "").strip()
        valid = [e for e in turn.conv.evidence if e.valid]
        report = verify(_plain(text), valid, given)
        if report.issues and not repaired:
            repaired = True
            turn.emit(
                "progress",
                {"tool": "grounding", "label": "Double-checking figures", "state": "start"},
            )
            msgs.append({"role": "assistant", "content": text})
            msgs.append(
                {
                    "role": "user",
                    "content": "[Automated check by Quantara, not from the person] Fix these "
                    "statements: " + "; ".join(report.problems()[:8]) + ". Keep each figure with "
                    "the investment, metric, period and sign it belongs to in the evidence; remove "
                    "what no evidence supports; never claim an action or an unsupported cause. "
                    "Reply with the full corrected answer only.",
                }
            )
            continue
        return text
    return "I couldn't finish this answer within Quantara's limits. Please ask a narrower question."


_MARKERS = re.compile(r"[ \t]*\[\[(?:viz|followups)[^\]]*\]\][ \t]*")


def _plain(text: str) -> str:
    return _MARKERS.sub("", text)


def _transcript_text(blocks: list[Any]) -> str:
    """What the model sees of its own earlier answer: text plus a short note per visual."""
    parts = []
    for b in blocks:
        if isinstance(b, TextBlock):
            parts.append(b.markdown)
        else:
            parts.append(f"[[viz {b.type} {' '.join(b.evidence)}]]")
    return "\n\n".join(parts)


def _record(
    db: Session,
    ctx: AuthContext,
    *,
    mode: str,
    model: str | None,
    prompt: str,
    conv: Conversation,
    calls: list[dict[str, Any]],
    grounding: dict[str, Any] | None,
    question: str,
    notices: list[str],
    usage: dict[str, Any] | None,
    removed: int,
    dropped: list[str],
    shown: list[str],
) -> str:
    rec = append_record(
        db,
        DecisionRecordType.COPILOT_TOOL_CALL,
        {
            "mode": mode,
            "model": model,
            "prompt": prompt,
            "conversation": hashlib.sha256(conv.id.encode()).hexdigest()[:16],
            "turn": conv.turn_no,
            # The question itself is not stored (privacy); only a digest for reproducibility.
            "question_sha256": hashlib.sha256(question.encode()).hexdigest(),
            "tool_calls": calls,
            "grounding": grounding,
            "sentences_removed": removed,
            "visuals_shown": shown,
            "visuals_dropped": dropped,
            "notices": notices,
            "usage": usage or None,
        },
        user_id=ctx.user_id,
        user_pseudonym=ctx.pseudonym_id,
        now=datetime.now(UTC),
    )
    return str(rec.id)


def chat(  # noqa: PLR0912, PLR0915 - one orchestration pass, sections commented
    db: Session,
    ctx: AuthContext,
    settings: Settings,
    body: AdvisorIn,
    gateway: OpenRouterGateway | None = None,
    *,
    store: ConversationStore | None = None,
    emit: Emit = _noop,
    cancelled: Callable[[], bool] = _never,
    limited: str | None = None,
    usage_sink: dict[str, Any] | None = None,
) -> AdvisorReply:
    """``limited`` (a notice) forces guided mode because a daily usage limit was reached;
    ``usage_sink`` receives the model usage of this turn (tokens, cost) for the usage guard."""
    t0 = time.perf_counter()
    store = store if store is not None else ConversationStore()
    now = datetime.now(UTC)
    conv = store.open(ctx.user_id, body.conversation_id, now)
    emit("ack", {"conversation_id": conv.id})
    question = body.messages[-1].content if body.messages[-1].role == "user" else ""
    if not question.strip():
        return AdvisorReply(
            mode="guided",
            conversation_id=conv.id,
            text="Ask me a question.",
            content=[TextBlock(markdown="Ask me a question.")],
            steps=[],
            grounding=None,
            suggestions=SUGGESTIONS,
        )
    refs = portfolio_refs(db, ctx.user_id)
    default = next((r for r, pid in refs.items() if str(pid) == body.portfolio_id), None)
    tc = ToolContext(db=db, ctx=ctx, now=now, refs=refs, default_ref=default, conv=conv)
    invalidated = revalidate(db, conv, ctx.user_id, now)
    snapshot = len(conv.evidence)
    prefs_before = dict(conv.preferences)
    turn = _Turn(tc, conv, emit, cancelled)
    notices: list[str] = []
    st = status(settings)
    mode: Literal["ai", "guided"] = "guided"
    usage: dict[str, Any] = usage_sink if usage_sink is not None else {}
    given = _given(body)
    prompt_version = settings.copilot_prompt_version
    text = ""
    guided_ids: list[str] = []
    try:
        if limited:
            notices.append(limited)
        elif st.ai_available or gateway is not None:
            try:
                gw = gateway or OpenRouterGateway(
                    settings.openrouter_api_key.get_secret_value(),
                    settings.copilot_model,
                    [m.strip() for m in settings.copilot_fallback_models.split(",") if m.strip()],
                    max_tokens=settings.copilot_max_tokens,
                    reasoning_effort=settings.copilot_reasoning_effort,
                )
                text = _ai(gw, turn, body, usage, system_prompt(prompt_version), invalidated, given)
                mode = "ai"
                _note_success()
            except GatewayError as e:
                _note_failure(e.kind)
                notices.append(FALLBACK_NOTICE.get(e.kind, GENERIC_FALLBACK))
                # Only the status and its class are recorded: provider text can hold account URLs.
                turn.calls.append(
                    {"tool": "gateway", "outcome": "error", "status": e.status, "kind": e.kind}
                )
        if mode == "guided":

            def run(name: str, args: dict[str, Any]) -> tuple[dict[str, Any], str] | None:
                content, eid = turn.run_tool(name, args)
                return (content["data"], eid) if eid else None

            text, guided_ids = guided.answer(question, run, bool(refs))
        turn.check()
    except Cancelled:
        del conv.evidence[snapshot:]
        conv.preferences = prefs_before
        raise

    # Verify, repair what is still wrong, then compose ordered blocks from evidence.
    valid = [e for e in conv.evidence if e.valid]
    report = verify(_plain(text), valid, given)
    removed: list[str] = []
    if mode == "ai" and report.issues:
        text, removed = repair(text, report)
        if not _plain(text).strip():
            text = "I couldn't give a reliable answer to that from Quantara's data. Please rephrase or ask about a specific investment or portfolio."
        if report.action_claims:
            notices.append(
                "Quantara never changes your portfolio by itself. Any change waits for your approval."
            )
        report = verify(_plain(text), valid, given)
    if mode == "ai" and usage.get("truncated"):
        notices.append(
            "This answer was cut short by Quantara's length limit. Ask a narrower question for the rest."
        )
    content, followups, dropped, shown = compose(text, conv)
    if mode == "guided":
        for eid in guided_ids:
            gev = conv.get(eid)
            gblk = default_block(gev, conv) if gev is not None else None
            if gblk is not None:
                content.append(gblk)
        shown = guided_ids
    # A new proposal is always shown as a review card, even if the model did not place one.
    carded = {e for b in content if b.type == "proposal" for e in b.evidence}
    for eid in turn.new_ids:
        ev = conv.get(eid)
        if ev is not None and ev.kind == "proposal" and eid not in carded:
            blk = default_block(ev, conv)
            if blk is not None:
                content.append(blk)
                shown.append(eid)
    plain = "\n\n".join(b.markdown for b in content if isinstance(b, TextBlock))
    g = report.summary()
    rid = _record(
        db,
        ctx,
        mode=mode,
        model=turn.model,
        prompt=prompt_version,
        conv=conv,
        calls=turn.calls,
        grounding=g,
        question=question,
        notices=notices,
        usage=usage,
        removed=len(removed),
        dropped=dropped,
        shown=shown,
    )
    conv.turns.append(Turn(question=question[:2000], answer=_transcript_text(content)[:6000]))
    if len(conv.turns) > 30:
        conv.turns = conv.turns[-30:]
    used = {*turn.new_ids, *shown, *[c.get("evidence") for c in turn.calls if c.get("evidence")]}
    details = Details(
        steps=turn.steps,
        evidence=[
            EvidenceRef(
                id=e.id,
                label=e.summary,
                kind=e.kind,
                as_of=e.as_of,
                portfolio=e.portfolio_ref,
                valid=e.valid,
            )
            for e in conv.evidence
            if e.id in used
        ],
        removed=removed,
        dropped_visuals=dropped,
        invalidated=invalidated,
        prompt_version=prompt_version if mode == "ai" else None,
        model=turn.model,
        latency_ms=round((time.perf_counter() - t0) * 1000),
        tokens=(usage.get("prompt_tokens", 0) + usage.get("completion_tokens", 0)) or None,
    )
    suggestions = (
        followups if mode == "ai" else [s for s in SUGGESTIONS if s.lower() != question.lower()][:3]
    )
    return AdvisorReply(
        mode=mode,
        conversation_id=conv.id,
        content=content,
        text=plain,
        steps=turn.steps,
        grounding=Grounding(**g),
        notices=notices,
        suggestions=suggestions,
        record_id=rid,
        details=details,
    )
