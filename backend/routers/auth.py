# /app/backend/routers/auth.py
# Auto-extracted from server.py — Auth endpoints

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

import uuid
import re

from dependencies import ensure_feature

from config import feature_flags, DRIVER_MIN_WALLET_BALANCE

router = APIRouter(tags=['Auth'])

# ==================== AUTH ENDPOINTS ====================

def ensure_provider_allowed(offers_warehousing: bool) -> None:
    """Providers may register when logistics providers are live, or — storage-only —
    when storage listings are live. Transport-only providers wait for Phase 2."""
    flags = feature_flags()
    if flags.get("providers"):
        return
    if flags.get("storage_listings") and offers_warehousing:
        return
    raise HTTPException(status_code=403, detail={
        "code": "feature_disabled",
        "feature": "providers",
        "message": "Transport providers are coming soon on strapQ. Storage owners can list their space now.",
    })


@router.post("/api/auth/register", response_model=TokenResponse)
async def register(user_data: UserRegister, db: AsyncSession = Depends(get_db)):
    from services.shipment_service import _account_by_phone, _phone_key

    # Validate intended role (4-role system: logistics merged into provider)
    valid_roles = ["merchant", "provider", "driver", "basic"]
    intended_role = user_data.intended_role or "merchant"
    # Backward compat: treat "logistics" as "provider"
    if intended_role == "logistics":
        intended_role = "provider"
    if intended_role not in valid_roles:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {valid_roles}")

    offers_transportation = bool(user_data.offers_transportation)
    offers_warehousing = bool(user_data.offers_warehousing)
    if intended_role == "provider":
        ensure_provider_allowed(offers_warehousing)
        if not feature_flags().get("providers"):
            offers_transportation = False   # transport providers join in launch Phase 2

    # Phone (WhatsApp) is collected from everyone: senders find recipients by it, and phone-only
    # accounts log in with it — so one number = one account.
    phone = " ".join((user_data.phone or "").split())
    if not _phone_key(phone):
        raise HTTPException(status_code=422, detail="Enter a valid phone number (e.g. 0803 123 4567)")
    if await _account_by_phone(db, phone):
        raise HTTPException(status_code=400, detail="This phone number already has a strapQ account — log in instead")

    # Email: required, except "I don't have an email" for personal senders and unregistered businesses
    if user_data.email:
        # Emails are case-insensitive: store lower-case, compare lower-case
        email = str(user_data.email).strip().lower()
        result = await db.execute(select(User).where(func.lower(User.email) == email))
        if result.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="Email already registered")
    else:
        no_email_ok = intended_role == "basic" or (
            intended_role == "merchant" and user_data.business_structure in (None, "sole_proprietor"))
        if not user_data.no_email or not no_email_ok:
            raise HTTPException(status_code=422, detail=(
                "Email is required" if no_email_ok else
                "Email is required for drivers, providers and registered businesses"))
        email = None
    
    # Determine wallet settings based on role
    wallet_type = "standard"
    min_wallet_balance = 0
    max_debt_allowed = 0
    
    if intended_role == "driver":
        wallet_type = "dva_independent"
        min_wallet_balance = DRIVER_MIN_WALLET_BALANCE   # ₦100 minimum to accept jobs
        max_debt_allowed = 0          # No debt for independent drivers
    elif intended_role == "provider":
        wallet_type = "dva_master"
        min_wallet_balance = 1000    # ₦1,000 minimum
        max_debt_allowed = 2000       # Up to ₦2,000 debt allowed
    
    # Generate business slug if business_name provided
    business_slug = None
    if user_data.business_name:
        base_slug = generate_slug(user_data.business_name)
        business_slug = base_slug
        # Check for uniqueness, append suffix if needed
        slug_check = await db.execute(select(User).where(User.business_slug == business_slug))
        if slug_check.scalar_one_or_none():
            business_slug = f"{base_slug}-{uuid.uuid4().hex[:6]}"
    
    # Create user
    user = User(
        email=email,
        password_hash=hash_password(user_data.password),
        full_name=user_data.full_name,
        phone=phone,
        business_name=user_data.business_name,
        whatsapp_number=user_data.whatsapp_number or phone,  # Default to phone if not provided
        roles=[intended_role],
        active_role=intended_role,
        intended_role=intended_role,
        wallet_type=wallet_type,
        min_wallet_balance=min_wallet_balance,
        max_debt_allowed=max_debt_allowed,
        # Business info
        business_type=user_data.business_type,
        business_address=user_data.business_address,
        business_city=user_data.business_city,
        business_state=user_data.business_state,
        business_slug=business_slug,
        # Provider service types
        offers_transportation=offers_transportation if intended_role == "provider" else False,
        offers_warehousing=offers_warehousing if intended_role == "provider" else False,
        # Business structure decides which documents verification asks for (services/kyc.py)
        business_structure=user_data.business_structure if intended_role in ("merchant", "provider") else None,
        business_registered=(user_data.business_structure != "sole_proprietor")
        if intended_role in ("merchant", "provider") and user_data.business_structure else None,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    
    # Create DVA (Dedicated Virtual Account) for drivers and logistics providers
    dva_setup_deferred = False
    if intended_role in ("driver", "provider"):
        try:
            await create_dva_for_user(user, db)
        except Exception as e:
            # DVA creation is non-blocking — user can still register
            # They can retry DVA setup later from their wallet page
            dva_setup_deferred = True
            logger.warning(f"DVA creation failed for user {user.id}: {e}")
    
    token = create_access_token({"sub": user.id})
    
    response = {
        "access_token": token,
        "token_type": "bearer",
        "user": build_user_response(user).model_dump(),
    }
    if dva_setup_deferred:
        response["dva_setup_deferred"] = True
    
    return response

@router.post("/api/auth/login", response_model=TokenResponse)
async def login(credentials: UserLogin, db: AsyncSession = Depends(get_db)):
    """Log in with email, or with the phone number (accounts created without an email)."""
    ident = credentials.email.strip()
    if "@" in ident:
        result = await db.execute(select(User).where(func.lower(User.email) == ident.lower()))
        user = result.scalars().first()
    else:
        from services.shipment_service import _account_by_phone
        uid = await _account_by_phone(db, ident)
        user = await db.get(User, uid) if uid else None
    
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    token = create_access_token({"sub": user.id})
    
    return TokenResponse(
        access_token=token,
        user=build_user_response(user)
    )

@router.get("/api/auth/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_user)):
    return build_user_response(user)

# Roles a user may grant themselves. "admin" (and anything else) can only be
# assigned out-of-band by an operator — never through the API.
SELF_SERVICE_ROLES = ("merchant", "provider", "driver", "basic")


@router.post("/api/auth/switch-role", response_model=UserResponse)
async def switch_role(
    request: RoleSwitchRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    role = (request.role or "").strip().lower()
    if role == "logistics":  # backward compat: logistics merged into provider
        role = "provider"
    current_roles = list(user.roles or [])

    if role in current_roles:
        # Switching the active view to a role the user already holds (incl. admin)
        await db.execute(
            update(User).where(User.id == user.id).values(active_role=role)
        )
    elif role in SELF_SERVICE_ROLES:
        values = dict(roles=current_roles + [role], active_role=role)
        if role == "provider":
            # Storage-only providers may join now; logistics (transport) providers in Phase 2
            ensure_provider_allowed(True)
            if not feature_flags().get("providers"):
                values.update(offers_warehousing=True)
        await db.execute(update(User).where(User.id == user.id).values(**values))
    else:
        raise HTTPException(
            status_code=403,
            detail=f"Role '{request.role}' cannot be self-assigned. Allowed: {list(SELF_SERVICE_ROLES)}",
        )
    
    await db.commit()
    await db.refresh(user)
    
    return build_user_response(user)


@router.get("/api/auth/tier-progress")
async def get_tier_progress(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Return current tier, next tier, and what's needed to reach it."""
    current_tier = user.trust_tier or "newbie"
    stats = await get_user_stats(user.id, db)
    tier_idx = TIER_ORDER.index(current_tier) if current_tier in TIER_ORDER else 0
    next_tier = TIER_ORDER[tier_idx + 1] if tier_idx < len(TIER_ORDER) - 1 else None
    role = user.active_role

    # Build requirement checklist for next tier (corrected tier mapping)
    requirements = []
    if role == "merchant" and next_tier:
        # Newbie→Copper: 5 orders, ₦50k, KYC
        # Copper→Bronze: 25 orders, ₦500k
        # Bronze→Silver: 100 orders, ₦2.5M, 60 days
        # Silver→Gold: 500 orders, ₦12M, 180 days
        # Gold→Platinum: 2000 orders, ₦50M
        thresholds = {
            "copper":   {"orders": 5,    "spend": 50_000,     "kyc": True},
            "bronze":   {"orders": 25,   "spend": 500_000,    "kyc": False},
            "silver":   {"orders": 100,  "spend": 2_500_000,  "kyc": False},
            "gold":     {"orders": 500,  "spend": 12_000_000, "kyc": False},
            "platinum": {"orders": 2000, "spend": 50_000_000, "kyc": False},
        }
        t = thresholds.get(next_tier, {})
        o = stats["completed_as_merchant"]
        s = stats["total_spend"]
        if t:
            requirements = [
                {"label": f"{t['orders']} completed orders", "met": o >= t['orders'], "current": o, "target": t['orders']},
                {"label": f"₦{t['spend']:,.0f} total spend", "met": s >= t['spend'], "current": s, "target": t['spend']},
            ]
            if t.get("kyc"):
                requirements.append({"label": "Basic KYC verified", "met": user.kyc_verified})

    elif role == "driver" and next_tier:
        # Newbie→Copper: 10 runs, 4.3★, identity+licence+guarantor verified
        # Copper→Bronze: 50 runs, 4.6★
        # Bronze→Silver: 200 runs, 4.75★, 90 days
        # Silver→Gold:   650 runs, 4.88★, 180 days
        # Gold→Platinum: defined by ecosystem milestone
        thresholds = {
            "copper":   {"runs": 10,  "rating": 4.3,  "verified": True},
            "bronze":   {"runs": 50,  "rating": 4.6,  "verified": True},
            "silver":   {"runs": 200, "rating": 4.75, "verified": True},
            "gold":     {"runs": 650, "rating": 4.88, "verified": True},
            "platinum": {"runs": 1500,"rating": 4.95, "verified": True},
        }
        t = thresholds.get(next_tier, {})
        r = stats["completed_as_driver"]
        if t:
            requirements = [
                {"label": f"{t['runs']} completed runs", "met": r >= t['runs'], "current": r, "target": t['runs']},
                {"label": f"Rating ≥ {t['rating']}★", "met": stats["avg_rating"] >= t['rating'], "current": stats["avg_rating"], "target": t['rating']},
            ]
            if t.get("verified"):
                requirements.append({"label": "Identity + Licence + Guarantor verified", "met": stats["verification_status"] == "verified"})

    # Progress pct = position in tier ladder
    progress_pct = round((tier_idx / (len(TIER_ORDER) - 1)) * 100)


    return {
        "current_tier": current_tier,
        "current_tier_label": TIER_LABELS.get(current_tier, current_tier.title()),
        "current_tier_colour": TIER_COLOURS.get(current_tier, "#94a3b8"),
        "next_tier": next_tier,
        "next_tier_label": TIER_LABELS.get(next_tier, "") if next_tier else None,
        "next_tier_colour": TIER_COLOURS.get(next_tier, "#94a3b8") if next_tier else None,
        "is_max_tier": next_tier is None,
        "progress_pct": progress_pct,
        "requirements": requirements,
        "stats": stats,
        "tier_updated_at": user.trust_tier_updated_at.isoformat() if getattr(user, 'trust_tier_updated_at', None) else None,
    }


# ==================== PASSWORD RESET ====================
# Stateless, single-use links: the signed token carries a fingerprint of the
# current password hash, so it stops working as soon as the password changes.

from pydantic import BaseModel as _BaseModel, Field as _Field, EmailStr as _EmailStr


class ForgotPasswordRequest(_BaseModel):
    email: _EmailStr


class ResetPasswordRequest(_BaseModel):
    token: str = _Field(..., min_length=20)
    password: str = _Field(..., min_length=6, max_length=128)


def _pw_fingerprint(password_hash: str) -> str:
    import hashlib
    return hashlib.sha256((password_hash or "").encode()).hexdigest()[:16]


def _reset_token(user: User) -> str:
    from config import PASSWORD_RESET_TTL_MINUTES
    return create_access_token(
        {"sub": user.id, "purpose": "password_reset", "fp": _pw_fingerprint(user.password_hash)},
        expires_delta=timedelta(minutes=PASSWORD_RESET_TTL_MINUTES),
    )


@router.post("/api/auth/forgot-password")
async def forgot_password(body: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    """Email a password-reset link. Always answers the same way (no account enumeration)."""
    from config import FRONTEND_URL, IS_PRODUCTION, PASSWORD_RESET_TTL_MINUTES
    email = str(body.email).strip().lower()
    user = (await db.execute(select(User).where(func.lower(User.email) == email))).scalars().first()
    response = {"message": "If an account exists for that email, we've sent a link to reset your password. "
                           "Signed up with a phone number only? Contact strapQ support to reset it."}
    if not user or not user.email:
        return response

    path = f"/reset-password?token={_reset_token(user)}"
    link = f"{(FRONTEND_URL or '').rstrip('/')}{path}" if FRONTEND_URL else path
    sent = False
    try:
        from notifications import send_email
        sent = await send_email(
            user.email, user.full_name or "",
            "Reset your strapQ password",
            f"<p>Hi {user.full_name or 'there'},</p>"
            f"<p>Click the link below to choose a new password. It expires in {PASSWORD_RESET_TTL_MINUTES} minutes "
            f"and can only be used once.</p><p><a href=\"{link}\">Reset my password</a></p>"
            f"<p>If you didn't ask for this, you can ignore this email.</p>",
        )
    except Exception as e:  # never reveal delivery problems to the caller
        logger.warning(f"password reset email failed for {user.id}: {e}")
    if not sent and not IS_PRODUCTION:
        # Local development without ZeptoMail: hand the link back so the flow can be tested
        response["dev_reset_link"] = path
    return response


@router.post("/api/auth/reset-password")
async def reset_password(body: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    """Set a new password from an emailed reset link."""
    import jwt as _jwt
    invalid = HTTPException(status_code=400, detail="This reset link is invalid or has expired. Request a new one.")
    try:
        payload = _jwt.decode(body.token, SECRET_KEY, algorithms=[ALGORITHM])
    except _jwt.InvalidTokenError:
        raise invalid
    if payload.get("purpose") != "password_reset" or not payload.get("sub"):
        raise invalid
    user = await db.get(User, payload["sub"])
    if not user or payload.get("fp") != _pw_fingerprint(user.password_hash):
        raise invalid   # unknown user, or the link was already used (password changed)
    user.password_hash = hash_password(body.password)
    await db.commit()
    return {"message": "Password updated. You can now log in."}
