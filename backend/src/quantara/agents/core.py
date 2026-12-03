"""Agent descriptors, typed messages and the blackboard (INTELLIGENCE_DESIGN §2).

Course anchors: Intelligent Agents deck p7 (agentic loop), p8 (IDSS layers), p9 (multi-agent),
p27–33 (PEAS), p34–40 (environment types), p51–84 (architectures). Scenario and Explanation
are services, not agents (ADR-008): they have no goal, state or policy of their own.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Performative = Literal["inform", "request", "propose", "refuse"]


@dataclass(frozen=True)
class AgentSpec:
    key: str
    name: str
    plain_name: str  # investor-facing label
    architecture: str
    anchors: str
    performance: tuple[str, ...]
    environment: str
    actuators: tuple[str, ...]
    sensors: tuple[str, ...]
    environment_type: dict[str, str]
    learning: str
    oversight: str


SPECS: tuple[AgentSpec, ...] = (
    AgentSpec(
        key="ORCH",
        name="Orchestrator",
        plain_name="Coordinator",
        architecture="BDI deliberative coordinator over a blackboard (hybrid)",
        anchors="AG p80–84 (BDI), p93–95 (hybrid), p10 (HITL)",
        performance=("plans completed", "approval gate never bypassed", "steps per review"),
        environment="Blackboard working memory, user goal, other agents",
        actuators=("select plan", "request agents", "propose to the user"),
        sensors=("blackboard facts", "agent messages", "user goal"),
        environment_type={
            "observable": "partially",
            "deterministic": "deterministic given agent outputs",
            "episodic": "sequential within a review",
            "static": "static during a review",
            "discrete": "discrete",
            "agents": "multi-agent, cooperative",
        },
        learning="None",
        oversight="Human-in-the-loop: every change becomes a proposal awaiting approval",
    ),
    AgentSpec(
        key="MDA",
        name="Market Data Agent",
        plain_name="Market data check",
        architecture="Model-based reflex agent",
        anchors="AG p54–56",
        performance=(
            "freshness state correct",
            "no silent substitution",
            "time to detect staleness",
        ),
        environment="Providers, market calendar, stored bars",
        actuators=("label freshness", "quarantine bars", "route to an alternative provider"),
        sensors=("provider responses", "market clock", "bar validation"),
        environment_type={
            "observable": "partially",
            "deterministic": "stochastic (provider availability)",
            "episodic": "episodic per tick",
            "static": "dynamic",
            "discrete": "discrete",
            "agents": "single",
        },
        learning="None (a reflex agent with an internal model, by design)",
        oversight="Autonomous within data rules; never fabricates values",
    ),
    AgentSpec(
        key="IPA",
        name="Investor Profiling Agent",
        plain_name="Your profile",
        architecture="Goal-based agent using backward-chaining consultation",
        anchors="AG p62–67; KR p93–98",
        performance=("profile proved", "questions asked", "contradictions surfaced"),
        environment="The investor and stored profile facts",
        actuators=("ask a question", "explain why", "post profile facts"),
        sensors=("answers", "edits"),
        environment_type={
            "observable": "partially (true preferences)",
            "deterministic": "deterministic given answers",
            "episodic": "sequential",
            "static": "static",
            "discrete": "discrete",
            "agents": "two-party",
        },
        learning="None",
        oversight="The investor confirms the suggested profile",
    ),
    AgentSpec(
        key="RSK",
        name="Risk Agent",
        plain_name="Risk check",
        architecture="Knowledge-based expert system (forward chaining, meta-rules)",
        anchors="KR p17–21, p82–105",
        performance=("diagnosis precision and recall (EXP-05)", "every conclusion has evidence"),
        environment="Portfolio, metrics and profile facts",
        actuators=("post findings with evidence", "raise data-quality blocks"),
        sensors=("analytics facts", "profile facts", "freshness facts"),
        environment_type={
            "observable": "fully within the snapshot",
            "deterministic": "deterministic",
            "episodic": "episodic per review",
            "static": "static",
            "discrete": "discrete facts",
            "agents": "cooperative",
        },
        learning="None (rules are versioned and released by knowledge engineers)",
        oversight="Findings are advice; they change nothing",
    ),
    AgentSpec(
        key="OPT",
        name="Optimization Agent",
        plain_name="Improvement search",
        architecture="Utility-based agent with goal-based feasibility (CSP then CVXPY)",
        anchors="AG p62–73; CSP deck",
        performance=("utility gain over the current mix", "feasibility", "out-of-sample stability"),
        environment="Constraints, estimates, profile",
        actuators=("run solvers", "rank alternatives", "draft a proposal"),
        sensors=("blackboard: profile, constraints, holdings, estimates",),
        environment_type={
            "observable": "fully (model inputs)",
            "deterministic": "stochastic outcomes",
            "episodic": "episodic per request",
            "static": "static during a solve",
            "discrete": "mixed discrete and continuous",
            "agents": "cooperative",
        },
        learning="None",
        oversight="Drafts only; the investor approves or rejects",
    ),
    AgentSpec(
        key="MON",
        name="Monitoring Agent",
        plain_name="Monitoring",
        architecture=(
            "Learning agent (performance element, critic, learning element, problem generator)"
        ),
        anchors="AG p75–79, p10 (human-on-the-loop)",
        performance=("alert precision", "recall on adverse events", "alerts per week"),
        environment="Saved portfolios, end-of-day data, investor feedback",
        actuators=("create alerts", "suggest reviews"),
        sensors=("scheduled end-of-day runs", "feedback", "later outcomes"),
        environment_type={
            "observable": "partially",
            "deterministic": "stochastic",
            "episodic": "sequential",
            "static": "dynamic",
            "discrete": "discrete schedule",
            "agents": "single",
        },
        learning="Bounded per-user threshold updates from feedback and outcomes (EXP-07)",
        oversight="Human-on-the-loop: it alerts, it never changes a portfolio",
    ),
    AgentSpec(
        key="CPL",
        name="Advisor (Copilot)",
        plain_name="Advisor",
        architecture="Goal-directed LLM tool-use loop with a grounding verifier",
        anchors="AG p11; INTRO p25",
        performance=("task success", "grounding score", "no unauthorised actions"),
        environment="The conversation and Quantara's tools",
        actuators=("call read/compute/propose tools", "answer with evidence"),
        sensors=("user messages", "tool results"),
        environment_type={
            "observable": "partially (intent)",
            "deterministic": "stochastic (LLM)",
            "episodic": "sequential",
            "static": "dynamic",
            "discrete": "discrete",
            "agents": "single, with tools",
        },
        learning="None",
        oversight="Can only propose; numbers come from tools, never from the model",
    ),
)
SPEC_BY_KEY = {s.key: s for s in SPECS}


@dataclass
class Message:
    seq: int
    sender: str
    receiver: str
    performative: Performative
    content: str  # plain-language summary
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class Blackboard:
    """Shared working memory for one review (beliefs) plus the message log."""

    facts: dict[str, Any] = field(default_factory=dict)
    messages: list[Message] = field(default_factory=list)

    def send(
        self,
        sender: str,
        receiver: str,
        performative: Performative,
        content: str,
        data: dict[str, Any] | None = None,
    ) -> Message:
        m = Message(len(self.messages) + 1, sender, receiver, performative, content, data or {})
        self.messages.append(m)
        return m
