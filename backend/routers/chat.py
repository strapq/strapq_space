# /app/backend/routers/chat.py
# Auto-extracted from server.py — Chat endpoints

from fastapi import APIRouter, HTTPException, Depends, Query, Header, Request
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from database import get_db
from models import (
    User, Asset, Order, APIKey, Payment, PushSubscription, MobileDevice,
    OrderLocation, LogisticsPartner, PartnerConnection, WalletTransaction,
    StorageBooking, AssetType, AssetStatus, OrderStatus, OrderType,
    TrustTier, PricingModel, RoutingPriority, DeliveryCostBearer,
    PriceAlert, EcommerceIntegration, EcommerceVendor, EcommerceOrder,
    ChatMessage, DeliveryConfirmToken, AssetDocument, IoTSensorReading,
    AssetStaff, PriceNegotiation,
    DeliverySchedule, ScheduleBooking
)
from dependencies import (
    Actor, get_actor, get_current_user, verify_api_key, build_user_response,
    create_access_token, hash_password, verify_password,
    generate_tracking_code, generate_api_key_value, generate_slug,
    calculate_distance, calculate_storage_slots,
    get_slot_reference, notify_user,
    SLOT_MATRIX, VISUAL_PROXY_OPTIONS
)
from schemas import *
from pydantic import BaseModel, Field
from config import (
    SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_HOURS,
    PAYSTACK_SECRET_KEY, PAYSTACK_PUBLIC_KEY,
    VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT,
    logger
)
from services.trust_tier import (
    evaluate_trust_tier, get_user_stats, compute_tier_for_role,
    TIER_ORDER, TIER_LABELS, TIER_COLOURS
)
from services.commission import (
    create_dva_for_user, check_wallet_for_job, deduct_commission
)


router = APIRouter(tags=['Chat'])

# ==================== CHAT ====================
# Phase 1: HTTP polling — client polls every 3–5 seconds.
# Phase 2 (when needed): Replace with Kafka topic per order + SSE/WebSocket push.
#   Each ChatMessage row becomes a Kafka event on topic 'chat.{order_id}'.
#   Consumers subscribe and push to connected clients — no polling needed.

class ChatSendRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


CHAT_OPEN_HOURS_AFTER_DELIVERY = 72


def _serialize_msg(m: ChatMessage, current_user_id: str, names: dict | None = None) -> dict:
    return {
        "id": m.id,
        "order_id": m.order_id,
        "sender_id": m.sender_id,
        "sender_role": m.sender_role,
        "sender_name": (names or {}).get(m.sender_id) if m.sender_id else "strapQ",
        "mine": m.sender_id == current_user_id,
        "message": m.message,
        "is_system": m.is_system,
        "read": current_user_id in (m.read_by or []),
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


async def _chat_order(db: AsyncSession, order_id: str, actor: Actor) -> tuple[Order, str]:
    from routers.order_live import order_role
    order = await db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    role = order_role(order, actor)
    if not role:
        raise HTTPException(status_code=403, detail="Not a party to this order")
    return order, role


def _chat_closed_reason(order: Order) -> str | None:
    if order.status == "cancelled":
        return "This order was cancelled — chat is closed."
    if not order.assigned_driver_id:
        return "Chat opens once a driver accepts the job."
    done = order.delivery_verified_at
    if done:
        done = done if done.tzinfo else done.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - done > timedelta(hours=CHAT_OPEN_HOURS_AFTER_DELIVERY):
            return "Chat closed 72 hours after delivery. Use Help & support for any issue."
    return None


@router.get("/api/orders/{order_id}/chat")
async def get_chat(
    order_id: str,
    since: Optional[str] = Query(None, description="ISO timestamp — return only messages after this"),
    actor: Actor = Depends(get_actor),
    db: AsyncSession = Depends(get_db)
):
    """
    Order chat between the sender (or their team), the driver and the recipient.
    Poll every 3–5 seconds; pass `since` to fetch only new messages.
    """
    order, role = await _chat_order(db, order_id, actor)
    user = actor.user
    query = select(ChatMessage).where(ChatMessage.order_id == order_id)
    if since:
        try:
            since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
            query = query.where(ChatMessage.created_at > since_dt)
        except ValueError:
            pass
    messages = (await db.execute(query.order_by(ChatMessage.created_at.asc()).limit(500))).scalars().all()

    changed = False
    for m in messages:
        if user.id not in (m.read_by or []):
            m.read_by = list(m.read_by or []) + [user.id]
            changed = True
    if changed:
        await db.commit()

    ids = {m.sender_id for m in messages if m.sender_id}
    names = {}
    if ids:
        names = {u.id: (u.full_name or "").split(" ")[0] or "User"
                 for u in (await db.execute(select(User).where(User.id.in_(ids)))).scalars().all()}
    return {
        "order_id": order_id,
        "my_role": role,
        "closed_reason": _chat_closed_reason(order),
        "messages": [_serialize_msg(m, user.id, names) for m in messages],
        "count": len(messages),
    }


@router.post("/api/orders/{order_id}/chat")
async def send_chat(
    order_id: str,
    body: ChatSendRequest,
    actor: Actor = Depends(get_actor),
    db: AsyncSession = Depends(get_db)
):
    """Send a message on the order thread (sender / driver / recipient)."""
    text = body.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    order, role = await _chat_order(db, order_id, actor)
    closed = _chat_closed_reason(order)
    if closed:
        raise HTTPException(status_code=409, detail=closed)
    user = actor.user
    msg = ChatMessage(
        order_id=order_id,
        sender_id=user.id,
        sender_role=role,
        message=text,
        is_system=False,
        read_by=[user.id],
        created_at=datetime.now(timezone.utc),
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)

    others = {order.merchant_id, order.assigned_driver_id, order.recipient_user_id}
    others.discard(user.id)
    others.discard(None)
    who = {"driver": "Driver", "sender": "Sender", "recipient": "Recipient"}.get(role, "strapQ")
    for uid in others:
        link = "/driver" if uid == order.assigned_driver_id else f"/track/{order.tracking_code}"
        await notify_user(uid, f"{who} · {order.tracking_code}", text[:80], link, db)

    return _serialize_msg(msg, user.id, {user.id: (user.full_name or "").split(" ")[0]})


async def post_system_chat(order_id: str, message: str, db: AsyncSession):
    """Post an automatic system message to the order chat (e.g., status changes)."""
    msg = ChatMessage(
        order_id=order_id,
        sender_id=None,
        sender_role="system",
        message=message,
        is_system=True,
        read_by=[],
        created_at=datetime.now(timezone.utc),
    )
    db.add(msg)
    # No commit here — caller handles commit


