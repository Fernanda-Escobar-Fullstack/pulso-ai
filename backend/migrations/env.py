"""Connect the database schema to Alembic migrations."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from pulso.core.config import Settings
from pulso.infrastructure.database import models  # noqa: F401
from pulso.infrastructure.database.base import Base

config = context.config

# Keep normal Alembic messages visible in the terminal.
if config.config_file_name is not None and config.file_config.has_section("loggers"):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    """Read the database URL without saving secrets in migration files."""
    # Read the current process environment for every migration command.
    settings = Settings(_env_file=None)
    # Migrations cannot run without a real database connection.
    if settings.database_url is None:
        raise RuntimeError("Set DATABASE_URL before running database migrations")
    return settings.database_url


def run_migrations_offline() -> None:
    """Produce SQL without opening a database connection."""
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Apply schema changes inside a database transaction."""
    config.set_main_option("sqlalchemy.url", get_database_url().replace("%", "%%"))
    section = config.get_section(config.config_ini_section)
    # Alembic needs a database section to build a connection.
    if section is None:
        raise RuntimeError("Missing Alembic database configuration")
    connectable = engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


# Alembic selects the mode requested by the command.
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
