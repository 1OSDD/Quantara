"""Operator CLI: ``uv run quantara <command>``.

Commands
  create-user     Create a user (password read from a prompt or QUANTARA_NEW_USER_PASSWORD)
  reset-link      Print a one-hour password-reset link for a user (when e-mail is not set up)
  verify-chain    Verify the decision-record hash chain
  openapi         Print the OpenAPI document (used to generate the TypeScript client)
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys

from sqlalchemy.orm import Session, sessionmaker

from quantara.core.config import get_settings
from quantara.core.db import make_engine, make_session_factory, session_scope


def _session_factory() -> sessionmaker[Session]:
    settings = get_settings()
    return make_session_factory(make_engine(settings.database_url.get_secret_value()))


def cmd_create_user(args: argparse.Namespace) -> int:
    from quantara.governance.auth import create_user

    password = os.environ.get("QUANTARA_NEW_USER_PASSWORD") or getpass.getpass("Password: ")
    with session_scope(_session_factory()) as db:
        user = create_user(
            db,
            email=args.email,
            password=password,
            display_name=args.display_name or "",
            roles=args.role,
        )
        sys.stdout.write(f"Created user {user.email} with roles {', '.join(user.roles)}\n")
    return 0


def cmd_reset_link(args: argparse.Namespace) -> int:
    """For an operator helping a user who forgot their password. The link is printed to this
    terminal only; hand it to the user privately. It works once, for one hour."""
    from quantara.governance.auth import issue_reset

    settings = get_settings()
    with session_scope(_session_factory()) as db:
        issued = issue_reset(db, args.email, ip="cli")
    if issued is None:
        sys.stderr.write("No active account with that e-mail, or too many recent requests.\n")
        return 1
    _user, token = issued
    sys.stdout.write(f"{settings.public_url.rstrip('/')}/reset-password?token={token}\n")
    return 0


def cmd_sync_catalog(_args: argparse.Namespace) -> int:
    from quantara.universe.catalog import sync_catalog

    with session_scope(_session_factory()) as db:
        n = sync_catalog(db)
    sys.stdout.write(f"Catalogue synced: {n} instruments\n")
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    import json

    from quantara.core.config import get_settings
    from quantara.data.ingestion import run_ingestion

    summary = run_ingestion(
        _session_factory(), get_settings(), trigger="cli", symbols=args.symbol or None
    )
    payload = {"status": summary.status, "rows": summary.rows_written, **summary.detail()}
    sys.stdout.write(json.dumps(payload, indent=2, default=str) + "\n")
    return 0 if summary.status in {"ok", "partial", "skipped"} else 1


def cmd_verify_chain(_args: argparse.Namespace) -> int:
    from quantara.governance.chain import verify_chain

    with session_scope(_session_factory()) as db:
        result = verify_chain(db)
    sys.stdout.write(result.model_dump_json(indent=2) + "\n")
    return 0 if result.ok else 1


def cmd_openapi(_args: argparse.Namespace) -> int:
    from quantara.api.app import create_app

    app = create_app(runtime_factory=None)
    sys.stdout.write(json.dumps(app.openapi(), indent=2) + "\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="quantara")
    sub = parser.add_subparsers(dest="command", required=True)

    p_user = sub.add_parser("create-user", help="create a user account")
    p_user.add_argument("--email", required=True)
    p_user.add_argument("--display-name", default="")
    p_user.add_argument(
        "--role",
        action="append",
        required=True,
        choices=["investor", "knowledge_engineer", "auditor", "admin"],
        help="repeat for multiple roles",
    )
    p_user.set_defaults(func=cmd_create_user)

    p_reset = sub.add_parser("reset-link", help="print a password-reset link for a user")
    p_reset.add_argument("--email", required=True)
    p_reset.set_defaults(func=cmd_reset_link)

    sub.add_parser("verify-chain", help="verify the decision-record chain").set_defaults(
        func=cmd_verify_chain
    )
    sub.add_parser("openapi", help="print the OpenAPI document").set_defaults(func=cmd_openapi)
    sub.add_parser("sync-catalog", help="load the instrument catalogue").set_defaults(
        func=cmd_sync_catalog
    )
    p_ing = sub.add_parser("ingest", help="fetch and store daily market data")
    p_ing.add_argument("--symbol", action="append", help="limit to these symbols")
    p_ing.set_defaults(func=cmd_ingest)

    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
