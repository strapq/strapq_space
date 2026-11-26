"""C2 — partner advisor: profiles, explainable scoring, corridor filtering, endpoints don't crash.

Run: pytest tests/test_c2_partner_advisor.py
"""
import asyncio
import pathlib
import sys
import uuid

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from database import Base  # noqa: E402
from models import User, Asset, LogisticsPartner, PartnerConnection  # noqa: E402
from services import partner_advisor  # noqa: E402
import routers.ai as ai  # noqa: E402


def run(coro):
    return asyncio.run(coro)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="U",
             phone=f"0701{uuid.uuid4().int % 10**7:07d}", roles=["provider"], active_role="provider",
             wallet_balance=0, business_slug=f"b-{uid[:6]}")
    d.update(kw)
    return User(**d)


async def _setup():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
    merchant = _user(roles=["merchant"], active_role="merchant", business_state="Lagos",
                     industry_vertical="pharma", annual_shipment_volume="200-1000/month")
    cold_owner = _user(business_name="ColdLink", trust_tier="gold", business_city="Ikeja", business_state="Lagos")
    cheap_owner = _user(business_name="BudgetBikes", trust_tier="newbie")
    far_owner = _user(business_name="NorthHaul", trust_tier="diamond")
    db.add_all([merchant, cold_owner, cheap_owner, far_owner])
    await db.commit()
    cold = LogisticsPartner(user_id=cold_owner.id, business_name="ColdLink", is_verified=True, is_active=True,
                            coverage_states=["Lagos", "Oyo"], static_rates={"_interstate": 9000}, rating=4.8,
                            completed_jobs=120)
    cheap = LogisticsPartner(user_id=cheap_owner.id, business_name="BudgetBikes", is_active=True,
                             coverage_states=["Lagos", "Oyo"], static_rates={"_interstate": 6000}, rating=3.9)
    far = LogisticsPartner(user_id=far_owner.id, business_name="NorthHaul", is_verified=True, is_active=True,
                           coverage_states=["Kano", "Kaduna"], rating=5.0, completed_jobs=500)
    db.add_all([cold, cheap, far])
    db.add_all([
        Asset(owner_id=cold_owner.id, name="Reefer 1", asset_type="reefer_truck", city="Lagos"),
        Asset(owner_id=cold_owner.id, name="Van 1", asset_type="van", city="Lagos"),
        _user(company_id=cheap_owner.id, roles=["driver"], active_role="driver", vehicle_type="motorcycle"),
        _user(company_id=cheap_owner.id, roles=["driver"], active_role="driver", vehicle_type="motorcycle"),
    ])
    await db.commit()
    return engine, db, merchant, cold, cheap, far


def test_profiles_include_fleet_cold_chain_and_connection():
    async def go():
        engine, db, merchant, cold, cheap, far = await _setup()
        db.add(PartnerConnection(business_id=merchant.id, partner_id=cold.id, status="approved"))
        await db.commit()
        profiles = {p["business_name"]: p for p in await partner_advisor.build_profiles(db, [cold, cheap], merchant.id)}
        assert profiles["ColdLink"]["cold_chain"] and profiles["ColdLink"]["fleet"]["reefer_truck"] == 1
        assert "Interstate freight" in profiles["ColdLink"]["speed_tags"]
        assert profiles["ColdLink"]["connection"] == "approved"
        assert profiles["BudgetBikes"]["fleet"] == {"motorcycle": 2}
        assert "Same-day" in profiles["BudgetBikes"]["speed_tags"]
        assert profiles["ColdLink"]["hub"] == "Ikeja, Lagos"
        await engine.dispose()
    run(go())


def test_ranking_follows_priority_and_drops_carriers_off_route():
    async def go():
        engine, db, merchant, cold, cheap, far = await _setup()
        route = [{"from": "Ikeja", "to": "Ibadan"}]
        cold_first = await partner_advisor.advise(db, merchant, corridors=route, priority="cold_chain")
        names = [r["business_name"] for r in cold_first["recommendations"]]
        assert names[0] == "ColdLink"
        assert "NorthHaul" not in names                      # doesn't serve Lagos → Oyo
        top = cold_first["recommendations"][0]
        assert any("cold-chain" in r for r in top["reasons"]) and top["price_estimate"] == 9000
        assert "_partner" not in top

        cost_first = await partner_advisor.advise(db, merchant, corridors=route, priority="cost")
        assert cost_first["recommendations"][0]["business_name"] == "BudgetBikes"
        assert any("10–15%" in t for t in cost_first["tips"])     # high monthly volume tip
        # No corridors → only carriers serving the merchant's home state (Lagos)
        home = await partner_advisor.advise(db, merchant, corridors=[], priority="reliability")
        assert [r["business_name"] for r in home["recommendations"]] == ["ColdLink", "BudgetBikes"]
        await engine.dispose()
    run(go())


def test_ai_endpoints_work_without_llm(monkeypatch):
    async def go():
        engine, db, merchant, *_ = await _setup()
        monkeypatch.setattr(ai, "get_ai_status", lambda: {"configured": False})
        out = await ai.ai_partner_advisor(
            ai.PartnerAdvisorRequest(corridors=[{"from": "Lagos", "to": "Oyo"}], priority="speed"),
            user=merchant, db=db)
        assert out["ai_powered"] is False and out["recommendations"]
        assert out["recommendations"][0]["business_name"] == "BudgetBikes"
        rec = await ai.ai_recommend_partners(user=merchant, db=db)   # used to crash on missing fields
        assert "recommendations" in rec
        await engine.dispose()
    run(go())
