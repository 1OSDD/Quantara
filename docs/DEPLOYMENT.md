# Deployment: classroom demonstration

Scope: one class (about seven students and one instructor), private, low cost and easy to maintain.
Decisions: ADR-037 (accounts), ADR-038 (installable app), ADR-039 (hosting). Nothing in this
document has been deployed publicly; the steps below are the plan and the files that support it.
Docker is not installed on the development machine, so `docker compose` has been checked in CI
only (the `Dockerfile` builds there); the native workflow in `docs/DEVELOPMENT.md` is what was run.

## 1. Architecture

```
browser / installed app ──HTTPS──> Caddy (TLS, HSTS, gzip/zstd) ──> Quantara (one process:
                                                                     API + SPA + scheduler)
                                                                         │
                                                                     PostgreSQL 16
```

- **One instance only (ADR-029).** The process takes a session-level advisory lock at start-up
  and refuses to run if another instance holds it. That keeps the scheduler (hourly ingestion,
  daily monitoring) single. Do not scale the `app` service.
- **One machine.** Database, app and proxy run together under `docker compose --profile public`.
  A small VM with 2 vCPU and 4 GB RAM is enough for this class.
- **Secrets stay on the server** in `.env` (never committed): provider keys, OpenRouter key,
  database password, session secret, SMTP password. The browser never receives any of them.

## 2. Supabase: finding and decision

The repository contains no Supabase configuration: no Supabase variables in `.env` or
`.env.example`, no Supabase client in the backend or the frontend. Quantara already has one
complete authentication system (ADR-027, ADR-037): argon2id passwords, server-side sessions in
an HttpOnly cookie, CSRF tokens, login throttling, roles enforced on every endpoint. Adding
Supabase Auth would create a second identity system, so it is not used.

Supabase can still be used **as managed PostgreSQL only**, if preferred to a database on the VM:

- connect with the **session-mode** pooler (port 5432) or the direct connection. The transaction
  pooler (port 6543) loses session-level advisory locks between transactions, which breaks the
  single-instance guard, and it does not support the prepared statements psycopg uses
  ([Supabase: Supavisor FAQ](https://supabase.com/docs/guides/troubleshooting/supavisor-faq-YyP5tI),
  [connection strings](https://supabase.com/docs/guides/database/connecting-to-postgres));
- third-party summaries of Supabase pricing (not the official page) say free projects pause after
  a week without activity and Pro starts at about $25/month
  ([example](https://makerkit.dev/blog/saas/supabase-pricing)). A paused database would take the
  demonstration down, so the free plan is not recommended for it;
- row-level security is not needed: the database is reached only by the Quantara server, and
  every query is filtered by the signed-in user (tested, §6).

## 3. Hosting recommendation and cost

| Option | What | Approximate cost | Notes |
|---|---|---|---|
| **Recommended** | One small VPS (2 vCPU, 4 GB), Docker Compose with Postgres, app, Caddy | about €5–7/month for a Hetzner CX-class server, per third-party trackers that disagree after the 2026 price changes ([1](https://costgoat.com/pricing/hetzner), [2](https://trackvps.com/hetzner-cloud-pricing)) | Check the provider's own price page before buying. Any provider with a similar VM works. |
| Alternative | Same VM + Supabase Pro for Postgres (session mode) | VM + about $25/month (unofficial figure) | Managed backups; more moving parts. |
| Local only | The instructor's or a student's laptop, native workflow | none | No public URL; enough for an in-room demonstration. |

Model costs (OpenRouter, Claude Sonnet 4.6) are separate. In the Advisor 2.0 live evaluation the
mean was about $0.06 per answer (`artifacts/advisor_eval/`, measured, 2026-12-02); 80 answers per
student per day at that rate would be about $5 per student per day at most. The site-wide daily
budget below caps the total. **Nothing has been purchased.**

## 4. Steps (when approved)

1. Create the VM (Ubuntu LTS), install Docker, open ports 80 and 443 only.
2. Point a DNS name at it.
3. Copy the repository, then create `.env` from `.env.example`:
   - `QUANTARA_ENV=production`, `QUANTARA_COOKIE_SECURE=true`;
   - `QUANTARA_SECRET_KEY`: a new random value; `QUANTARA_DB_PASSWORD`: a new strong password;
   - `QUANTARA_DOMAIN=<name>`, `QUANTARA_PUBLIC_URL=https://<name>`, `QUANTARA_CORS_ORIGINS=https://<name>`;
   - `QUANTARA_REGISTRATION_CODE=<class code>` (given to students in class);
   - provider keys and `OPENROUTER_API_KEY` as on the development machine.
4. `docker compose --profile public up -d --build`. Migrations run automatically before the server
   starts (`alembic upgrade head`; every migration is additive).
5. Create the instructor's account with Lab access (never through public registration):
   `docker compose exec app quantara create-user --email <instructor> --role admin --role investor`.
6. Check: `https://<name>/readyz` answers 200; sign in; register a test student with the code.
7. Schedule backups (§7).

### 4b. Railway (chosen for the classroom deployment, 2026-12-03)

Railway builds the repository's `Dockerfile` (`railway.json`). Facts checked on docs.railway.com
on 2026-12-03:
- Railway injects `PORT`, and the container listens on it.
- With no healthcheck path, a new deploy becomes active when its container starts, and the old one
  then gets SIGTERM (overlap 0 s by default).

1. Create a project with a **PostgreSQL** service and an app service from this repository (GitHub, or
   `railway up` from a local checkout; `.gitignore` keeps `.env`, `credentials*.json` and local data out).
2. App service variables (Railway's Variables tab; never in the repository):
   - `QUANTARA_DATABASE_URL=${{Postgres.DATABASE_URL}}`. A `postgres://` or `postgresql://` URL is
     accepted and switched to the psycopg driver.
   - `QUANTARA_ENV=production`, `QUANTARA_COOKIE_SECURE=true`, `FORWARDED_ALLOW_IPS=*` (behind
     Railway's proxy, so client IPs reach the rate limits).
   - `QUANTARA_SECRET_KEY`: a new random value of at least 32 characters.
   - `QUANTARA_PUBLIC_URL` and `QUANTARA_CORS_ORIGINS`: `https://<service>.up.railway.app`, or the custom domain.
   - `QUANTARA_REGISTRATION_CODE=<class code>`.
   - `QUANTARA_SINGLETON_WAIT_SECONDS=120`: a new deploy waits for the previous instance to release
     the single-instance lock (ADR-029) instead of failing.
   - Provider keys, `OPENROUTER_API_KEY`, `COPILOT_ENABLED=true`, and `COPILOT_MODEL` as on the
     development machine. Sonnet 4.6 stays the primary model.
3. **Do not set a healthcheck path.** A new deploy only takes the lock after the old instance stops. A
   healthcheck would keep the old instance running until the new one answers, which never happens,
   and the deploy would fail after the timeout. Keep one replica.
4. Generate a domain (Settings → Networking). Migrations run on every start (`alembic upgrade head`;
   all migrations are additive).
5. Create the instructor's account in the service shell (`railway ssh`), never through registration:
   `quantara create-user --email <instructor> --role admin --role investor`.
6. Check: `/readyz` answers 200; sign in; register a test student with the code; open a price chart.

The image's runtime files were checked on 2026-12-03 without Docker, by staging exactly the
Dockerfile's runtime `COPY` sources and loading every policy, rule base, the S&P 500 reference list,
the built frontend and the stored experiment results from that copy. The image itself has not yet
been built: Docker is not installed locally and CI runs only on a push. Railway's build is the first
real build.

## 5. Accounts (ADR-037)

- **Registration** creates an investor account only. The role is fixed on the server: a request
  cannot ask for another role (tested). Admin, auditor and knowledge-engineer accounts are created
  only with the CLI. Existing accounts and data are unchanged (migration 0005 adds tables only).
- **Class code** (`QUANTARA_REGISTRATION_CODE`) keeps a deployment private; registration can also
  be closed (`QUANTARA_REGISTRATION_ENABLED=false`).
- **Abuse protection** (basic, sized for a class): registrations per IP per hour (default 30,
  because a class may share one campus IP), five failed sign-ins per email per 15 minutes,
  three reset requests per email per hour, minimum password length 12.
- **Sessions** last `QUANTARA_SESSION_TTL_HOURS` (default 12) in an HttpOnly, SameSite=Lax cookie,
  `Secure` in production. Changing the password signs out other sessions; a reset signs out all.
- **Password reset.** With SMTP configured, the user receives a single-use link valid for one hour.
  Without SMTP, the instructor runs `quantara reset-link --email <student>` and passes the link
  privately. The reset page removes the token from the address bar at once. The request endpoint
  answers the same way whether or not the account exists.
- **Email verification** is not implemented: there is no mail service in this deployment, and the
  class code already limits who can register. This is a stated limitation.

## 6. Per-user data and isolation

Stored per user on the server: profile and its trace, onboarding progress, goal and theme
(`user_settings`), portfolios, versions and proposals, watchlist, alerts and learned thresholds,
saved advisor chats (`advisor_conversation`), decision records under a pseudonym. Advisor
evidence memory is held in server memory per user and expires (ADR-036). Nothing important is
kept in browser storage; the browser keeps only the theme for the first paint and the sidebar
state. Chats saved in a browser by earlier versions are moved to the account once.

Every account endpoint takes the user from the session, never from the request. Tests:
`backend/tests/test_accounts.py` (registration, roles, reset, settings and chat isolation,
cascade delete) and `test_portfolios.py::test_every_owned_resource_is_isolated_between_users`
(a second investor gets 404 or an empty list for every resource of the first).

## 7. Operations

- **Health:** `/healthz` (process), `/readyz` (database and singleton); the Docker health check
  uses `/readyz`.
- **Logs:** structured JSON on stdout (`docker compose logs app`), with a trace id per request.
  Passwords, tokens, keys and reset links are never logged.
- **Backups:** `scripts/backup-db.sh` writes a `pg_dump` and keeps the last 14; run it nightly
  from cron and copy `backups/` off the server. Restore: `pg_restore --clean -d quantara <file>`.
- **Updates:** pull, `docker compose --profile public up -d --build`. Installed apps show
  "A new version is ready" and reload only when the user agrees.
- **Advisor usage:** admins can read today's totals at `/api/v1/system/advisor-usage`.

## 8. Shared AI protection

Limits are server-side settings; users cannot change them or the model (`COPILOT_MODEL` stays
`anthropic/claude-sonnet-4.6`).

| Limit | Default | When reached |
|---|---|---|
| One answer at a time per user | 1 | "still answering your last question" (429) |
| Requests per minute per user | 6 | "try again in N seconds" (429) |
| Answers being prepared at once (site) | 6 | "busy, try again in a few seconds" (429) |
| AI answers per user per UTC day | 80 | guided answers (no model) with a notice |
| Model spend per UTC day (site) | $5 | guided answers with a notice |

Counters are in memory (one instance) and reset at 00:00 UTC or on restart. Guided mode keeps the
advisor useful with no model: it runs the same engines and shows their results.

## 9. Installable app (ADR-038)

`manifest.webmanifest`, icons (192, 512, maskable 512, Apple touch 180) and `sw.js`. The worker
caches only public static files (hashed build assets, fonts, artwork, logos, icons, the offline
page). It never caches API responses, prices, portfolios, conversations or the HTML shell; the
API also sends `Cache-Control: no-store`. Offline, navigations show an offline page that says
analysis needs a connection; nothing is shown from memory. Sign-out reloads the page and clears
the in-memory query cache; there is no private data in any cache to clear (unit-tested policy:
`frontend/src/lib/sw-policy.test.ts`). Install guidance is in Settings. Browser emulation was
used for testing; no physical phone was tested.

## 10. Market-data licensing (blocker for any multi-user deployment)

| Use | Status |
|---|---|
| Local, by the team | Within the free plans' personal/internal terms as recorded in `MARKET_DATA_RESEARCH.md`. |
| Private classroom deployment (other people sign in) | **Blocker to resolve.** Tiingo's free plan says "you may not display or share the data with another person or organization" (MARKET_DATA_RESEARCH §Tiingo). Alpaca's redistribution terms were not found [U]. FRED series are public with attribution; S&P DJI index levels carry a reproduction notice. Options: ask Tiingo and Alpaca for written academic permission; or use a paid plan that allows display; or limit the class deployment to data whose terms allow it. |
| Public deployment | Not allowed with the current free data plans. |

GICS sector names are MSCI/S&P property and are shown for private academic use only (ADR-013).
