"""
Step 8: provider order scoping (replaces JSON .contains) + production config guards.

Run:  python -m pytest tests/test_p0_scope_config.py -q
"""
import asyncio
import os
import pathlib
import subprocess
import sys
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, Asset, Order  # noqa: E402
from services.order_scope import carrier_order_filter, orders_for_assets_filter  # noqa: E402


def _order(merchant_id, code, **kw):
    return Order(id=str(uuid.uuid4()), tracking_code=code, merchant_id=merchant_id,
                 order_type="delivery", **kw)


def test_carrier_scope_counts_carried_not_offered():
    async def scenario():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
        now = datetime.now(timezone.utc)
        m = User(id="m", email="m@t", password_hash="x", full_name="M", phone="1")
        p = User(id="p", email="p@t", password_hash="x", full_name="P", phone="2",
                 roles=["provider"], active_role="provider")
        db.add_all([m, p, Asset(id="a1", owner_id="p", name="Van", asset_type="van")])
        await db.flush()
        db.add_all([
            _order("m", "OFFERED", status="dispatched", assigned_assets=["a1"], job_offered_at=now),
            _order("m", "OFFER-CANCELLED", status="cancelled", assigned_assets=["a1"], job_offered_at=now),
            _order("m", "ACCEPTED", status="in_transit", assigned_assets=["a1"],
                   job_offered_at=now, job_accepted_at=now),
            _order("m", "DIRECT", status="delivered", assigned_assets=["a1"]),
            _order("m", "AS-DRIVER", status="matched", assigned_driver_id="p"),
            _order("m", "OTHER", status="delivered", assigned_assets=["zzz"]),
        ])
        await db.commit()

        rows = (await db.execute(select(Order.tracking_code).where(carrier_order_filter("p", ["a1"])))).all()
        assert sorted(r[0] for r in rows) == ["ACCEPTED", "AS-DRIVER", "DIRECT"]
        rows = (await db.execute(select(Order.tracking_code).where(orders_for_assets_filter(["a1"])))).all()
        assert sorted(r[0] for r in rows) == ["ACCEPTED", "DIRECT"]
        rows = (await db.execute(select(Order.tracking_code).where(carrier_order_filter("p", [])))).all()
        assert [r[0] for r in rows] == ["AS-DRIVER"]
        await engine.dispose()
    asyncio.run(scenario())


def _import_config(**env):
    e = {**os.environ, **env}
    return subprocess.run([sys.executable, "-c", "import config"], cwd=str(ROOT),
                          env=e, capture_output=True, text=True)


def test_production_refuses_insecure_config():
    r = _import_config(ENVIRONMENT="production", SECRET_KEY="", PAYSTACK_SECRET_KEY="sk")
    assert r.returncode != 0 and "SECRET_KEY must be set" in r.stderr
    r = _import_config(ENVIRONMENT="production", SECRET_KEY="s", PAYSTACK_SECRET_KEY="")
    assert r.returncode != 0 and "PAYSTACK_SECRET_KEY must be set" in r.stderr
    r = _import_config(ENVIRONMENT="production", SECRET_KEY="s", PAYSTACK_SECRET_KEY="sk",
                       STORAGE_BACKEND="local")
    assert r.returncode != 0 and "requires R2 storage" in r.stderr


def test_development_still_boots_without_secrets():
    r = _import_config(ENVIRONMENT="development", SECRET_KEY="", PAYSTACK_SECRET_KEY="")
    assert r.returncode == 0, r.stderr
