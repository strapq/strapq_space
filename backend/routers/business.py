# /app/backend/routers/business.py
# Auto-extracted from server.py — Business endpoints

from fastapi import APIRouter, HTTPException, Depends, Query, Header, Request
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, and_, or_, func, cast, String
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

from routers.schedules import _serialize_schedule

router = APIRouter(tags=['Business'])

from pydantic import BaseModel as _BaseModel, Field as _Field
from services import business_profile as bp
from services.rate_limit import rate_limit


# ==================== MY BUSINESS PAGE (owner) ====================
# Declared before /api/business/{slug} so "me" / "directory" are never read as a slug.

class BusinessPageUpdate(_BaseModel):
    business_description: Optional[str] = _Field(None, max_length=2000)
    business_website: Optional[str] = _Field(None, max_length=300)
    business_logo_url: Optional[str] = _Field(None, max_length=500)
    business_city: Optional[str] = _Field(None, max_length=100)
    business_state: Optional[str] = _Field(None, max_length=100)
    operating_hours: Optional[str] = _Field(None, max_length=30)
    social_links: Optional[Dict[str, str]] = None


def _page_owner_view(user: User) -> dict:
    verified = user.verification_status == "verified"
    return {
        "business_name": user.business_name,
        "business_slug": user.business_slug,
        "share_url": bp.share_url(user.business_slug),
        "verified": verified,
        "can_edit": verified,
        "listed_in_directory": verified and bool(user.business_slug),
        "business_type": user.business_type,
        "business_description": user.business_description,
        "business_website": user.business_website,
        "business_logo_url": user.business_logo_url,
        "business_city": user.business_city,
        "business_state": user.business_state,
        "operating_hours": user.operating_hours,
        "social_links": user.social_links or {},
    }


async def _ensure_slug(db: AsyncSession, user: User) -> None:
    if user.business_slug or not user.business_name:
        return
    import uuid as _uuid
    base = generate_slug(user.business_name)
    taken = (await db.execute(select(User.id).where(User.business_slug == base))).first()
    user.business_slug = f"{base}-{_uuid.uuid4().hex[:6]}" if taken else base
    await db.commit()


@router.get("/api/business/me")
async def my_business_page(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """The owner's public page settings + shareable link."""
    if not bp.is_business_account(user):
        raise HTTPException(status_code=403, detail="Business pages are for business and provider accounts")
    await _ensure_slug(db, user)
    return _page_owner_view(user)


@router.put("/api/business/me")
async def update_my_business_page(body: BusinessPageUpdate, user: User = Depends(get_current_user),
                                  db: AsyncSession = Depends(get_db)):
    """Edit the public page (description, website, logo, location, hours, social links). Verified businesses only."""
    if not bp.is_business_account(user):
        raise HTTPException(status_code=403, detail="Business pages are for business and provider accounts")
    if user.verification_status != "verified":
        raise HTTPException(status_code=403, detail={
            "code": "verification_required",
            "message": "Get your business verified to edit your public page and appear in the business directory."})
    data = body.model_dump(exclude_unset=True)
    if "social_links" in data:
        user.social_links = bp.normalize_social_links(data.pop("social_links")) or None
    if "business_website" in data:
        user.business_website = bp.normalize_website(data.pop("business_website"))
    for key, value in data.items():
        setattr(user, key, (value or "").strip() or None)
    await db.commit()
    await _ensure_slug(db, user)
    from services import cache
    await cache.delete_prefix(f"biz:{user.business_slug}")
    await cache.delete_prefix("dir:")
    return _page_owner_view(user)


# ==================== BUSINESS DIRECTORY ====================

DIRECTORY_PAGE_SIZE = 20
DIRECTORY_CACHE_TTL_S = 60
PUBLIC_PAGE_CACHE_TTL_S = 60


def _roles_text():
    # roles is a JSON array; its text form ('["merchant", "provider"]') is searchable on SQLite and Postgres
    return func.lower(cast(User.roles, String))


def _has_role(role: str):
    return or_(User.active_role == role, _roles_text().like(f'%"{role}"%'))


@router.get("/api/business/directory", dependencies=[Depends(rate_limit("directory", 60, 60))])
async def business_directory(
    q: Optional[str] = Query(None, max_length=100),
    categories: Optional[str] = Query(None, description="comma list: business,logistics,storage"),
    business_types: Optional[str] = Query(None, description="comma list of business_type values"),
    state: Optional[str] = Query(None, max_length=100),
    limit: int = Query(DIRECTORY_PAGE_SIZE, ge=1, le=DIRECTORY_PAGE_SIZE),
    offset: int = Query(0, ge=0, le=10_000),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Search verified businesses for partnerships, 20 per page. Multi-select filters match ANY value.

    All filtering, counting and paging happens in SQL (only the page's columns are loaded), and the
    page is cached for a minute (Redis when configured) because it is the same for every viewer."""
    from services import storage_billing as _billing
    from services import cache
    from routers.storage_listings import APPROVED_VETTING

    cats = bp.parse_multi(categories, bp.CATEGORIES)
    types = bp.parse_multi(business_types)
    qn = (q or "").strip().lower()
    st = (state or "").strip().lower()
    cache_key = "dir:" + "|".join([qn, ",".join(sorted(cats)), ",".join(sorted(types)), st, str(limit), str(offset)])

    page = await cache.get_json(cache_key)
    if page is None:
        live_storage = select(Asset.owner_id).where(and_(
            Asset.asset_type.in_(_billing.STORAGE_TYPES), Asset.status == "available",
            Asset.vetting_status.in_(APPROVED_VETTING)))
        active_carriers = select(LogisticsPartner.user_id).where(LogisticsPartner.is_active == True)  # noqa: E712
        conds = [
            User.verification_status == "verified",
            User.business_slug.isnot(None),
            User.business_name.isnot(None),
            or_(_has_role("merchant"), _has_role("provider")),
        ]
        if qn:
            like = f"%{qn}%"
            conds.append(or_(func.lower(User.business_name).like(like),
                             func.lower(func.coalesce(User.business_description, "")).like(like),
                             func.lower(func.coalesce(User.business_city, "")).like(like)))
        if st:
            conds.append(func.lower(User.business_state) == st)
        if types:
            conds.append(User.business_type.in_(types))
        if cats:
            cat_conds = []
            if "business" in cats:
                cat_conds.append(_has_role("merchant"))
            if "logistics" in cats:
                cat_conds.append(or_(User.offers_transportation == True, User.id.in_(active_carriers)))  # noqa: E712
            if "storage" in cats:
                cat_conds.append(or_(User.offers_warehousing == True, User.id.in_(live_storage)))  # noqa: E712
            conds.append(or_(*cat_conds))
        where = and_(*conds)

        total = (await db.execute(select(func.count(User.id)).where(where))).scalar() or 0
        rows = (await db.execute(
            select(User.id, User.business_name, User.business_slug, User.business_type,
                   User.business_description, User.business_logo_url, User.business_city,
                   User.business_state, User.rating, User.total_ratings, User.trust_tier,
                   User.social_links, User.roles, User.active_role,
                   User.offers_transportation, User.offers_warehousing)
            .where(where).order_by(User.business_name, User.id).offset(offset).limit(limit)
        )).all()

        ids = [r.id for r in rows]
        storage_owners, carriers = set(), set()
        if ids:
            storage_owners = set((await db.execute(live_storage.where(Asset.owner_id.in_(ids)))).scalars().all())
            carriers = set((await db.execute(active_carriers.where(LogisticsPartner.user_id.in_(ids)))).scalars().all())

        results = [{
            "business_name": r.business_name,
            "business_slug": r.business_slug,
            "share_url": bp.share_url(r.business_slug),
            "business_type": r.business_type,
            "business_description": (r.business_description or "")[:220] or None,
            "business_logo_url": r.business_logo_url,
            "business_city": r.business_city,
            "business_state": r.business_state,
            "categories": bp.categories_for(r, has_live_storage=r.id in storage_owners,
                                            has_carrier_listing=r.id in carriers),
            "rating": r.rating or 0,
            "total_ratings": r.total_ratings or 0,
            "trust_tier": r.trust_tier or "newbie",
            "verified": True,
            "has_social": bool(r.social_links),
        } for r in rows]
        page = {"total": total, "results": results}
        await cache.set_json(cache_key, page, DIRECTORY_CACHE_TTL_S)

    for item in page["results"]:
        item["is_you"] = bool(user.business_slug) and item["business_slug"] == user.business_slug
    next_offset = offset + len(page["results"])
    return {
        "total": page["total"],
        "results": page["results"],
        "limit": limit,
        "offset": offset,
        "has_more": next_offset < page["total"],
        "next_offset": next_offset if next_offset < page["total"] else None,
        "filters": {"categories": list(bp.CATEGORIES)},
    }


# ==================== PUBLIC BUSINESS PAGE ====================

@router.get("/api/business/{slug}")
async def get_business_page(
    slug: str,
    db: AsyncSession = Depends(get_db)
):
    """Public business page — no auth required. Returns business profile + schedules.
    Cached for a minute (Redis when configured): shared links can get bursts of visitors."""
    from services import cache
    cached = await cache.get_json(f"biz:{slug}")
    if cached is not None:
        return cached
    result = await db.execute(select(User).where(User.business_slug == slug))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Business not found")
    
    # Base profile
    profile = {
        "id": user.id,
        "business_name": user.business_name,
        "business_type": user.business_type,
        "business_description": user.business_description,
        "business_address": user.business_address,
        "business_city": user.business_city,
        "business_state": user.business_state,
        "business_logo_url": user.business_logo_url,
        "business_website": user.business_website,
        "business_slug": user.business_slug,
        "share_url": bp.share_url(user.business_slug),
        "social_links": (user.social_links or {}) if user.verification_status == "verified" else {},
        "active_role": user.active_role,
        "trust_tier": user.trust_tier,
        "rating": user.rating,
        "total_ratings": user.total_ratings,
        "kyc_verified": user.kyc_verified,
        "verification_status": user.verification_status,
        "member_since": user.created_at.isoformat() if user.created_at else None,
        "offers_transportation": user.offers_transportation,
        "offers_warehousing": user.offers_warehousing,
        # Enriched fields (Phase 2)
        "industry_vertical": user.industry_vertical,
        "employee_count": user.employee_count,
        "certifications": user.certifications or [],
        "operating_hours": user.operating_hours,
        "service_level_expectation": user.service_level_expectation,
        "phone": user.phone,
    }
    
    # Active schedules (anyone offering transport may run them — not tied to active_role)
    from routers.schedules import next_departure
    schedules = []
    sched_result = await db.execute(
        select(DeliverySchedule)
        .where(and_(DeliverySchedule.provider_id == user.id, DeliverySchedule.is_active == True))
        .order_by(DeliverySchedule.created_at.desc())
        .limit(20)
    )
    for s in sched_result.scalars().all():
        nxt = next_departure(s)
        if nxt is None:
            continue   # past one-time trip
        data = _serialize_schedule(s, user)
        data["next_departure"] = nxt.isoformat()
        schedules.append(data)
    
    # Count completed orders
    completed_result = await db.execute(
        select(func.count(Order.id)).where(and_(
            or_(Order.assigned_driver_id == user.id, Order.merchant_id == user.id),
            Order.status == "delivered"
        ))
    )
    completed_count = completed_result.scalar() or 0
    
    # Assets summary (types and count)
    assets_result = await db.execute(
        select(Asset.asset_type, func.count(Asset.id))
        .where(Asset.owner_id == user.id)
        .group_by(Asset.asset_type)
    )
    assets_summary = {row[0]: row[1] for row in assets_result.all()}
    
    # Coverage across the business's active carrier listings
    coverage, states = [], set()
    partner_result = await db.execute(
        select(LogisticsPartner).where(and_(
            LogisticsPartner.user_id == user.id, LogisticsPartner.is_active == True
        ))
    )
    for partner in partner_result.scalars().all():
        coverage.extend(partner.coverage_zones or [])
        states.update(partner.coverage_states or [])
    
    profile["schedules"] = schedules
    profile["completed_orders"] = completed_count
    profile["assets_summary"] = assets_summary
    profile["coverage_zones"] = coverage
    profile["coverage_states"] = sorted(states)

    await cache.set_json(f"biz:{slug}", profile, PUBLIC_PAGE_CACHE_TTL_S)
    return profile


@router.post("/api/business/{slug}/request-partnership")
async def request_partnership(
    slug: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Request a partnership with a business (creates PartnerConnection)."""
    # Find the target business
    target_result = await db.execute(select(User).where(User.business_slug == slug))
    target = target_result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Business not found")
    
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="Cannot partner with yourself")
    
    # Find the target's logistics partner profile (first active listing)
    lp_result = await db.execute(
        select(LogisticsPartner)
        .where(and_(LogisticsPartner.user_id == target.id, LogisticsPartner.is_active == True))
        .order_by(LogisticsPartner.created_at)
        .limit(1)
    )
    partner = lp_result.scalar_one_or_none()
    if not partner:
        raise HTTPException(status_code=400, detail="This business is not a registered logistics partner")
    
    # Check if connection already exists
    existing = await db.execute(
        select(PartnerConnection).where(and_(
            PartnerConnection.business_id == user.id,
            PartnerConnection.partner_id == partner.id
        ))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Partnership already exists or pending")
    
    # Create connection request
    connection = PartnerConnection(
        business_id=user.id,
        partner_id=partner.id,
        status="pending",
    )
    db.add(connection)
    await db.commit()
    
    return {"message": "Partnership request sent", "partner_name": target.business_name}


