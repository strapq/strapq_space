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

target_metadata = Base.metadata


def get_url():
    """Get database URL, converting transaction pooler to session pooler for Alembic.
    
    Supabase transaction pooler (port 6543) doesn't work with Alembic because it
    closes connections after each transaction. Session pooler (port 5432) on the
    same pooler host maintains session state which Alembic needs.
    
    Transaction pooler: postgresql://postgres.REF:PASS@pooler.supabase.com:6543/postgres
    Session pooler:     postgresql://postgres.REF:PASS@pooler.supabase.com:5432/postgres
    """
    url = os.environ.get('DATABASE_URL')
    if url and '.pooler.supabase.com' in url:
        # Simply change port from 6543 (transaction) to 5432 (session)
        url = url.replace(':6543/', ':5432/')
    return url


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
    
    connectable = create_engine(get_url(), poolclass=pool.NullPool)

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
