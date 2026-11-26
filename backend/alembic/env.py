from logging.config import fileConfig
import os
import re
from pathlib import Path
from dotenv import load_dotenv

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

# Load environment variables
load_dotenv(Path(__file__).parent.parent / '.env')

# this is the Alembic Config object
config = context.config

# Interpret the config file for Python logging.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import models for autogenerate
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))
from models import Base
from database import normalize_database_url

target_metadata = Base.metadata


def get_url_and_connect_args():
    """Get the sync (psycopg2) database URL for Alembic from the same DATABASE_URL the app uses.

    Accepts postgres://, postgresql://, postgresql+asyncpg:// and sqlite URLs; Alembic runs
    synchronously, so the URL is normalised to postgresql+psycopg2:// (or plain sqlite://).
    MIGRATIONS_DATABASE_URL, if set, takes precedence (e.g. Supabase's direct 5432 connection).

    Supabase transaction pooler (port 6543) doesn't work with Alembic because it
    closes connections after each transaction. Session pooler (port 5432) on the
    same pooler host maintains session state which Alembic needs.

    Transaction pooler: postgresql://postgres.REF:PASS@pooler.supabase.com:6543/postgres
    Session pooler:     postgresql://postgres.REF:PASS@pooler.supabase.com:5432/postgres
    """
    url = os.environ.get('MIGRATIONS_DATABASE_URL') or os.environ.get('DATABASE_URL')
    if not url:
        raise RuntimeError("DATABASE_URL (or MIGRATIONS_DATABASE_URL) must be set to run Alembic")
    if '.pooler.supabase.com' in url:
        # Simply change port from 6543 (transaction) to 5432 (session)
        url = url.replace(':6543/', ':5432/')
    return normalize_database_url(url, driver="sync")


def get_url():
    return get_url_and_connect_args()[0]


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode."""
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    from sqlalchemy import create_engine
    
    url, connect_args = get_url_and_connect_args()
    connectable = create_engine(url, poolclass=pool.NullPool, connect_args=connect_args)

    with connectable.connect() as connection:
        context.configure(
            connection=connection, target_metadata=target_metadata
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
