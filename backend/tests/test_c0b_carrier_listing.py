"""
Provider onboarding: carrier listing is one-per-company and editable, and
coverage zones use the *_cities keys every reader expects. In-memory SQLite.

Run:  python -m pytest tests/test_c0b_carrier_listing.py -q
"""
import asyncio
import pathlib
import sys
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base  # noqa: E402
from models import User, LogisticsPartner  # noqa: E402
from schemas import CoverageZone, LogisticsPartnerCreate, LogisticsPartnerUpdate  # noqa: E402
import routers.partners as partners  # noqa: E402


def run(coro):
    return asyncio.run(coro)


async def _db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


def _provider(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="Prov",
             phone="0800", roles=["provider"], active_role="provider", wallet_balance=0,
             business_name="Swift Movers", offers_transportation=False, offers_warehousing=True)
    d.update(kw)
    return User(**d)


def test_coverage_zone_accepts_canonical_and_legacy_keys():
    a = CoverageZone(origin_cities=["Lagos"], destination_cities=["Ibadan"])
    b = CoverageZone(origin=["Lagos"], destination=["Ibadan"])
    assert a.model_dump() == b.model_dump() == {"origin_cities": ["Lagos"], "destination_cities": ["Ibadan"]}


def test_create_then_duplicate_is_409_and_sets_transport_flag():
    async def go():
        engine, db = await _db()
        u = _provider()
        db.add(u)
        await db.commit()

        body = LogisticsPartnerCreate(coverage_zones=[{"origin_cities": ["Lagos"], "destination_cities": ["Abuja"]}])
        res = await partners.register_logistics_partner(body, user=u, db=db)
        assert res["id"]

        p = (await db.execute(select(LogisticsPartner))).scalars().one()
        assert p.business_name == "Swift Movers"          # prefilled from profile
        assert p.coverage_zones == [{"origin_cities": ["Lagos"], "destination_cities": ["Abuja"]}]
        await db.refresh(u)
        assert u.offers_transportation is True
        assert "logistics" in u.roles

        with pytest.raises(HTTPException) as e:
            await partners.register_logistics_partner(body, user=u, db=db)
        assert e.value.status_code == 409
        await engine.dispose()
    run(go())


def test_get_and_update_my_listing():
    async def go():
        engine, db = await _db()
        u = _provider(offers_transportation=True)
        db.add(u)
        db.add(LogisticsPartner(user_id=u.id, business_name="Swift Movers", pricing_model="static",
                                coverage_zones=[], static_rates={}))
        await db.commit()

        me = await partners.get_my_partner_profile(partner_id=None, user=u, db=db)
        assert me["business_name"] == "Swift Movers"
        assert me["is_active"] is True
        assert len(me["listings"]) == 1
        assert "allow_driver_negotiation" in me        # dispatch settings still included

        upd = LogisticsPartnerUpdate(
            description="Same-day Lagos",
            coverage_zones=[{"origin": ["Ikeja"], "destination": ["Lekki"]}],  # legacy keys normalised
            pricing_model="dynamic", base_drop_fee=1200, price_per_km=90,
        )
        out = await partners.update_my_partner_profile(upd, partner_id=None, user=u, db=db)
        assert out["description"] == "Same-day Lagos"
        assert out["pricing_model"] == "dynamic"
        assert out["base_drop_fee"] == 1200
        assert out["coverage_zones"] == [{"origin_cities": ["Ikeja"], "destination_cities": ["Lekki"]}]

        paused = await partners.update_my_partner_profile(LogisticsPartnerUpdate(is_active=False),
                                                          partner_id=None, user=u, db=db)
        assert paused["is_active"] is False
        assert paused["description"] == "Same-day Lagos"   # untouched fields kept

        with pytest.raises(HTTPException) as e:
            await partners.update_my_partner_profile(LogisticsPartnerUpdate(business_name="  "),
                                                     partner_id=None, user=u, db=db)
        assert e.value.status_code == 400
        await engine.dispose()
    run(go())


def test_update_rejects_bad_pricing_model():
    with pytest.raises(Exception):
        LogisticsPartnerUpdate(pricing_model="surge")


def test_no_listing_is_404():
    async def go():
        engine, db = await _db()
        u = _provider()
        db.add(u)
        await db.commit()
        with pytest.raises(HTTPException) as e:
            await partners.get_my_partner_profile(partner_id=None, user=u, db=db)
        assert e.value.status_code == 404
        await engine.dispose()
    run(go())
