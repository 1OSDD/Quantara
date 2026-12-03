# CLAUDE.md — Quantara

Quantara is a Hybrid Agentic Intelligent Decision Support System (IDSS) for investment research, portfolio construction, risk analysis and monitoring. It is built for ICS 487 (KFUPM), and it must work as a real product **and** be academically traceable to the course material.

**Current phase: Phase 01 is complete (planning docs only).**
- Do **not** start Phase 02 implementation without explicit user approval.
- Approval to change documentation is not approval to implement.

## Read first
- `AGENTS.md`: development rules shared by all coding agents. They apply here too.
- `docs/IMPLEMENTATION_ROADMAP.md`: what to build next, acceptance gates.
- `docs/ARCHITECTURE.md`: module boundaries, contracts, schema.
- `docs/DECISIONS.md`: settled decisions. Do not relitigate without new evidence; add an ADR instead.
- `docs/COURSE_TRACEABILITY.md`: every feature maps to a course concept. Keep it updated.

## Non-negotiable rules
1. **No fabricated data or results.**
   - Never hardcode prices, metrics, optimisation outputs or "AI" results.
   - Never silently substitute data. Use the freshness states in `docs/MARKET_DATA_RESEARCH.md` §6.
   - Replay mode must be watermarked.
2. **LLM boundary.**
   - The LLM explains, interprets and proposes structured intents.
   - It never computes financial numbers and never changes persistent state.
   - All numbers come from deterministic engines via tools. The system must work with the LLM disabled.
3. **Human approval.**
   - Every persistent portfolio change goes through a Proposal and an explicit user approval.
   - There is no trade execution, ever.
4. **Engines are pure.** `analytics`, `optimization`, `csp`, `scenarios`, `backtest` and `knowledge.engine` take explicit inputs and return results plus traces. They do no I/O and no hidden globals.
5. **Test-first for engines.** Every financial formula, rule and solver needs golden or property tests before it is used by the UI.
6. **Provenance everywhere.** Every number shown to a user carries its source, timestamp and freshness state.
7. **Thresholds are policy, not truth.** Rule thresholds live in versioned YAML and are labelled "Quantara policy assumption".
8. **Secrets.**
   - Never request, print, log or commit API keys.
   - Keys live in the local `.env` (gitignored) and are read server-side only.
9. **Honesty in docs and UI.**
   - Distinguish verified fact, assumption and estimate.
   - Never claim regulatory compliance, guaranteed returns, or that unbuilt features exist.
10. **Course references.** Cite exact `references/` file and page, or mark the source as External or Pending. Never invent slide references.

## Stack (see ADRs)
- **Backend:** Python 3.12 (`uv`), FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16, NumPy/pandas/SciPy, CVXPY with Clarabel, scikit-learn, APScheduler.
- **Frontend:** Vite, React, TypeScript, TanStack Router/Query, Tailwind, shadcn/ui, Lightweight Charts, ECharts.
- **LLM:** OpenRouter, with the model configurable.

## Commands
To be defined in P0 (scaffold not yet created). Expected: `uv run pytest`, `uv run ruff check`, `pnpm test`, `pnpm e2e`, `docker compose up`.

## Environment notes
- **OS:** Windows with PowerShell. Bash (Git Bash) is also available.
- **PDF tooling:** `pdftoppm` is not installed. Use `python -I -c "import pymupdf ..."` to extract PDF text.
