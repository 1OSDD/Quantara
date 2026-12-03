"""Alembic environment. The URL comes from settings (QUANTARA_DATABASE_URL) or ``-x url=...``."""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine

from quantara.account import models as _account_models  # noqa: F401  (register tables)
from quantara.core.config import get_settings
from quantara.core.db import Base
from quantara.data import models as _data_models  # noqa: F401
from quantara.governance import models as _governance_models  # noqa: F401
from quantara.knowledge import models as _knowledge_models  # noqa: F401
from quantara.monitoring import models as _monitoring_models  # noqa: F401
from quantara.portfolio import models as _portfolio_models  # noqa: F401

target_metadata = Base.metadata


def _url() -> str:
    x_args = context.get_x_argument(as_dictionary=True)
    return x_args.get("url") or get_settings().database_url.get_secret_value()


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
