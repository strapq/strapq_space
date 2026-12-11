# Unit tests for database.normalize_database_url — pure string handling, no DB connection.
#
#   cd backend; python -m pytest tests/test_db_url.py -q -p no:cacheprovider

import os
import sys
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# database.py builds an engine at import time; a local SQLite URL keeps that offline.
os.environ.setdefault("DATABASE_URL", "sqlite:///./strapq.db")

from database import normalize_database_url, async_engine_options  # noqa: E402

SUPA_POOLER = "postgres.abcd:p%40ss@aws-0-eu-west-2.pooler.supabase.com:6543/postgres"
SUPA_DIRECT = "postgres:secret@db.abcd.supabase.co:5432/postgres"


def _q(url):
    return parse_qs(urlsplit(url).query)


# ---------- scheme handling ----------

@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+asyncpg", "postgresql+psycopg2"])
def test_async_scheme_normalised(scheme):
    url, _ = normalize_database_url(f"{scheme}://u:p@localhost:5432/db", "async")
    assert url == "postgresql+asyncpg://u:p@localhost:5432/db"


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+asyncpg", "postgresql+psycopg2"])
def test_sync_scheme_normalised(scheme):
    url, args = normalize_database_url(f"{scheme}://u:p@localhost:5432/db", "sync")
    assert url == "postgresql+psycopg2://u:p@localhost:5432/db"
    assert args == {}


def test_plain_local_postgres_has_no_ssl():
    _, args = normalize_database_url("postgresql://u:p@localhost:5432/db", "async")
    assert args == {}


def test_unsupported_scheme_rejected():
    with pytest.raises(ValueError):
        normalize_database_url("mysql://u:p@h/db")
    with pytest.raises(ValueError):
        normalize_database_url("")
    with pytest.raises(ValueError):
        normalize_database_url("postgresql://u:p@h/db", driver="bogus")


# ---------- sslmode / libpq params ----------

def test_async_strips_sslmode_and_sets_ssl():
    url, args = normalize_database_url("postgresql://u:p@db.example.com:5432/db?sslmode=require", "async")
    assert "sslmode" not in url
    assert url == "postgresql+asyncpg://u:p@db.example.com:5432/db"
    assert args == {"ssl": "require"}


@pytest.mark.parametrize("mode", ["verify-ca", "verify-full", "REQUIRE"])
def test_async_verify_modes_require_ssl(mode):
    _, args = normalize_database_url(f"postgresql://u:p@h:5432/db?sslmode={mode}", "async")
    assert args == {"ssl": "require"}


def test_async_strips_other_libpq_params_but_keeps_unknown():
    url, _ = normalize_database_url(
        "postgresql://u:p@h:5432/db?sslmode=prefer&connect_timeout=10&application_name=x"
        "&target_session_attrs=read-write&pgbouncer=true&prepared_statement_cache_size=0",
        "async",
    )
    q = _q(url)
    assert set(q) == {"prepared_statement_cache_size"}


def test_sync_keeps_libpq_params_drops_extras():
    url, args = normalize_database_url(
        "postgres://u:p@h:5432/db?sslmode=verify-full&connect_timeout=10&pgbouncer=true", "sync"
    )
    q = _q(url)
    assert q["sslmode"] == ["verify-full"]
    assert q["connect_timeout"] == ["10"]
    assert "pgbouncer" not in q
    assert args == {}


# ---------- Supabase hosts ----------

def test_supabase_pooler_async_gets_ssl_and_keeps_port():
    url, args = normalize_database_url(f"postgresql://{SUPA_POOLER}", "async")
    assert url == f"postgresql+asyncpg://{SUPA_POOLER}"   # port 6543 + encoded password untouched
    assert args == {"ssl": "require"}


def test_supabase_direct_async_gets_ssl():
    _, args = normalize_database_url(f"postgres://{SUPA_DIRECT}", "async")
    assert args == {"ssl": "require"}


def test_supabase_sync_adds_sslmode_require():
    url, _ = normalize_database_url(f"postgresql://{SUPA_DIRECT}", "sync")
    assert _q(url)["sslmode"] == ["require"]


def test_supabase_sync_respects_explicit_sslmode():
    url, _ = normalize_database_url(f"postgresql://{SUPA_DIRECT}?sslmode=verify-full", "sync")
    assert _q(url)["sslmode"] == ["verify-full"]


def test_explicit_disable_wins_over_supabase_host():
    _, args = normalize_database_url(f"postgresql://{SUPA_DIRECT}?sslmode=disable", "async")
    assert args == {}


def test_lookalike_host_is_not_supabase():
    _, args = normalize_database_url("postgresql://u:p@notsupabase.co:5432/db", "async")
    assert args == {}


def test_password_with_special_chars_preserved():
    raw = "postgresql://user:Pa%3Ass%2Fw%40rd@db.abcd.supabase.co:5432/postgres?sslmode=require"
    url, _ = normalize_database_url(raw, "async")
    assert url == "postgresql+asyncpg://user:Pa%3Ass%2Fw%40rd@db.abcd.supabase.co:5432/postgres"


# ---------- SQLite unchanged ----------

def test_sqlite_async():
    assert normalize_database_url("sqlite:///./strapq.db", "async") == ("sqlite+aiosqlite:///./strapq.db", {})
    assert normalize_database_url("sqlite+aiosqlite:///./strapq.db", "async") == ("sqlite+aiosqlite:///./strapq.db", {})


def test_sqlite_sync():
    assert normalize_database_url("sqlite+aiosqlite:///./strapq.db", "sync") == ("sqlite:///./strapq.db", {})
    assert normalize_database_url("sqlite:///./strapq.db", "sync") == ("sqlite:///./strapq.db", {})


# ---------- PgBouncer / Supavisor pool + prepared statement cache ----------

def test_pg_engine_disables_both_prepared_statement_caches_and_uses_nullpool():
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    url, connect_args = normalize_database_url(f"postgresql://{SUPA_POOLER}", "async")
    opts = async_engine_options(url, connect_args)
    assert opts["poolclass"] is NullPool
    assert opts["connect_args"]["statement_cache_size"] == 0
    assert opts["connect_args"]["prepared_statement_cache_size"] == 0
    assert "prepared_statement_name_func" not in opts["connect_args"]
    assert opts["connect_args"]["ssl"] == "require"

    # Smoke-test creating the real asyncpg engine + verify connect kwargs passed to dialect
    eng = create_async_engine(url, **opts)
    assert isinstance(eng.sync_engine.pool, NullPool)


def test_sqlite_engine_options_simple():
    assert async_engine_options("sqlite+aiosqlite:///./strapq.db", {}) == {"echo": False}
