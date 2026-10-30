# /app/backend/routers/confirmation.py
# Auto-extracted from server.py — Off-Platform Confirmation endpoints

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

import os
import uuid
import secrets

from routers.chat import post_system_chat

router = APIRouter(tags=['Off-Platform Confirmation'])

# ==================== OFF-PLATFORM DELIVERY CONFIRMATION ====================

class GenerateConfirmLinkRequest(BaseModel):
    recipient_name: str
    recipient_phone: str

class ConfirmDeliveryRequest(BaseModel):
    pin: str


async def resolve_confirm_mode(order: Order, db: AsyncSession) -> dict:
    """
    Determine the correct delivery confirmation flow for an order.

    Returns a dict:
      mode: "self" | "warehouse_owner" | "co_host" | "in_platform" | "off_platform"
      detail: human-readable explanation
      warehouse_owner_ids: list of user_ids who can confirm in-app (includes staff with confirm_receipt)
      recipient_user_id: strapQ user_id of recipient (in_platform mode)
    """

    async def get_staff_confirmers(asset_id: str) -> list:
        """Return user_ids of active staff with confirm_receipt permission for this asset."""
        staff_result = await db.execute(
            select(AssetStaff).where(
                and_(
                    AssetStaff.asset_id == asset_id,
                    AssetStaff.status == "active",
                )
            )
        )
        staff = staff_result.scalars().all()
        return [s.staff_user_id for s in staff if "confirm_receipt" in (s.permissions or [])]

    # ── Case 1: Delivery to a storage asset ────────────────────────────────
    if order.delivery_asset_id:
        asset_result = await db.execute(select(Asset).where(Asset.id == order.delivery_asset_id))
        asset = asset_result.scalar_one_or_none()

        if asset:
            # Staff who can confirm on behalf of the owner
            staff_confirmers = await get_staff_confirmers(asset.id)

            # Case 1a: Merchant is delivering to THEIR OWN warehouse
            if asset.owner_id == order.merchant_id:
                return {
                    "mode": "self",
                    "detail": "Delivering to your own warehouse. You or your staff can confirm receipt directly.",
                    "warehouse_owner_ids": list({order.merchant_id} | set(staff_confirmers)),
                }

            # Case 1b: Co-hosted warehouse — owner, renters, and their staff can confirm
            if asset.rental_mode == "co_host":
                booking_result = await db.execute(
                    select(StorageBooking).where(
                        and_(StorageBooking.asset_id == asset.id, StorageBooking.status == "active")
                    )
                )
                bookings = booking_result.scalars().all()
                renter_ids = list({b.merchant_id for b in bookings if b.merchant_id != asset.owner_id})

                # Merchant is one of the co-hosting renters → self-confirm
                if order.merchant_id in renter_ids:
                    return {
                        "mode": "self",
                        "detail": "Delivering to a co-hosted slot you rent. You or your staff can confirm directly.",
                        "warehouse_owner_ids": list({order.merchant_id, asset.owner_id} | set(staff_confirmers)),
                    }

                # Someone else's co-hosted warehouse
                all_authorised = list({asset.owner_id} | set(renter_ids) | set(staff_confirmers))
                return {
                    "mode": "co_host",
                    "detail": "Delivery to a co-hosted warehouse. The warehouse owner, co-hosts, or assigned staff can confirm receipt.",
                    "warehouse_owner_ids": all_authorised,
                    "staff_confirmers": staff_confirmers,
                }

            # Case 1c: Full-rent warehouse — owner and their staff confirm in-app
            all_authorised = list({asset.owner_id} | set(staff_confirmers))
            return {
                "mode": "warehouse_owner",
                "detail": "Delivery to a rented warehouse. The warehouse owner or their staff will confirm receipt in-app.",
                "warehouse_owner_ids": all_authorised,
                "staff_confirmers": staff_confirmers,
            }

    # ── Case 2: On-platform recipient ──────────────────────────────────────
    recipient_user_id = getattr(order, "recipient_user_id", None)
    if recipient_user_id and recipient_user_id != order.merchant_id:
        return {
            "mode": "in_platform",
            "detail": "Recipient is a strapQ user. They will receive an in-app confirmation request.",
            "recipient_user_id": recipient_user_id,
            "warehouse_owner_ids": [],
        }

    # ── Case 3: Off-platform recipient — OTP link ──────────────────────────
    return {
        "mode": "off_platform",
        "detail": "Recipient is not on strapQ. Generate a shareable OTP link for them to confirm.",
        "warehouse_owner_ids": [],
    }


@router.get("/api/orders/{order_id}/confirm-mode")
async def get_confirm_mode(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Returns which confirmation flow the UI should present for this order.
    Call this before showing the 'Confirm Delivery' options panel.

    mode:
      self            → Show "Mark as Received" button (auto-confirm, no OTP)
      warehouse_owner → Show "Awaiting warehouse confirmation" — notifies owner in-app
      co_host         → Same as warehouse_owner, notifies all co-host parties
      in_platform     → Show "Recipient will confirm in-app" — sends push notification
      off_platform    → Show "Generate OTP Link" button
    """
    order_result = await db.execute(select(Order).where(Order.id == order_id))
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.merchant_id != user.id and order.assigned_driver_id != user.id:
        raise HTTPException(status_code=403, detail="Not a party to this order")

    mode_info = await resolve_confirm_mode(order, db)
    return {
        "order_id": order_id,
        "already_confirmed": bool(
            order.off_platform_confirmed or order.storage_receipt_confirmed or order.status == "delivered"
        ),
        **mode_info,
    }


@router.post("/api/orders/{order_id}/self-confirm")
async def self_confirm_delivery(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Case: Merchant delivering to their own warehouse (or their co-hosted slot).
    No external confirmation needed — merchant marks as received directly.
    """
    order_result = await db.execute(select(Order).where(Order.id == order_id))
    order = order_result.scalar_one_or_none()
    if not order or order.merchant_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorised")

    mode_info = await resolve_confirm_mode(order, db)
    if mode_info["mode"] not in ("self",):
        raise HTTPException(
            status_code=400,
            detail=f"Self-confirm not applicable for this order (mode: {mode_info['mode']}). "
                   f"Use the correct confirmation flow."
        )

    now = datetime.now(timezone.utc)
    await db.execute(update(Order).where(Order.id == order_id).values(
        storage_receipt_confirmed=True,
        storage_receipt_confirmed_at=now,
        storage_receipt_confirmed_by=user.id,
        status="delivered",
    ))
    await db.commit()
    await post_system_chat(order_id, "✅ Delivery confirmed by owner — goods received at own warehouse.", db)
    await db.commit()
    await evaluate_trust_tier(order.merchant_id, db)
    if order.assigned_driver_id:
        await evaluate_trust_tier(order.assigned_driver_id, db)
    # Deduct StrapQ commission from driver/provider wallet
    await db.refresh(order)
    await deduct_commission(order, db)

    return {"status": "confirmed", "mode": "self", "confirmed_at": now.isoformat()}


@router.post("/api/orders/{order_id}/storage-receipt")
async def warehouse_confirm_receipt(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Cases: warehouse_owner | co_host mode.
    The warehouse owner (or any co-host party) confirms goods have arrived at the asset.
    Any authorised party can confirm — first to confirm wins.
    """
    order_result = await db.execute(select(Order).where(Order.id == order_id))
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    mode_info = await resolve_confirm_mode(order, db)
    if mode_info["mode"] not in ("warehouse_owner", "co_host", "self"):
        raise HTTPException(
            status_code=400,
            detail="This order does not have a warehouse destination. Use the correct confirmation flow."
        )

    # Check user is an authorised warehouse party
    authorised_ids = mode_info.get("warehouse_owner_ids", [])
    if user.id not in authorised_ids and "admin" not in (user.roles or []):
        raise HTTPException(
            status_code=403,
            detail="You are not an authorised party for this warehouse. Only the warehouse owner or co-host can confirm."
        )

    if order.storage_receipt_confirmed:
        raise HTTPException(status_code=409, detail="Receipt already confirmed.")

    now = datetime.now(timezone.utc)
    await db.execute(update(Order).where(Order.id == order_id).values(
        storage_receipt_confirmed=True,
        storage_receipt_confirmed_at=now,
        storage_receipt_confirmed_by=user.id,
        status="delivered",
    ))
    await db.commit()

    mode_label = {"warehouse_owner": "warehouse owner", "co_host": "co-host", "self": "owner"}.get(mode_info["mode"], "warehouse party")
    await post_system_chat(order_id, f"✅ Goods received and confirmed by {mode_label} ({user.id[:8]}…) at storage facility.", db)
    await db.commit()

    # Notify the merchant
    await notify_user(
        order.merchant_id, "Storage Receipt Confirmed",
        f"Your goods for order {order.tracking_code} have been received at the warehouse.",
        f"/orders/{order_id}", db
    )
    await evaluate_trust_tier(order.merchant_id, db)
    if order.assigned_driver_id:
        await evaluate_trust_tier(order.assigned_driver_id, db)
    # Deduct StrapQ commission from driver/provider wallet
    await db.refresh(order)
    await deduct_commission(order, db)

    return {
        "status": "confirmed",
        "mode": mode_info["mode"],
        "confirmed_by": user.id,
        "confirmed_at": now.isoformat(),
    }


@router.post("/api/orders/{order_id}/delivery-link")
async def generate_delivery_link(
    order_id: str,
    body: GenerateConfirmLinkRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Generate a shareable one-time OTP link for off-platform delivery confirmation.
    Only valid when the delivery is to an off-platform recipient (not a warehouse, not another strapQ user).
    Returns a WhatsApp/SMS-friendly message with link and PIN.
    """
    order_result = await db.execute(select(Order).where(Order.id == order_id))
    order = order_result.scalar_one_or_none()
    if not order or order.merchant_id != user.id:
        raise HTTPException(status_code=404, detail="Order not found or not yours")

    # Guard: check that off-platform OTP is actually the right flow
    mode_info = await resolve_confirm_mode(order, db)
    if mode_info["mode"] == "self":
        raise HTTPException(
            status_code=400,
            detail="This order delivers to your own warehouse. Use POST /self-confirm instead — no OTP needed."
        )
    if mode_info["mode"] in ("warehouse_owner", "co_host"):
        raise HTTPException(
            status_code=400,
            detail="This order delivers to a warehouse whose owner is on strapQ. "
                   "The warehouse owner will confirm receipt in-app via POST /storage-receipt. No OTP needed."
        )
    if mode_info["mode"] == "in_platform":
        raise HTTPException(
            status_code=400,
            detail="The recipient is already on strapQ and will confirm in-app. No OTP link needed."
        )

    # Clear any existing token for a fresh link
    await db.execute(delete(DeliveryConfirmToken).where(DeliveryConfirmToken.order_id == order_id))

    token_value = secrets.token_urlsafe(32)
    pin_value   = str(secrets.randbelow(900000) + 100000)  # 6-digit: 100000–999999
    expires     = datetime.now(timezone.utc) + timedelta(hours=48)

    confirm_token = DeliveryConfirmToken(
        order_id=order_id,
        token=token_value,
        pin=pin_value,
        recipient_name=body.recipient_name,
        recipient_phone=body.recipient_phone,
        expires_at=expires,
        created_at=datetime.now(timezone.utc),
    )
    await db.execute(update(Order).where(Order.id == order_id).values(
        off_platform_recipient_name=body.recipient_name,
        off_platform_recipient_phone=body.recipient_phone,
    ))
    db.add(confirm_token)
    await db.commit()

    frontend_url = os.environ.get("FRONTEND_URL", "https://strapq.com")
    confirm_url  = f"{frontend_url}/confirm/{token_value}"

    return {
        "token": token_value,
        "pin": pin_value,
        "confirm_url": confirm_url,
        "expires_at": expires.isoformat(),
        "share_message": (
            f"Hi {body.recipient_name}, your delivery from strapQ is on its way! "
            f"When it arrives, visit this link to confirm receipt:\n{confirm_url}\n"
            f"Your PIN: *{pin_value}*"
        ),
    }


@router.get("/api/confirm/{token}")
async def get_confirm_page_data(token: str, db: AsyncSession = Depends(get_db)):
    """
    Public endpoint — no auth required.
    Returns order summary for the confirmation page shown to the recipient.
    """
    result = await db.execute(
        select(DeliveryConfirmToken).where(DeliveryConfirmToken.token == token)
    )
    ct = result.scalar_one_or_none()
    if not ct:
        raise HTTPException(status_code=404, detail="Confirmation link not found or expired")
    if ct.used:
        return {"status": "already_confirmed", "confirmed_at": ct.used_at.isoformat() if ct.used_at else None}
    if ct.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Confirmation link has expired")

    order_result = await db.execute(select(Order).where(Order.id == ct.order_id))
    order = order_result.scalar_one_or_none()

    return {
        "status": "pending",
        "recipient_name": ct.recipient_name,
        "order_tracking": order.tracking_code if order else None,
        "pickup": order.pickup_address if order else None,
        "delivery": order.delivery_address if order else None,
        "expires_at": ct.expires_at.isoformat(),
    }


@router.post("/api/confirm/{token}")
async def confirm_delivery(token: str, body: ConfirmDeliveryRequest, db: AsyncSession = Depends(get_db)):
    """
    Public endpoint — no auth required.
    Recipient enters PIN to confirm receipt. Marks order as off-platform confirmed.
    """
    result = await db.execute(
        select(DeliveryConfirmToken).where(DeliveryConfirmToken.token == token)
    )
    ct = result.scalar_one_or_none()
    if not ct:
        raise HTTPException(status_code=404, detail="Link not found")
    if ct.used:
        raise HTTPException(status_code=409, detail="Already confirmed")
    if ct.expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=410, detail="Link expired")
    if ct.pin != body.pin.strip():
        raise HTTPException(status_code=400, detail="Incorrect PIN")

    now = datetime.now(timezone.utc)
    await db.execute(update(DeliveryConfirmToken).where(DeliveryConfirmToken.id == ct.id).values(
        used=True, used_at=now
    ))
    await db.execute(update(Order).where(Order.id == ct.order_id).values(
        off_platform_confirmed=True,
        off_platform_confirmed_at=now,
        status="delivered",
    ))
    await db.commit()

    # Post system chat message and evaluate tiers
    order_result = await db.execute(select(Order).where(Order.id == ct.order_id))
    order = order_result.scalar_one_or_none()
    if order:
        await post_system_chat(ct.order_id, f"✅ Delivery confirmed by {ct.recipient_name} (off-platform PIN).", db)
        await db.commit()
        await evaluate_trust_tier(order.merchant_id, db)
        if order.assigned_driver_id:
            await evaluate_trust_tier(order.assigned_driver_id, db)
        await notify_user(order.merchant_id, "Delivery Confirmed!",
            f"Your order {order.tracking_code} has been confirmed by {ct.recipient_name}.", "/orders", db)

    return {"status": "confirmed", "confirmed_at": now.isoformat()}


@router.post("/api/orders/{order_id}/driver-proof")
async def submit_driver_proof(
    order_id: str,
    body: DriverProofRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Driver submits a proof-of-delivery photo as alternative to PIN confirmation.
    Admin or merchant can then review and manually confirm.
    """
    order_result = await db.execute(select(Order).where(Order.id == order_id))
    order = order_result.scalar_one_or_none()
    if not order or order.assigned_driver_id != user.id:
        raise HTTPException(status_code=403, detail="Not the assigned driver")

    await db.execute(update(Order).where(Order.id == order_id).values(
        off_platform_photo_url=body.photo_url
    ))
    # Also update confirm token if exists
    ct_result = await db.execute(
        select(DeliveryConfirmToken).where(DeliveryConfirmToken.order_id == order_id)
    )
    ct = ct_result.scalar_one_or_none()
    if ct:
        await db.execute(update(DeliveryConfirmToken).where(DeliveryConfirmToken.id == ct.id).values(
            proof_photo_url=body.photo_url
        ))
    await db.commit()
    await post_system_chat(order_id, f"📸 Driver submitted proof-of-delivery photo. Awaiting merchant review.", db)
    await db.commit()

    await notify_user(order.merchant_id, "Proof Photo Submitted",
        f"Driver submitted a delivery photo for order {order.tracking_code}. Please review.", f"/orders/{order_id}", db)

    return {"status": "proof_submitted", "photo_url": body.photo_url}


