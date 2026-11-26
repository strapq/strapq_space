"""C1 — in-app inbox, recipient matching by phone, incoming deliveries + code privacy.

Run: pytest tests/test_c1_inapp_delivery_code.py
"""
import asyncio
import pathlib
import sys
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from database import Base  # noqa: E402
from models import User, Order, Notification  # noqa: E402
import dependencies  # noqa: E402
import routers.notifications as inbox  # noqa: E402
import routers.orders as orders  # noqa: E402
import routers.handover as handover  # noqa: E402
from services.delivery_codes import issue_codes_for_order, send_code_emails  # noqa: E402


def run(coro):
    return asyncio.run(coro)


async def _db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="U " + uid[:4],
             phone=f"0701{uuid.uuid4().int % 10**7:07d}", roles=["merchant"], active_role="merchant", wallet_balance=0)
    d.update(kw)
    return User(**d)


def _order(merchant, **kw) -> Order:
    d = dict(id=str(uuid.uuid4()), merchant_id=merchant.id, order_type="delivery", status="matched",
             tracking_code="SQ-" + uuid.uuid4().hex[:8], pickup_city="Ikeja", delivery_city="Lekki",
             delivery_address="1 Admiralty Way")
    d.update(kw)
    return Order(**d)


def test_notify_user_writes_inbox_and_mark_read():
    async def go():
        engine, db = await _db()
        u = _user()
        db.add(u)
        await db.commit()
        await dependencies.notify_user(u.id, "Hello", "World", "/x", db)
        await dependencies.notify_user(u.id, "Second", "", "/y", db)
        out = await inbox.list_notifications(limit=30, user=u, db=db)
        assert out["unread"] == 2 and out["items"][0]["title"] == "Second"
        first_id = out["items"][1]["id"]
        await inbox.mark_notifications_read(inbox.MarkReadRequest(ids=[first_id]), user=u, db=db)
        assert (await inbox.list_notifications(limit=30, user=u, db=db))["unread"] == 1
        await inbox.mark_notifications_read(inbox.MarkReadRequest(), user=u, db=db)
        assert (await inbox.list_notifications(limit=30, user=u, db=db))["unread"] == 0
        # Someone else can't see or clear my inbox
        other = _user()
        db.add(other)
        await db.commit()
        assert (await inbox.list_notifications(limit=30, user=other, db=db))["items"] == []
        await engine.dispose()
    run(go())


def test_recipient_matched_by_phone_variants_and_ambiguity():
    async def go():
        engine, db = await _db()
        sender = _user(business_name="Shop")
        rec = _user(phone="0803 123 4567")
        db.add_all([sender, rec])
        await db.commit()
        o = _order(sender, status="pending")
        await orders._apply_recipient(o, SimpleNamespace(recipient_name="Ada", recipient_phone="+234-803-123-4567",
                                                         recipient_email=None), db)
        assert o.recipient_user_id == rec.id
        # Two accounts share the number → don't guess
        db.add(_user(phone="2348031234567"))
        await db.commit()
        o2 = _order(sender, status="pending")
        await orders._apply_recipient(o2, SimpleNamespace(recipient_name=None, recipient_phone="08031234567",
                                                          recipient_email=None), db)
        assert o2.recipient_user_id is None
        # The sender's own number never links to themselves
        assert orders._phone_key("0803") == ""
        await engine.dispose()
    run(go())


def test_incoming_deliveries_and_code_is_private_to_recipient():
    async def go():
        engine, db = await _db()
        sender = _user(business_name="Shop")
        rec = _user()
        driver = _user(roles=["driver"], active_role="driver", full_name="Musa")
        db.add_all([sender, rec, driver])
        await db.commit()
        o = _order(sender, recipient_user_id=rec.id, assigned_driver_id=driver.id)
        closed = _order(sender, recipient_user_id=rec.id, status="delivered")
        db.add_all([o, closed])
        await db.commit()

        feed = await inbox.incoming_deliveries(user=rec, db=db)
        assert [d["order_id"] for d in feed["deliveries"]] == [o.id]
        item = feed["deliveries"][0]
        assert item["sender_name"] == "Shop" and item["driver_name"] == "Musa" and item["code_ready"]
        assert "code" not in item

        # Issuing codes notifies the recipient in-app, without the code in the text
        issued = await issue_codes_for_order(db, o)
        await db.commit()
        await send_code_emails(o, issued, db=db)
        notes = (await db.execute(select(Notification).where(Notification.user_id == rec.id))).scalars().all()
        assert len(notes) == 1 and notes[0].link == "/dashboard"
        codes = [c for _, c in issued]
        assert not any(c in (notes[0].body or "") for c in codes)

        got = await handover.get_delivery_code(o.id, user=rec, db=db)
        assert got["status"] == "active" and got["code"] in codes
        with pytest.raises(HTTPException) as e:
            await handover.get_delivery_code(o.id, user=driver, db=db)
        assert e.value.status_code == 403
        # The driver doesn't see it in an incoming feed either
        assert (await inbox.incoming_deliveries(user=driver, db=db))["deliveries"] == []
        await engine.dispose()
    run(go())
