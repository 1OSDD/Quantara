"""Authentication: argon2id passwords, server-side sessions, CSRF tokens, login throttling
(ADR-027). Tokens are random; only their SHA-256 is stored."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from quantara.core.errors import ErrorCode, QuantaraError
from quantara.core.ids import new_pseudonym
from quantara.governance.audit import record_audit
from quantara.governance.models import AppUser, AuditEvent, PasswordReset, UserSession
from quantara.governance.rbac import Role, parse_roles

_hasher = PasswordHasher()  # argon2id with library defaults (RFC 9106 recommended profile)
# A real hash of a random value, used to equalise timing for unknown e-mails.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

MIN_PASSWORD_LENGTH = 12
MAX_FAILED_LOGINS = 5
FAILED_LOGIN_WINDOW = timedelta(minutes=15)
LAST_SEEN_RESOLUTION = timedelta(seconds=60)


def hash_password(password: str) -> str:
    if len(password) < MIN_PASSWORD_LENGTH:
        msg = f"password must be at least {MIN_PASSWORD_LENGTH} characters"
        raise ValueError(msg)
    return _hasher.hash(password)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user(
    db: Session, *, email: str, password: str, display_name: str, roles: list[str]
) -> AppUser:
    parsed = parse_roles(roles)
    email_norm = email.strip().lower()
    if "@" not in email_norm:
        msg = "invalid e-mail address"
        raise ValueError(msg)
    if db.scalar(select(AppUser.id).where(AppUser.email == email_norm)) is not None:
        msg = "a user with this e-mail already exists"
        raise ValueError(msg)
    user = AppUser(
        email=email_norm,
        password_hash=hash_password(password),
        roles=sorted(r.value for r in parsed),
        display_name=display_name.strip() or email_norm.split("@")[0],
        pseudonym_id=new_pseudonym(),
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        actor="system",
        action="user.created",
        target=str(user.id),
        outcome="success",
        details={"roles": user.roles},
    )
    return user


@dataclass(frozen=True)
class IssuedSession:
    token: str
    csrf_token: str
    expires_at: datetime
    user: AppUser


def _recent_failures(db: Session, email: str, now: datetime) -> int:
    return int(
        db.scalar(
            select(func.count(AuditEvent.id)).where(
                AuditEvent.action == "auth.login_failed",
                AuditEvent.target == email,
                AuditEvent.ts >= now - FAILED_LOGIN_WINDOW,
            )
        )
        or 0
    )


def login(
    db: Session,
    *,
    email: str,
    password: str,
    ttl: timedelta,
    ip: str | None,
    user_agent: str | None,
    now: datetime | None = None,
) -> IssuedSession:
    now = now or datetime.now(UTC)
    email_norm = email.strip().lower()
    if _recent_failures(db, email_norm, now) >= MAX_FAILED_LOGINS:
        record_audit(
            db,
            actor="anonymous",
            action="auth.login_throttled",
            target=email_norm,
            outcome="failure",
            ip=ip,
        )
        raise QuantaraError(
            ErrorCode.GOV_LOGIN_THROTTLED,
            "Too many failed sign-in attempts. Try again in 15 minutes.",
            status=429,
        )
    user = db.scalar(select(AppUser).where(AppUser.email == email_norm))
    ok = _verify(user.password_hash if user else _DUMMY_HASH, password)
    if user is None or not ok or not user.is_active:
        record_audit(
            db,
            actor="anonymous",
            action="auth.login_failed",
            target=email_norm,
            outcome="failure",
            ip=ip,
        )
        raise QuantaraError(ErrorCode.GOV_LOGIN_FAILED, "Invalid e-mail or password.", status=401)

    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = _hasher.hash(password)

    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    expires = now + ttl
    db.add(
        UserSession(
            id=token_digest(token),
            user_id=user.id,
            csrf_token=csrf,
            expires_at=expires,
            last_seen_at=now,
            ip=ip,
            user_agent=(user_agent or "")[:256] or None,
        )
    )
    record_audit(
        db, actor=str(user.id), action="auth.login", target=email_norm, outcome="success", ip=ip
    )
    db.flush()
    return IssuedSession(token=token, csrf_token=csrf, expires_at=expires, user=user)


@dataclass(frozen=True)
class AuthContext:
    user_id: uuid.UUID
    email: str
    display_name: str
    pseudonym_id: str
    roles: frozenset[Role]
    session_id: str
    csrf_token: str


def resolve_session(db: Session, token: str, *, now: datetime | None = None) -> AuthContext | None:
    now = now or datetime.now(UTC)
    row = db.execute(
        select(UserSession, AppUser)
        .join(AppUser, AppUser.id == UserSession.user_id)
        .where(UserSession.id == token_digest(token))
    ).first()
    if row is None:
        return None
    sess, user = row
    if sess.revoked_at is not None or sess.expires_at <= now or not user.is_active:
        return None
    if now - sess.last_seen_at >= LAST_SEEN_RESOLUTION:
        sess.last_seen_at = now
    return AuthContext(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        pseudonym_id=user.pseudonym_id,
        roles=parse_roles(user.roles),
        session_id=sess.id,
        csrf_token=sess.csrf_token,
    )


def csrf_matches(expected: str, provided: str | None) -> bool:
    return provided is not None and hmac.compare_digest(expected, provided)


def logout(db: Session, ctx: AuthContext, *, ip: str | None, now: datetime | None = None) -> None:
    sess = db.get(UserSession, ctx.session_id)
    if sess is not None and sess.revoked_at is None:
        sess.revoked_at = now or datetime.now(UTC)
    record_audit(
        db,
        actor=str(ctx.user_id),
        action="auth.logout",
        target=ctx.email,
        outcome="success",
        ip=ip,
    )


# ── Self-service accounts ─────────────────────────────────────────────────

MAX_REGISTRATIONS_PER_IP = 30  # default; the API passes the configured value
REGISTRATION_WINDOW = timedelta(hours=1)
RESET_TTL = timedelta(hours=1)
MAX_RESET_REQUESTS = 3
RESET_WINDOW = timedelta(hours=1)
MAX_PASSWORD_LENGTH = 256


def _check_password(password: str) -> None:
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise QuantaraError(
            ErrorCode.VALIDATION_FAILED,
            f"Use a password of at least {MIN_PASSWORD_LENGTH} characters.",
            status=400,
        )


def _count_events(
    db: Session, action: str, *, ip: str | None, target: str | None, since: datetime
) -> int:
    q = select(func.count(AuditEvent.id)).where(AuditEvent.action == action, AuditEvent.ts >= since)
    if ip is not None:
        q = q.where(AuditEvent.ip == ip)
    if target is not None:
        q = q.where(AuditEvent.target == target)
    return int(db.scalar(q) or 0)


def register(
    db: Session,
    *,
    email: str,
    password: str,
    display_name: str,
    code: str,
    expected_code: str,
    enabled: bool,
    ip: str | None,
    now: datetime | None = None,
    max_per_ip: int = MAX_REGISTRATIONS_PER_IP,
) -> AppUser:
    """Create an investor account. Public registration can never grant another role."""
    now = now or datetime.now(UTC)
    if not enabled:
        raise QuantaraError(
            ErrorCode.GOV_REGISTRATION_CLOSED, "New accounts are not being created.", status=403
        )
    if expected_code and not hmac.compare_digest(expected_code.strip(), code.strip()):
        record_audit(
            db,
            actor="anonymous",
            action="auth.register_denied",
            target="code",
            outcome="failure",
            ip=ip,
        )
        raise QuantaraError(
            ErrorCode.GOV_REGISTRATION_CLOSED,
            "That class code is not right. Ask your instructor for the code.",
            status=403,
        )
    if (
        ip
        and _count_events(
            db, "user.registered", ip=ip, target=None, since=now - REGISTRATION_WINDOW
        )
        >= max_per_ip
    ):
        raise QuantaraError(
            ErrorCode.GOV_LOGIN_THROTTLED,
            "Too many new accounts from this network. Try again later.",
            status=429,
        )
    _check_password(password)
    email_norm = email.strip().lower()
    if len(email_norm) > 320 or "@" not in email_norm or "." not in email_norm.split("@")[-1]:
        raise QuantaraError(
            ErrorCode.VALIDATION_FAILED, "Enter a valid e-mail address.", status=400
        )
    if db.scalar(select(AppUser.id).where(AppUser.email == email_norm)) is not None:
        raise QuantaraError(
            ErrorCode.GOV_ACCOUNT_EXISTS,
            "An account with this e-mail already exists. Sign in, or reset your password.",
            status=409,
        )
    user = create_user(
        db,
        email=email_norm,
        password=password,
        display_name=display_name.strip()[:120],
        roles=[Role.INVESTOR.value],
    )
    record_audit(
        db,
        actor=str(user.id),
        action="user.registered",
        target=email_norm,
        outcome="success",
        ip=ip,
    )
    return user


def change_password(
    db: Session, ctx: AuthContext, *, current: str, new: str, ip: str | None
) -> None:
    """Change the password and sign out every other session of this user."""
    user = db.get(AppUser, ctx.user_id)
    if user is None or not _verify(user.password_hash, current):
        record_audit(
            db,
            actor=str(ctx.user_id),
            action="auth.password_change",
            target=ctx.email,
            outcome="failure",
            ip=ip,
        )
        raise QuantaraError(
            ErrorCode.GOV_LOGIN_FAILED, "Your current password is not right.", status=400
        )
    _check_password(new)
    user.password_hash = hash_password(new)
    now = datetime.now(UTC)
    for s in db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ):
        if s.id != ctx.session_id:
            s.revoked_at = now
    record_audit(
        db,
        actor=str(ctx.user_id),
        action="auth.password_change",
        target=ctx.email,
        outcome="success",
        ip=ip,
    )


def issue_reset(
    db: Session, email: str, *, ip: str | None, now: datetime | None = None
) -> tuple[AppUser, str] | None:
    """Create a single-use reset token for an existing, active account (None otherwise). The
    caller never reveals whether the account exists."""
    now = now or datetime.now(UTC)
    email_norm = email.strip().lower()
    if (
        _count_events(
            db, "auth.reset_requested", ip=None, target=email_norm, since=now - RESET_WINDOW
        )
        >= MAX_RESET_REQUESTS
    ):
        return None
    record_audit(
        db,
        actor="anonymous",
        action="auth.reset_requested",
        target=email_norm,
        outcome="success",
        ip=ip,
    )
    user = db.scalar(select(AppUser).where(AppUser.email == email_norm))
    if user is None or not user.is_active:
        return None
    token = secrets.token_urlsafe(32)
    db.add(PasswordReset(id=token_digest(token), user_id=user.id, expires_at=now + RESET_TTL))
    db.flush()
    return user, token


def confirm_reset(
    db: Session, token: str, new_password: str, *, ip: str | None, now: datetime | None = None
) -> AppUser:
    """Set a new password with a reset token; every session of the user is signed out."""
    now = now or datetime.now(UTC)
    row = db.get(PasswordReset, token_digest(token)) if token else None
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise QuantaraError(
            ErrorCode.GOV_RESET_INVALID,
            "This reset link has expired or was already used. Ask for a new one.",
            status=400,
        )
    _check_password(new_password)
    user = db.get(AppUser, row.user_id)
    if user is None or not user.is_active:
        raise QuantaraError(
            ErrorCode.GOV_RESET_INVALID, "This reset link is not valid.", status=400
        )
    user.password_hash = hash_password(new_password)
    row.used_at = now
    for s in db.scalars(
        select(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
    ):
        s.revoked_at = now
    record_audit(
        db,
        actor=str(user.id),
        action="auth.password_reset",
        target=user.email,
        outcome="success",
        ip=ip,
    )
    return user
