"""Liveness, readiness (incl. ADR-029 singleton lock) and system info."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import text

from quantara import PHASE, __version__
from quantara.api.deps import ADMIN_ONLY, PUBLIC, DbSession
from quantara.api.schemas import HealthOut, ReadyCheck, ReadyOut, RuntimeStatusOut, SystemInfoOut
from quantara.core.config import Settings

router = APIRouter(tags=["system"])


@router.get("/healthz", response_model=HealthOut, dependencies=[Depends(PUBLIC)])
def healthz() -> HealthOut:
    return HealthOut(status="ok")


@router.get("/readyz", response_model=ReadyOut, dependencies=[Depends(PUBLIC)])
def readyz(request: Request, db: DbSession) -> ReadyOut:
    checks: list[ReadyCheck] = []
    try:
        db.execute(text("SELECT 1"))
        checks.append(ReadyCheck(name="database", ok=True))
    except Exception as exc:  # readiness must report, not raise
        checks.append(ReadyCheck(name="database", ok=False, detail=exc.__class__.__name__))
    runtime = getattr(request.app.state, "runtime", None)
    if runtime is None:
        checks.append(ReadyCheck(name="singleton_lock", ok=False, detail="runtime not started"))
    else:
        held = runtime.guard.held
        checks.append(
            ReadyCheck(
                name="singleton_lock",
                ok=held,
                detail=None if held else (runtime.guard.status().get("lost_reason") or "not held"),
            )
        )
        checks.append(ReadyCheck(name="singleton_duties", ok=runtime.ready))
    return ReadyOut(ready=all(c.ok for c in checks), checks=checks)


@router.get("/api/v1/system/info", response_model=SystemInfoOut, dependencies=[Depends(PUBLIC)])
def system_info(request: Request) -> SystemInfoOut:
    settings: Settings = request.app.state.settings
    return SystemInfoOut(
        name="Quantara",
        version=__version__,
        phase=PHASE,
        environment=settings.env.value,
        role=settings.role.value,
        copilot_enabled=settings.copilot_enabled,
    )


@router.get(
    "/api/v1/system/runtime",
    response_model=RuntimeStatusOut,
    dependencies=[Depends(ADMIN_ONLY)],
)
def runtime_status(request: Request) -> RuntimeStatusOut:
    runtime = getattr(request.app.state, "runtime", None)
    return RuntimeStatusOut(status=runtime.status() if runtime else {"ready": False})


@router.get("/api/v1/system/advisor-usage", dependencies=[Depends(ADMIN_ONLY)])
def advisor_usage(request: Request) -> dict[str, float | int]:
    """Today's advisor usage across the site (aggregate counts only, no identities)."""
    guard = request.app.state.advisor_guard
    snap: dict[str, float | int] = guard.snapshot()
    return snap
