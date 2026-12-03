"""Request dependencies: DB session and the ``Access`` policy every route must declare.

``Access`` is the single authorisation gate (docs/GOVERNANCE.md §2): it authenticates the
session cookie, checks roles, and enforces the CSRF header on mutating requests. A test asserts
that every route depends on exactly one ``Access`` instance (no default-open routes).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from quantara.core.errors import ErrorCode, QuantaraError
from quantara.governance.auth import AuthContext, csrf_matches, resolve_session
from quantara.governance.rbac import ALL_ROLES, Role, is_authorized

SESSION_COOKIE = "quantara_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def get_db(request: Request) -> Iterator[Session]:
    session: Session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# scope="function": commit before the response is sent. With the default ("request") the commit
# ran after the response, so a client could act on a new session or record before it was visible
# (seen as a 401 right after registration) and a failed commit could look like a success.
DbSession = Annotated[Session, Depends(get_db, scope="function")]


class Access:
    """Route access policy. Use ``Access.public()`` or ``Access.roles(...)``."""

    def __init__(self, allowed: frozenset[Role] | None, *, public: bool, csrf: bool = True) -> None:
        self.allowed = allowed
        self.public = public
        self.csrf = csrf

    @classmethod
    def public_route(cls) -> Access:
        return cls(None, public=True, csrf=False)

    @classmethod
    def roles(cls, *roles: Role, csrf: bool = True) -> Access:
        return cls(frozenset(roles) if roles else ALL_ROLES, public=False, csrf=csrf)

    def describe(self) -> str:
        if self.public:
            return "public"
        return ",".join(sorted(r.value for r in self.allowed or ()))

    def __call__(self, request: Request, db: DbSession) -> AuthContext | None:
        if self.public:
            return None
        token = request.cookies.get(SESSION_COOKIE)
        ctx = resolve_session(db, token) if token else None
        if ctx is None:
            raise QuantaraError(ErrorCode.GOV_UNAUTHENTICATED, "Sign in to continue.", status=401)
        if not is_authorized(ctx.roles, self.allowed or frozenset()):
            raise QuantaraError(
                ErrorCode.GOV_FORBIDDEN, "Your role does not permit this action.", status=403
            )
        if (
            self.csrf
            and request.method not in SAFE_METHODS
            and not csrf_matches(ctx.csrf_token, request.headers.get(CSRF_HEADER))
        ):
            raise QuantaraError(
                ErrorCode.GOV_CSRF_FAILED, "Missing or invalid CSRF token.", status=403
            )
        request.state.auth = ctx
        return ctx


# Shared policy instances (one object per policy keeps OpenAPI and tests readable).
PUBLIC = Access.public_route()
AUTHENTICATED = Access.roles()
AUDIT_READERS = Access.roles(Role.AUDITOR, Role.ADMIN)
ADMIN_ONLY = Access.roles(Role.ADMIN)
# Technical / academic area (inference traces, rule bases, policies): not for investors.
LAB_USERS = Access.roles(Role.KNOWLEDGE_ENGINEER, Role.AUDITOR, Role.ADMIN)

Authenticated = Annotated[AuthContext, Depends(AUTHENTICATED)]
AuditReader = Annotated[AuthContext, Depends(AUDIT_READERS)]
LabUser = Annotated[AuthContext, Depends(LAB_USERS)]
AdminUser = Annotated[AuthContext, Depends(ADMIN_ONLY)]


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None
