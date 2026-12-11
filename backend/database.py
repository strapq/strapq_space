# /app/backend/database.py
import os
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base
from sqlalchemy.pool import NullPool

# Load environment variables
load_dotenv(Path(__file__).parent / '.env')

# ====== DATABASE_URL normalisation (pure — unit-tested in tests/test_db_url.py) ======
# Accepts the URL forms Supabase / Render / Heroku-style hosts hand out:
#   postgres://…  postgresql://…  postgresql+asyncpg://…  postgresql+psycopg2://…  sqlite:///…
# The app uses asyncpg (async); Alembic uses psycopg2 (sync). Both read the same DATABASE_URL.
#
# asyncpg rejects libpq-only query params (e.g. ?sslmode=require is a TypeError), so for the
# async driver they are stripped and SSL is passed via connect_args instead. psycopg2 *is*
# libpq, so for the sync driver the libpq params are kept and only non-libpq extras are dropped.

_PG_SCHEMES = ("postgres", "postgresql", "postgresql+asyncpg", "postgresql+psycopg2", "postgresql+psycopg")

# libpq connection params asyncpg does not understand as query-string keys.
_LIBPQ_ONLY_PARAMS = frozenset({
    "sslmode", "sslrootcert", "sslcert", "sslkey", "sslcrl", "sslpassword", "sslcompression",
    "sslsni", "ssl_min_protocol_version", "ssl_max_protocol_version", "requiressl",
    "channel_binding", "gssencmode", "krbsrvname", "target_session_attrs", "connect_timeout",
    "keepalives", "keepalives_idle", "keepalives_interval", "keepalives_count",
    "tcp_user_timeout", "application_name", "fallback_application_name", "options", "service",
})
# Tool-specific extras some providers append (Prisma etc.) — meaningful to neither driver.
_NON_LIBPQ_EXTRAS = frozenset({"pgbouncer", "connection_limit", "pool_timeout", "schema", "supa"})

_SSL_REQUIRED_MODES = frozenset({"require", "verify-ca", "verify-full"})
_SUPABASE_HOST_SUFFIXES = ("supabase.co", "pooler.supabase.com", "supabase.com")


def _is_supabase_host(host: str) -> bool:
    host = (host or "").lower()
    return any(host == s or host.endswith("." + s) for s in _SUPABASE_HOST_SUFFIXES)


def normalize_database_url(url: str, driver: str = "async") -> tuple[str, dict]:
    """Return (sqlalchemy_url, connect_args) for DATABASE_URL and the given driver.

    driver="async" → sqlite+aiosqlite:// or postgresql+asyncpg:// (the app)
    driver="sync"  → sqlite:// or postgresql+psycopg2://           (Alembic)

    Postgres SSL: required when the URL says sslmode=require/verify-ca/verify-full, or when the
    host is a Supabase host (unless sslmode=disable/allow/prefer is given explicitly).
    Pure function: no I/O, no engine creation. The password/netloc is passed through verbatim.
    """
    from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

    if driver not in ("async", "sync"):
        raise ValueError(f"driver must be 'async' or 'sync', got {driver!r}")
    if not url or "://" not in url:
        raise ValueError("DATABASE_URL must be a URL such as postgresql://user:pass@host:5432/db")

    url = url.strip()
    scheme, rest = url.split("://", 1)
    scheme_l = scheme.lower()

    # ---- SQLite (dev/tests): behaviour unchanged ----
    if scheme_l.startswith("sqlite"):
        target = "sqlite+aiosqlite" if driver == "async" else "sqlite"
        return f"{target}://{rest}", {}

    if scheme_l not in _PG_SCHEMES:
        raise ValueError(f"Unsupported DATABASE_URL scheme {scheme!r} (expected postgres/postgresql or sqlite)")

    parts = urlsplit(f"postgresql://{rest}")
    params = parse_qsl(parts.query, keep_blank_values=True)
    sslmode = next((v.strip().lower() for k, v in params if k.lower() == "sslmode"), None)

    if sslmode is not None:
        ssl_required = sslmode in _SSL_REQUIRED_MODES
    else:
        ssl_required = _is_supabase_host(parts.hostname or "")

    if driver == "async":
        kept = [(k, v) for k, v in params
                if k.lower() not in _LIBPQ_ONLY_PARAMS and k.lower() not in _NON_LIBPQ_EXTRAS]
        connect_args = {"ssl": "require"} if ssl_required else {}
        target = "postgresql+asyncpg"
    else:
        kept = [(k, v) for k, v in params if k.lower() not in _NON_LIBPQ_EXTRAS]
        if ssl_required and sslmode is None:
            kept.append(("sslmode", "require"))
        connect_args = {}
        target = "postgresql+psycopg2"

    new_url = urlunsplit((target, parts.netloc, parts.path, urlencode(kept), parts.fragment))
    return new_url, connect_args


def async_engine_options(url: str, connect_args: dict, pool_mode: str = "auto") -> dict:
    """Build kwargs for create_async_engine() safe behind PgBouncer / Supabase Supavisor.

    Two separate prepared-statement caches exist when using SQLAlchemy + asyncpg:
      1. asyncpg's own cache: disabled by `statement_cache_size=0`.
      2. SQLAlchemy's AsyncAdapt_asyncpg_connection LRU cache (defaults to 100!):
         disabled by `prepared_statement_cache_size=0`.
    Leaving #2 at 100 (even with a unique statement-name generator) caches named
    statements per pooled connection and throws InvalidSQLStatementNameError as soon
    as PgBouncer swaps the backend Postgres process between transactions.
    Omitting prepared_statement_name_func + setting both caches to 0 makes asyncpg use
    unnamed statements (`""` + mark_unprepared()), so nothing named lives on the server.
    """
    if url.startswith("sqlite"):
        return {"echo": False}

    # Drop any ?prepared_statement_cache_size=… from the URL? connect_args overrides url.query
    # at dialect connect time, and setting both caches to 0 here guarantees it's off.
    pg_connect_args = {
        "statement_cache_size": 0,             # disables asyncpg statement cache
        "prepared_statement_cache_size": 0,    # disables SQLAlchemy's asyncpg adapter LRU cache
        "command_timeout": 30,
        **connect_args,                        # e.g. ssl="require"
    }

    mode = (pool_mode or "auto").strip().lower()
    if mode == "queue":
        return {
            "pool_size": 10,
            "max_overflow": 5,
            "pool_timeout": 30,
            "pool_recycle": 1800,
            "pool_pre_ping": True,
            "echo": False,
            "connect_args": pg_connect_args,
        }

    # Default ("auto" / "null"): NullPool prevents double-pooling on top of PgBouncer /
    # Supavisor and avoids exhausting Supabase's pooler connection limit.
    return {
        "poolclass": NullPool,
        "echo": False,
        "connect_args": pg_connect_args,
    }


DATABASE_URL = os.environ.get('DATABASE_URL')
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not set. Add it to backend/.env (see .env.example), "
        "e.g. postgresql://user:password@host:5432/dbname"
    )
ASYNC_DATABASE_URL, _url_connect_args = normalize_database_url(DATABASE_URL, driver="async")
engine = create_async_engine(
    ASYNC_DATABASE_URL,
    **async_engine_options(
        ASYNC_DATABASE_URL,
        _url_connect_args,
        pool_mode=os.environ.get("DB_POOL_MODE", "auto"),
    ),
)

# Session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)

# Base class for models
Base = declarative_base()


def add_missing_columns(sync_conn) -> list[str]:
    """
    DEV ONLY (called from server startup when not in production, after create_all).

    create_all creates missing tables but never adds columns to existing ones, so a
    local SQLite database drifts behind models.py. This adds any missing columns as
    plain nullable columns (no constraints) on any dialect. Production schema is
    owned by Alembic and never goes through here.
    """
    from sqlalchemy import inspect, text
    insp = inspect(sync_conn)
    existing_tables = set(insp.get_table_names())
    added = []
    for table_name, table in Base.metadata.tables.items():
        if table_name not in existing_tables:
            continue
        have = {c["name"] for c in insp.get_columns(table_name)}
        for col in table.columns:
            if col.name in have:
                continue
            col_type = col.type.compile(sync_conn.dialect)
            sync_conn.execute(text(f'ALTER TABLE {table_name} ADD COLUMN "{col.name}" {col_type}'))
            added.append(f"{table_name}.{col.name}")
    return added

# Dependency for FastAPI
async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
