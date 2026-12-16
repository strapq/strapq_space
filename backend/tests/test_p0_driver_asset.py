"""
P0-6: driver vehicle onboarding must produce a matchable delivery Asset.
In-memory SQLite; no network.

Run:  python -m pytest tests/test_p0_driver_asset.py -q
"""
import asyncio
import importlib.util
import pathlib
import sys
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI
from sqlalchemy import select, func, create_engine
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from dependencies import get_current_user  # noqa: E402
from models import User, Asset  # noqa: E402
from services.matching import find_eligible_drivers, DELIVERY_ASSET_TYPES  # noqa: E402
from services.vehicle_class import VEHICLE_TYPES  # noqa: E402
import routers.driver_vehicle as dv  # noqa: E402


def run(coro):
    return asyncio.run(coro)


async def _session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


def _driver(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="Driver",
             phone="0800", roles=["driver"], active_role="driver")
    d.update(kw)
    return User(**d)


def _app(db, user_id):
    app = FastAPI()
    app.include_router(dv.router)

    async def _db():
        yield db

    async def _cu():
        return (await db.execute(select(User).where(User.id == user_id))).scalar_one()
    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = _cu
    return app


async def _assets(db, uid):
    return (await db.execute(select(Asset).where(Asset.owner_id == uid))).scalars().all()


def test_every_driver_vehicle_type_is_matchable():
    assert set(dv.DRIVER_VEHICLE_TYPES) <= DELIVERY_ASSET_TYPES
    assert set(VEHICLE_TYPES) <= DELIVERY_ASSET_TYPES


def test_onboarding_creates_then_updates_single_asset():
    async def scenario():
        engine, db = await _session()
        d = _driver()
        db.add(d)
        await db.commit()
        uid = d.id
        app = _app(db, uid)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            r = await c.post("/api/driver/vehicle", json={
                "vehicle_type": "motorcycle", "vehicle_plate": "lag-123aa", "vehicle_color": "red",
                "vehicle_make": "Bajaj", "vehicle_model_name": "Boxer", "vehicle_fuel_type": "petrol"})
            assert r.status_code == 422, "a vehicle photo is required"
            r = await c.post("/api/driver/vehicle", json={
                "vehicle_type": "motorcycle", "vehicle_plate": "lag-123aa", "vehicle_color": "red",
                "vehicle_make": "Bajaj", "vehicle_model_name": "Boxer",
                "vehicle_photo_url": "https://cdn.example.com/bike.jpg"})
            assert r.status_code == 400 and "powers" in r.text, "fuel type is required"
            r = await c.post("/api/driver/vehicle", json={
                "vehicle_type": "motorcycle", "vehicle_plate": "lag-123aa", "vehicle_color": "red",
                "vehicle_make": "Bajaj", "vehicle_model_name": "Boxer", "vehicle_fuel_type": "jet-fuel",
                "vehicle_photo_url": "https://cdn.example.com/bike.jpg"})
            assert r.status_code == 400
            r = await c.post("/api/driver/vehicle", json={
                "vehicle_type": "motorcycle", "vehicle_plate": "lag-123aa", "vehicle_color": "red",
                "vehicle_make": "Bajaj", "vehicle_model_name": "Boxer", "vehicle_fuel_type": "Electric",
                "vehicle_photo_url": "https://cdn.example.com/bike.jpg"})
            assert r.status_code == 200, r.text
            assert r.json()["vehicle"]["vehicle_fuel_type"] == "electric"
            assets = await _assets(db, uid)
            assert len(assets) == 1
            a = assets[0]
            assert (a.asset_type, a.status, a.registration_number) == ("motorcycle", "available", "LAG-123AA")
            assert a.size_class == "micro" and a.wheeler_type == 2 and a.fuel_type == "electric"
            assert a.name == "Bajaj Boxer (LAG-123AA)"

            r = await c.put("/api/driver/vehicle", json={
                "vehicle_type": "car", "vehicle_plate": "ABC-999XY", "vehicle_make": "Toyota", "vehicle_color": "silver"})
            assert r.status_code == 200, r.text
            assets = await _assets(db, uid)
            assert len(assets) == 1 and assets[0].id == a.id
            await db.refresh(assets[0])
            assert (assets[0].asset_type, assets[0].registration_number) == ("car", "ABC-999XY")
            assert assets[0].fuel_type == "electric", "edit without a fuel type keeps the one on file"
            from models import User as _U
            driver = await db.get(_U, uid)
            await db.refresh(driver)
            assert driver.vehicle_photo_url == "https://cdn.example.com/bike.jpg", "edit keeps the photo on file"
        await engine.dispose()
    run(scenario())


def test_onboarded_driver_is_found_by_matcher():
    async def scenario():
        engine, db = await _session()
        d = _driver(verification_status="verified", driver_status="online",
                    current_lat=6.5244, current_lng=3.3792, current_city_key="lagos",
                    last_location_at=datetime.now(timezone.utc))
        db.add(d)
        await db.commit()
        uid = d.id
        assert await find_eligible_drivers(6.5244, 3.3792, city_keys={"lagos"}, db=db) == []
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=_app(db, uid)), base_url="http://t") as c:
            r = await c.post("/api/driver/vehicle", json={"vehicle_type": "bike", "vehicle_plate": "KJA-1", "vehicle_color": "black",
                                                          "vehicle_fuel_type": "petrol",
                                                          "vehicle_photo_url": "https://cdn.example.com/b.jpg"})
            assert r.status_code == 200, r.text
        found = await find_eligible_drivers(6.5244, 3.3792, city_keys={"lagos"}, db=db)
        assert [f["driver_id"] for f in found] == [uid]
        await engine.dispose()
    run(scenario())


def test_backfill_migration_is_idempotent():
    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    path = ROOT / "alembic" / "versions" / "c9d0e1f2a3b4_backfill_driver_delivery_assets.py"
    spec = importlib.util.spec_from_file_location("mig_c9d0", path)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(User.__table__.insert(), [
            dict(id="d1", email="d1@t", password_hash="x", full_name="A", phone="1",
                 driver_onboarding_complete=True, vehicle_type="van", vehicle_plate="P1",
                 vehicle_make="Ford", vehicle_model_name="Transit"),
            dict(id="d2", email="d2@t", password_hash="x", full_name="B", phone="2",
                 driver_onboarding_complete=True, vehicle_type="bike", vehicle_plate="P2",
                 vehicle_make=None, vehicle_model_name=None),
            dict(id="d3", email="d3@t", password_hash="x", full_name="C", phone="3",
                 driver_onboarding_complete=False, vehicle_type="car", vehicle_plate="P3",
                 vehicle_make=None, vehicle_model_name=None),
        ])
        conn.execute(Asset.__table__.insert(), [dict(id="a2", owner_id="d2", name="x", asset_type="bike")])
        for _ in range(2):
            with Operations.context(MigrationContext.configure(conn)):
                mig.upgrade()
        rows = conn.execute(select(Asset.owner_id, Asset.asset_type, Asset.name, Asset.status)).all()
    assert sorted(r[0] for r in rows) == ["d1", "d2"]
    d1 = [r for r in rows if r[0] == "d1"][0]
    assert d1[1:] == ("van", "Ford Transit (P1)", "available")
