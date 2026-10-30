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
    get_current_user, verify_api_key, build_user_response,
    create_access_token, hash_password, verify_password,
    generate_tracking_code, generate_api_key_value, generate_slug,
    calculate_distance, calculate_storage_slots,
    get_slot_reference, notify_user,
    SLOT_MATRIX, VISUAL_PROXY_OPTIONS
)
from schemas import *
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
    message: str

def _serialize_msg(m: ChatMessage, current_user_id: str) -> dict:
    return {
        "id": m.id,
        "order_id": m.order_id,
        "sender_id": m.sender_id,
        "sender_role": m.sender_role,
        "message": m.message,
        "is_system": m.is_system,
        "read": current_user_id in (m.read_by or []),
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.get("/api/orders/{order_id}/chat")
async def get_chat(
    order_id: str,
    since: Optional[str] = Query(None, description="ISO timestamp — return only messages after this"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Fetch chat messages for an order.
    Poll this endpoint every 3–5 seconds for near-real-time chat.
    Pass `since` to only get new messages (reduces payload size on polling).

    Access: merchant, assigned driver, or logistics provider for this order.
    """
    order_result = await db.execute(select(Order).where(Order.id == order_id))
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Access check — merchant, driver, or partner
    is_party = (
        order.merchant_id == user.id or
        order.assigned_driver_id == user.id or
        order.assigned_partner_id == user.id
    )
    if not is_party and "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Not a party to this order")

    query = select(ChatMessage).where(ChatMessage.order_id == order_id)
    if since:
        try:
            since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
            query = query.where(ChatMessage.created_at > since_dt)
        except ValueError:
            pass
    query = query.order_by(ChatMessage.created_at.asc())
    result = await db.execute(query)
    messages = result.scalars().all()

    # Mark all fetched messages as read by this user
    for m in messages:
        if user.id not in (m.read_by or []):
            updated_read_by = list(m.read_by or []) + [user.id]
            await db.execute(
                update(ChatMessage).where(ChatMessage.id == m.id).values(read_by=updated_read_by)
            )
    await db.commit()

    return {
        "order_id": order_id,
        "messages": [_serialize_msg(m, user.id) for m in messages],
        "count": len(messages),
    }


@router.post("/api/orders/{order_id}/chat")
async def send_chat(
    order_id: str,
    body: ChatSendRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Send a chat message on an order thread."""
    if not body.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    order_result = await db.execute(select(Order).where(Order.id == order_id))
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    is_party = (
        order.merchant_id == user.id or
        order.assigned_driver_id == user.id or
        order.assigned_partner_id == user.id
    )
    if not is_party and "admin" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Not a party to this order")

    role = user.active_role or "merchant"
    msg = ChatMessage(
        order_id=order_id,
        sender_id=user.id,
        sender_role=role,
        message=body.message.strip(),
        is_system=False,
        read_by=[user.id],
        created_at=datetime.now(timezone.utc),
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)

    # Notify other parties
    other_ids = {order.merchant_id, order.assigned_driver_id, order.assigned_partner_id}
    other_ids.discard(user.id)
    other_ids.discard(None)
    for uid in other_ids:
        await notify_user(uid, f"New message on order {order.tracking_code}",
                          body.message[:80], f"/orders/{order_id}", db)

    return _serialize_msg(msg, user.id)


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


