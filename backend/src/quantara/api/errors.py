"""RFC 9457 problem+json rendering for domain and validation errors."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from quantara.core.errors import ErrorCode, QuantaraError
from quantara.core.logging import get_logger

log = get_logger("quantara.api.errors")
PROBLEM_JSON = "application/problem+json"


def _problem(
    request: Request, *, status: int, code: str, title: str, detail: str, extra: dict[str, Any]
) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://quantara.local/problems/{code.lower()}",
        "title": title,
        "status": status,
        "detail": detail,
        "instance": str(request.url.path),
        "code": code,
        "trace_id": getattr(request.state, "trace_id", None),
    }
    if extra:
        body["extra"] = extra
    return JSONResponse(body, status_code=status, media_type=PROBLEM_JSON)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(QuantaraError)
    async def _domain(request: Request, exc: QuantaraError) -> JSONResponse:
        if exc.status >= 500:
            log.error("domain_error", code=exc.code, detail=exc.detail)
        return _problem(
            request,
            status=exc.status,
            code=exc.code.value,
            title=exc.title,
            detail=exc.detail,
            extra=exc.extra,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {"loc": list(e.get("loc", ())), "msg": e.get("msg", ""), "type": e.get("type", "")}
            for e in exc.errors()
        ]
        return _problem(
            request,
            status=422,
            code=ErrorCode.VALIDATION_FAILED.value,
            title="Validation failed",
            detail="The request is invalid.",
            extra={"errors": errors},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = ErrorCode.NOT_FOUND.value if exc.status_code == 404 else f"HTTP_{exc.status_code}"
        return _problem(
            request,
            status=exc.status_code,
            code=code,
            title=str(exc.detail),
            detail=str(exc.detail),
            extra={},
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", path=str(request.url.path))
        return _problem(
            request,
            status=500,
            code=ErrorCode.INTERNAL.value,
            title="Internal error",
            detail="An unexpected error occurred. It has been logged.",
            extra={},
        )
