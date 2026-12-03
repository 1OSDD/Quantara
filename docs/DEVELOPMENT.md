# Development guide

How to run, test and verify Quantara locally. The primary platform is Windows 11 with PowerShell; Git Bash also works. Everything binds to `127.0.0.1` only.

> Use `127.0.0.1`, not `localhost`. On this platform `localhost` resolves to IPv6 `::1` first, and psycopg then waits about 10 s before falling back.

## 1. Prerequisites

| Tool | Version used in P0 | Notes |
|---|---|---|
| uv | 0.9+ | Installs and pins Python 3.12 (ADR-023) |
| Node.js | 22.x | |
| pnpm | 10.x | |
| PostgreSQL | 16 | Docker (§2b) **or** project-local binaries (§2a) |
| Google Chrome | current | Used by Playwright (`channel: 'chrome'`) |

## 2. Database

### 2a. Without Docker (verified in P0)

1. Download the EDB PostgreSQL 16 Windows x64 *binaries* zip from https://www.enterprisedb.com/download-postgresql-binaries.
2. Extract it so that `.tools/pgsql/bin/pg_ctl.exe` exists. `.tools/` is gitignored.
3. Run:

```powershell
./scripts/dev-db.ps1 init     # once: creates .pgdata, roles and the quantara + quantara_test DBs on 127.0.0.1:5433
./scripts/dev-db.ps1 start
./scripts/dev-db.ps1 status
```

The superuser password is generated and written to `.tools/pg-superuser-password.txt`. The app role `quantara`/`quantara_dev` is for **local development only**.

### 2b. With Docker Compose (not yet verified: Docker was not installed on the P0 machine)

```powershell
# .env must define QUANTARA_DB_PASSWORD and QUANTARA_SECRET_KEY
docker compose up --build
```

Compose runs `db` (postgres:16) and one `app` replica (ADR-029) on http://127.0.0.1:8000. The image runs `alembic upgrade head` before uvicorn.

## 3. Configuration

```powershell
Copy-Item .env.example .env
uv run --project backend python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste as QUANTARA_SECRET_KEY
```

- `.env` is gitignored. Provider keys (Alpaca, Tiingo, FRED, OpenRouter) are optional until P1/P6. They are read server-side only and never shown back.
- `SEC_EDGAR_USER_AGENT` must be a declared application name with a contact. Use a project or shared address, not a personal one.

## 4. Backend

```powershell
cd backend
uv sync
uv run alembic upgrade head                      # dev DB from QUANTARA_DATABASE_URL
$env:QUANTARA_NEW_USER_PASSWORD = '<choose one>' # or omit to be prompted
uv run quantara create-user --email you@example.test --role investor --role auditor --role admin
Remove-Item Env:QUANTARA_NEW_USER_PASSWORD
uv run uvicorn quantara.asgi:app --host 127.0.0.1 --port 8000
```

- `GET /readyz` reports `database`, `singleton_lock` and `singleton_duties`.
- A second instance against the same database exits with code 3 (`SingletonHeldError`, ADR-029).
- `uv run quantara verify-chain` verifies the decision-record hash chain from the CLI.
- If `frontend/dist` exists, the backend serves the built SPA at `/`.

## 5. Frontend

```powershell
cd frontend
pnpm install
pnpm dev          # http://127.0.0.1:5173, proxies /api, /healthz and /readyz to :8000
pnpm build        # type-check + production build into dist/ (served by the backend)
pnpm api:types    # regenerate src/lib/api/schema.d.ts after API changes:
                  #   cd ../backend; uv run quantara openapi > ../frontend/src/lib/api/openapi.json
```

## 6. Quality gates (the same ones CI runs: `.github/workflows/ci.yml`)

```powershell
# backend (needs the quantara_test database; override with QUANTARA_TEST_DATABASE_URL)
cd backend
uv run ruff check src tests migrations ../scripts ../experiments
uv run ruff format --check src tests migrations ../experiments
uv run mypy
uv run lint-imports
uv run pytest -q --cov
uv run pip-audit --skip-editable

# frontend
cd ../frontend
pnpm exec tsc -b --noEmit
pnpm lint
pnpm test
pnpm audit --prod

# docs
cd ..
python scripts/check_docs.py
```

### End-to-end and visual checks (Playwright + axe, WCAG 2.2 AA)

E2E runs against a running backend that serves the built SPA, so run `pnpm build` and start uvicorn first. It needs two existing accounts that share one password:
- `E2E_EMAIL`: an admin/auditor/investor account
- `E2E_INVESTOR_EMAIL`: an investor-only account

```powershell
$env:E2E_BASE_URL = 'http://127.0.0.1:8000'
$env:E2E_EMAIL = 'e2e-admin@example.test'
$env:E2E_INVESTOR_EMAIL = 'e2e-investor@example.test'
$env:E2E_PASSWORD = '<their password>'
$env:E2E_SCREENSHOT_DIR = "$PWD\e2e\.results\shots"   # optional
pnpm e2e
```

The projects are `desktop` (1440×900) and `mobile` (Pixel 7). Each page is scanned with axe and fails on any violation or any horizontal overflow.

## 7. Verification spikes

```powershell
uv run --project backend python experiments/spikes/public_spikes.py
uv run --isolated --no-project --python 3.12 --with cvxpy --with clarabel --with numpy python experiments/spikes/cvxpy_spike.py
```

Results are in `experiments/spikes/P0_SPIKE_RESULTS.md`. Raw responses go to `experiments/spikes/raw/`, which is gitignored.
