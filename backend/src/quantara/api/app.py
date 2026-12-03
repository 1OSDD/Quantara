"""FastAPI application factory and lifespan (single process, ADR-001/ADR-029)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session, sessionmaker

from quantara import __version__
from quantara.api.deps import PUBLIC
from quantara.api.errors import install_error_handlers
from quantara.api.middleware import TraceAndSecurityMiddleware
from quantara.api.routers import (
    account,
    advisor,
    auth,
    explorer,
    governance,
    intelligence,
    lab,
    market,
    portfolios,
    profile,
    system,
)
from quantara.copilot.evidence import ConversationStore
from quantara.copilot.limits import AdvisorGuard
from quantara.core.config import REPO_ROOT, Settings, get_settings
from quantara.core.db import libpq_dsn, make_engine, make_session_factory, session_scope
from quantara.core.errors import ErrorCode, QuantaraError
from quantara.core.logging import configure_logging, get_logger
from quantara.core.runtime import (
    APSchedulerScheduler,
    InProcessEventBus,
    LocalJobRunner,
    Runtime,
    SingletonGuard,
    UnconfiguredQuoteStream,
)
from quantara.data.ingestion import run_ingestion
from quantara.governance.audit import record_audit
from quantara.governance.chain import ensure_genesis, verify_chain
from quantara.monitoring.service import run_monitoring
from quantara.universe.catalog import sync_catalog
from quantara.universe.market import market_snapshot

log = get_logger("quantara.app")
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"


def build_runtime(settings: Settings) -> Runtime:
    guard = SingletonGuard(
        libpq_dsn(settings.database_url.get_secret_value()),
        settings.singleton_lock_key,
        watchdog_seconds=settings.singleton_watchdog_seconds,
    )
    return Runtime(
        guard=guard,
        scheduler=APSchedulerScheduler(),
        quote_stream=UnconfiguredQuoteStream(
            "No market-data adapter until P1; Alpaca credentials are also required."
        ),
        event_bus=InProcessEventBus(),
        jobs=LocalJobRunner(),
        scheduler_enabled=settings.scheduler_enabled,
        lock_wait_seconds=settings.singleton_wait_seconds,
    )


def _register_market_jobs(
    runtime: Runtime, session_factory: sessionmaker[Session], settings: Settings
) -> None:
    def warm_market_snapshot() -> None:
        # Precompute the Markets snapshot so no investor waits for a cold computation.
        with session_scope(session_factory) as db:
            market_snapshot(db, datetime.now(UTC), set())

    def daily_ingestion() -> None:
        summary = run_ingestion(session_factory, settings, trigger="schedule")
        log.info("ingestion_finished", status=summary.status, rows=summary.rows_written)
        warm_market_snapshot()

    # Freshness depends on the hour, so the snapshot is rebuilt early in every hour.
    runtime.scheduler.add_cron_job(
        "market.snapshot_warm",
        warm_market_snapshot,
        minute=0,
        second=20,
        next_run_time=datetime.now(UTC) + timedelta(seconds=5),
    )

    # Hourly catch-up plus one run shortly after start-up. A run with nothing new makes no
    # provider request (each series is checked against the last settled session first),
    # so prices are current whenever the app has been running, not only if it happened to
    # be up at one fixed time (the cause of stale prices found on 2026-12-01).
    runtime.scheduler.add_cron_job(
        "data.daily_ingestion",
        daily_ingestion,
        minute=40,
        next_run_time=datetime.now(UTC) + timedelta(seconds=45),
    )


def create_app(
    settings: Settings | None = None,
    *,
    runtime_factory: Callable[[Settings], Runtime] | None = build_runtime,
    spa_dist: Path | None = FRONTEND_DIST,
) -> FastAPI:
    settings = settings or get_settings()
    settings.require_runtime_secrets()
    configure_logging(settings.log_level, settings.secret_values(), json=settings.is_production)
    engine = make_engine(settings.database_url.get_secret_value())
    session_factory = make_session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with session_scope(session_factory) as db:
            if ensure_genesis(db, app_version=__version__) is not None:
                log.info("decision_chain_genesis_created")
            sync_catalog(db)
        runtime = runtime_factory(settings) if runtime_factory else None
        if runtime is not None:
            runtime.start()  # raises SingletonHeldError -> startup fails, process exits

            def nightly_chain_verification() -> None:
                with session_scope(session_factory) as db:
                    result = verify_chain(db)
                    record_audit(
                        db,
                        actor="system",
                        action="chain.verify.scheduled",
                        outcome="success" if result.ok else "failure",
                        details={
                            "records_checked": result.records_checked,
                            "first_broken_seq": result.first_broken_seq,
                        },
                    )

            runtime.scheduler.add_cron_job(
                "governance.chain_verify_nightly", nightly_chain_verification, hour=2, minute=0
            )

            _register_market_jobs(runtime, session_factory, settings)

            def daily_monitoring() -> None:
                with session_scope(session_factory) as db:
                    result = run_monitoring(db)
                log.info("monitoring_finished", raised=result.raised, labelled=result.labelled)

            # After ingestion: the Monitoring Agent's scheduled end-of-day percepts.
            runtime.scheduler.add_cron_job("monitoring.daily", daily_monitoring, hour=0, minute=30)
            app.state.runtime = runtime
        log.info("quantara_started", version=__version__, env=settings.env.value)
        try:
            yield
        finally:
            if runtime is not None:
                runtime.shutdown()
            engine.dispose()
            log.info("quantara_stopped")

    app = FastAPI(
        title="Quantara API",
        version=__version__,
        summary="Hybrid agentic intelligent decision support for investment research.",
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    # Advisor conversation evidence: server memory only, expires after inactivity.
    app.state.advisor_guard = AdvisorGuard(settings)
    app.state.advisor_store = ConversationStore(
        timedelta(minutes=settings.copilot_memory_ttl_minutes)
    )

    app.add_middleware(TraceAndSecurityMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-CSRF-Token", "X-Trace-Id", "Idempotency-Key"],
    )
    install_error_handlers(app)
    for r in (
        system.router,
        auth.router,
        governance.router,
        market.router,
        explorer.router,
        portfolios.router,
        lab.router,
        profile.router,
        intelligence.router,
        advisor.router,
        account.router,
    ):
        app.include_router(r)

    if spa_dist is not None:
        _mount_spa(app, spa_dist)
    return app


_REVALIDATE = {
    "sw.js": "text/javascript",
    "manifest.webmanifest": "application/manifest+json",
    "offline.html": "text/html",
}


def _mount_spa(app: FastAPI, dist: Path) -> None:
    """Serve the built SPA (production/demo). In development Vite serves it instead."""
    index = dist / "index.html"
    if not index.exists():
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False, dependencies=[Depends(PUBLIC)])
    def spa(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith(("api/", "healthz", "readyz")):
            raise QuantaraError(ErrorCode.NOT_FOUND, "No such API endpoint.", status=404)
        candidate = (dist / full_path).resolve()
        if full_path and candidate.is_file() and dist.resolve() in candidate.parents:
            # The service worker and manifest must be revalidated so updates reach installed apps.
            if full_path in _REVALIDATE:
                return FileResponse(
                    candidate,
                    media_type=_REVALIDATE[full_path],
                    headers={"Cache-Control": "no-cache"},
                )
            return FileResponse(candidate)
        # The app shell must be revalidated on every load: a heuristically cached shell can boot
        # an old build or a page that never re-checks the session (the sign-out flake).
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
