# /app/backend/routers/recipients.py
# Helpers for the "who receives it?" step of a new order.
#
#   GET /api/recipients/recent            people this business/person sent to before (newest first)
#   GET /api/recipients/lookup?phone=&email=   does this recipient have a strapQ account?
#                                              (yes → the delivery code also appears in their app)

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import Actor, require_permission
from models import Order, User
from services.shipment_service import _account_by_phone, _phone_key

router = APIRouter(tags=["Orders"])


@router.get("/api/recipients/recent")
async def recent_recipients(
    limit: int = Query(8, ge=1, le=20),
    actor: Actor = Depends(require_permission("orders:create")),
    db: AsyncSession = Depends(get_db),
):
    owner = actor.owner
    rows = (await db.execute(
        select(Order.off_platform_recipient_name, Order.off_platform_recipient_phone, Order.recipient_email,
               Order.delivery_address, Order.delivery_city, Order.delivery_state, Order.created_at)
        .where(Order.merchant_id == owner.id, Order.off_platform_recipient_phone.isnot(None))
        .order_by(Order.created_at.desc()).limit(200)
    )).all()
    seen, out = set(), []
    own = _phone_key(owner.phone)
    for name, phone, email, address, city, state, _ in rows:
        key = _phone_key(phone) or (phone or "").strip()
        if not key or key in seen or key == own:          # skip duplicates and "myself"
            continue
        seen.add(key)
        out.append({"name": name, "phone": phone, "email": email,
                    "delivery_location": {"address": address, "city": city, "state": state}})
        if len(out) >= limit:
            break
    return {"recipients": out}


@router.get("/api/recipients/lookup")
async def lookup_recipient(
    phone: Optional[str] = Query(None, max_length=30),
    email: Optional[str] = Query(None, max_length=255),
    actor: Actor = Depends(require_permission("orders:create")),
    db: AsyncSession = Depends(get_db),
):
    """Only says whether the recipient is on strapQ — never who they are (no names / ids)."""
    account = None
    if email and "@" in email:
        account = (await db.execute(select(User.id).where(func.lower(User.email) == email.strip().lower())
                                    .limit(1))).scalars().first()
    if not account and phone:
        account = await _account_by_phone(db, phone)
    is_me = account == actor.owner.id
    return {"on_strapq": bool(account) and not is_me, "is_you": is_me}

