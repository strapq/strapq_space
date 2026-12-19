# /app/backend/routers/notifications.py
# In-app inbox + "incoming deliveries" for recipients.
#
#   GET  /api/notifications          notifications (filter=all|unread|read, offset paging) + counts
#   POST /api/notifications/read     mark some (ids) or all as read
#   POST /api/notifications/unread   mark some (ids) as unread again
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


def _category(link: Optional[str]) -> str:
    """Rough grouping for icons/filters, from the notification's link."""
    link = (link or "").lower()
    for prefix, cat in (("/driver", "jobs"), ("/orders", "orders"), ("/track", "orders"), ("/r/", "orders"),
                        ("/wallet", "wallet"), ("/payments", "wallet"), ("/verification", "account"),
                        ("/profile", "account"), ("/storage", "storage"), ("/team", "team"),
                        ("/support", "support"), ("/admin", "admin"), ("/my-drivers", "drivers")):
        if link.startswith(prefix):
            return cat
    return "general"


@router.get("/api/notifications")
async def list_notifications(
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0, le=5000),
    filter: str = Query("all", pattern="^(all|unread|read)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Every activity notification (jobs, orders, payments, verification, team, storage, support…)."""
    # Also callable as a plain function (internal callers / tests pass only some arguments)
    offset = offset if isinstance(offset, int) else 0
    filter = filter if isinstance(filter, str) else "all"
    conds = [Notification.user_id == user.id]
    if filter == "unread":
        conds.append(Notification.read_at.is_(None))
    elif filter == "read":
        conds.append(Notification.read_at.isnot(None))
    rows = (await db.execute(
        select(Notification).where(and_(*conds))
        .order_by(Notification.created_at.desc(), Notification.id).offset(offset).limit(limit + 1)
    )).scalars().all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    unread = (await db.execute(
        select(func.count(Notification.id)).where(and_(
            Notification.user_id == user.id, Notification.read_at.is_(None)))
    )).scalar() or 0
    total = (await db.execute(
        select(func.count(Notification.id)).where(Notification.user_id == user.id)
    )).scalar() or 0
    return {
        "unread": unread,
        "total": total,
        "has_more": has_more,
        "next_offset": offset + len(rows) if has_more else None,
        "items": [{
            "id": n.id, "title": n.title, "body": n.body, "link": n.link,
            "category": _category(n.link),
            "read": n.read_at is not None,
            "read_at": n.read_at.isoformat() if n.read_at else None,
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


@router.post("/api/notifications/unread")
async def mark_notifications_unread(
    body: MarkReadRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not body.ids:
        return {"marked": 0}
    res = await db.execute(update(Notification).where(and_(
        Notification.user_id == user.id, Notification.id.in_(body.ids))).values(read_at=None))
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
