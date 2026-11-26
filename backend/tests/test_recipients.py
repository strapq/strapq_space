"""
"Who receives it?" — web orders need recipient details or an explicit "I'm receiving it myself";
recent recipients and the on-strapQ lookup.

Run:  python -m pytest tests/test_recipients.py -q
"""
import asyncio
import pathlib
import sys
import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database import Base, get_db  # noqa: E402
from models import User, Order  # noqa: E402
from dependencies import create_access_token  # noqa: E402
from services.shipment_service import ensure_recipient, apply_recipient  # noqa: E402
import routers.recipients as recipients  # noqa: E402


def run(coro):
    return asyncio.run(coro)


def _user(**kw):
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="Ada Obi", phone="08031110000",
             roles=["merchant"], active_role="merchant")
    d.update(kw)
    return User(**d)


def _data(**kw):
    d = dict(recipient_name=None, recipient_phone=None, recipient_email=None, recipient_is_sender=None)
    d.update(kw)
    return SimpleNamespace(**d)


def test_web_orders_must_name_a_recipient_or_confirm_self():
    with pytest.raises(HTTPException) as e:
        ensure_recipient(_data(), "delivery", "web")
    assert e.value.status_code == 422 and e.value.detail["code"] == "recipient_required"
    ensure_recipient(_data(recipient_phone="0809"), "delivery", "web")
    ensure_recipient(_data(recipient_email="a@b.ng"), "delivery", "web")
    ensure_recipient(_data(recipient_is_sender=True), "delivery", "web")
    # API / bulk keep the old default; storage orders have no recipient
    ensure_recipient(_data(), "delivery", "api")
    ensure_recipient(_data(), "delivery", "bulk")
    ensure_recipient(_data(), "storage", "web")


def test_self_recipient_uses_sender_details_and_no_extra_code():
    async def go():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
        sender = _user()
        other = _user(phone="08097776666", email="tolu@x.ng")
        db.add_all([sender, other])
        await db.commit()

        o = Order(id=str(uuid.uuid4()), tracking_code="SQ-R1", merchant_id=sender.id, order_type="delivery")
        await apply_recipient(o, _data(recipient_is_sender=True, recipient_email="ignored@x.ng"), db, sender=sender)
        assert o.off_platform_recipient_name == "Ada Obi" and o.off_platform_recipient_phone == "08031110000"
        assert o.recipient_email is None and o.recipient_user_id is None   # code goes to the sender's account

        o2 = Order(id=str(uuid.uuid4()), tracking_code="SQ-R2", merchant_id=sender.id, order_type="delivery")
        await apply_recipient(o2, _data(recipient_name="Tolu", recipient_phone="+234 809 777 6666"), db, sender=sender)
        assert o2.recipient_user_id == other.id                             # matched by phone
        await db.close()
        await engine.dispose()
    run(go())


def test_recent_recipients_and_lookup():
    async def go():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
        sender = _user()
        tolu = _user(phone="08097776666", email="tolu@x.ng")
        db.add_all([sender, tolu])
        for i, (name, phone) in enumerate([("Tolu", "08097776666"), ("Tolu", "+2348097776666"),
                                           ("Ngozi", "08055554444"), ("Me", "08031110000")]):
            db.add(Order(id=str(uuid.uuid4()), tracking_code=f"SQ-{i}", merchant_id=sender.id, order_type="delivery",
                         off_platform_recipient_name=name, off_platform_recipient_phone=phone,
                         delivery_address="5 Allen Ave", delivery_city="Ikeja", delivery_state="Lagos"))
        await db.commit()

        app = FastAPI()
        app.include_router(recipients.router)

        async def _get_db():
            yield db
        app.dependency_overrides[get_db] = _get_db
        h = {"Authorization": f"Bearer {create_access_token({'sub': sender.id})}"}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
            r = (await c.get("/api/recipients/recent", headers=h)).json()["recipients"]
            assert sorted(x["name"] for x in r) == ["Ngozi", "Tolu"]          # de-duplicated, self excluded
            assert r[0]["delivery_location"]["city"] == "Ikeja"
            assert (await c.get("/api/recipients/lookup", headers=h, params={"phone": "0809 777 6666"})).json() == \
                {"on_strapq": True, "is_you": False}
            assert (await c.get("/api/recipients/lookup", headers=h, params={"email": "nobody@x.ng"})).json()["on_strapq"] is False
            assert (await c.get("/api/recipients/lookup", headers=h, params={"phone": "08031110000"})).json()["is_you"] is True
            assert (await c.get("/api/recipients/recent")).status_code in (401, 403)
        await db.close()
        await engine.dispose()
    run(go())

