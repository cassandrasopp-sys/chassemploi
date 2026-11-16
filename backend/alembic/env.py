"""Environnement Alembic : réutilise le moteur et les métadonnées de l'application."""

from __future__ import annotations

from logging.config import fileConfig

import app.models  # noqa: F401 — enregistre toutes les tables dans les métadonnées
from alembic import context
from app.db.base import Base, UTCDateTime, engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def render_item(type_, obj, autogen_context):
    """Rend le type applicatif UTCDateTime comme un DateTime standard dans les migrations générées."""
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations_offline() -> None:
    context.configure(
        url=str(engine.url), target_metadata=target_metadata, literal_binds=True, render_item=render_item
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_item=render_item,
            # Mode « batch » : indispensable pour modifier des tables sous SQLite.
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
