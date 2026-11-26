# /app/backend/routers/notifications.py
# In-app inbox + "incoming deliveries" for recipients.
#
#   GET  /api/notifications          latest notifications + unread count
#   POST /api/notifications/read     mark some (ids) or all as read
#   GET  /api/deliveries/incoming    open orders where I'm the recipient (code shown via
#                                    GET /api/orders/{id}/delivery-code, never in a notification)

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select, update, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import get_current_user
from models import User, Order, Notification
from services import order_state

router = APIRouter(tags=["Notifications"])


class MarkReadRequest(BaseModel):
    ids: Optional[List[str]] = None   # None → mark everything read


@router.get("/api/notifications")
async def list_notifications(
    limit: int = Query(30, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(
        select(Notification).where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc()).limit(limit)
    )).scalars().all()
    unread = (await db.execute(
        select(func.count(Notification.id)).where(and_(
            Notification.user_id == user.id, Notification.read_at.is_(None)))
    )).scalar() or 0
    return {
        "unread": unread,
        "items": [{
            "id": n.id, "title": n.title, "body": n.body, "link": n.link,
            "read": n.read_at is not None,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        } for n in rows],
    }


@router.post("/api/notifications/read")
async def mark_notifications_read(
    body: MarkReadRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    q = update(Notification).where(and_(
        Notification.user_id == user.id, Notification.read_at.is_(None)))
    if body.ids:
        q = q.where(Notification.id.in_(body.ids))
    res = await db.execute(q.values(read_at=datetime.now(timezone.utc)))
    await db.commit()
    return {"marked": res.rowcount or 0}


@router.get("/api/deliveries/incoming")
async def incoming_deliveries(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Open orders someone else is sending to me (matched by my email/phone at order time)."""
    orders = (await db.execute(
        select(Order).where(and_(
            Order.recipient_user_id == user.id,
            Order.status.notin_(order_state.CLOSED_STATUSES),
        )).order_by(Order.created_at.desc()).limit(20)
    )).scalars().all()
    people_ids = {o.merchant_id for o in orders} | {o.assigned_driver_id for o in orders if o.assigned_driver_id}
    people = {}
    if people_ids:
        for u in (await db.execute(select(User).where(User.id.in_(people_ids)))).scalars().all():
            people[u.id] = u
    out = []
    for o in orders:
        sender = people.get(o.merchant_id)
        driver = people.get(o.assigned_driver_id)
        out.append({
            "order_id": o.id,
            "tracking_code": o.tracking_code,
            "status": o.status,
            "sender_name": (sender.business_name or sender.full_name) if sender else None,
            "pickup_city": o.pickup_city,
            "delivery_address": o.delivery_address,
            "delivery_city": o.delivery_city,
            "driver_name": driver.full_name if driver else None,
            "code_ready": bool(o.assigned_driver_id),
            "created_at": o.created_at.isoformat() if o.created_at else None,
        })
    return {"deliveries": out}
