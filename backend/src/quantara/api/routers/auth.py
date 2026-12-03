"""Sign-in, sign-out and current user (ADR-027)."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field

from quantara.account.mail import mail_configured, send_reset_email
from quantara.api.deps import (
    AUTHENTICATED,
    PUBLIC,
    SESSION_COOKIE,
    Authenticated,
    DbSession,
    client_ip,
)
from quantara.api.schemas import LoginRequest, SessionOut, UserOut
from quantara.core.config import Settings
from quantara.core.errors import QuantaraError
from quantara.governance import auth as auth_service
from quantara.governance.auth import AuthContext

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _user_out(ctx: AuthContext) -> UserOut:
    return UserOut(
        id=ctx.user_id,
        email=ctx.email,
        display_name=ctx.display_name,
        pseudonym_id=ctx.pseudonym_id,
        roles=sorted(ctx.roles),
    )


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)
    display_name: str = Field(default="", max_length=120)
    code: str = Field(default="", max_length=200)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=1, max_length=1024)


class ResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)


class ResetConfirm(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=1, max_length=1024)


class RegistrationInfo(BaseModel):
    open: bool
    code_required: bool
    email_reset: bool


@router.post("/login", response_model=SessionOut, dependencies=[Depends(PUBLIC)])
def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> SessionOut:
    return _sign_in(request, response, db, body.email, body.password)


def _sign_in(
    request: Request, response: Response, db: DbSession, email: str, password: str
) -> SessionOut:
    settings: Settings = request.app.state.settings
    try:
        issued = auth_service.login(
            db,
            email=email,
            password=password,
            ttl=timedelta(hours=settings.session_ttl_hours),
            ip=client_ip(request),
            user_agent=request.headers.get("user-agent"),
        )
    except QuantaraError:
        db.commit()  # persist the failed-attempt audit event before reporting the error
        raise
    response.set_cookie(
        SESSION_COOKIE,
        issued.token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    user = issued.user
    return SessionOut(
        user=UserOut(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            pseudonym_id=user.pseudonym_id,
            roles=sorted(user.roles),
        ),
        csrf_token=issued.csrf_token,
        expires_at=issued.expires_at,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(AUTHENTICATED)],
)
def logout(request: Request, db: DbSession, ctx: Authenticated) -> Response:
    auth_service.logout(db, ctx, ip=client_ip(request))
    resp = Response(status_code=status.HTTP_204_NO_CONTENT)
    resp.delete_cookie(SESSION_COOKIE, path="/")
    return resp


@router.get("/me", response_model=SessionOut, dependencies=[Depends(AUTHENTICATED)])
def me(ctx: Authenticated) -> SessionOut:
    return SessionOut(user=_user_out(ctx), csrf_token=ctx.csrf_token)


@router.get("/registration", response_model=RegistrationInfo, dependencies=[Depends(PUBLIC)])
def registration_info(request: Request) -> RegistrationInfo:
    settings: Settings = request.app.state.settings
    return RegistrationInfo(
        open=settings.registration_enabled,
        code_required=bool(settings.registration_code.get_secret_value()),
        email_reset=mail_configured(settings),
    )


@router.post("/register", response_model=SessionOut, dependencies=[Depends(PUBLIC)])
def register(
    body: RegisterRequest, request: Request, response: Response, db: DbSession
) -> SessionOut:
    """Create an investor account (never any other role) and sign it in."""
    settings: Settings = request.app.state.settings
    try:
        auth_service.register(
            db,
            email=body.email,
            password=body.password,
            display_name=body.display_name,
            code=body.code,
            expected_code=settings.registration_code.get_secret_value(),
            enabled=settings.registration_enabled,
            ip=client_ip(request),
            max_per_ip=settings.registrations_per_ip_per_hour,
        )
    except QuantaraError:
        db.commit()  # keep the audit event of a refused attempt
        raise
    db.flush()
    return _sign_in(request, response, db, body.email, body.password)


@router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(AUTHENTICATED)],
)
def change_password(
    body: PasswordChange, request: Request, db: DbSession, ctx: Authenticated
) -> Response:
    try:
        auth_service.change_password(
            db, ctx, current=body.current_password, new=body.new_password, ip=client_ip(request)
        )
    except QuantaraError:
        db.commit()
        raise
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/password-reset",
    status_code=status.HTTP_202_ACCEPTED,
    response_class=Response,
    dependencies=[Depends(PUBLIC)],
)
def request_reset(body: ResetRequest, request: Request, db: DbSession) -> Response:
    """Always 202: the response never reveals whether an account exists."""
    settings: Settings = request.app.state.settings
    issued = auth_service.issue_reset(db, body.email, ip=client_ip(request))
    if issued is not None and mail_configured(settings):
        user, token = issued
        link = f"{settings.public_url.rstrip('/')}/reset-password?token={token}"
        send_reset_email(settings, user.email, link)
    return Response(status_code=status.HTTP_202_ACCEPTED)


@router.post(
    "/password-reset/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    dependencies=[Depends(PUBLIC)],
)
def confirm_reset(body: ResetConfirm, request: Request, db: DbSession) -> Response:
    auth_service.confirm_reset(db, body.token, body.new_password, ip=client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
