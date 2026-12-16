# /app/backend/dependencies.py
# Shared dependencies, auth helpers, and utility functions used across routers.

import re
import json
import uuid
import math
import secrets
import logging
from datetime import datetime, timezone, timedelta

import bcrypt
import jwt
from fastapi import Header, Depends, HTTPException
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from config import SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_HOURS, VAPID_PRIVATE_KEY, VAPID_SUBJECT
from database import get_db
from models import User, APIKey, PushSubscription, Notification
from schemas import UserResponse

logger = logging.getLogger("strapq")

# Push notification imports
try:
    from pywebpush import webpush, WebPushException
    PUSH_AVAILABLE = True
except ImportError:
    PUSH_AVAILABLE = False


# ==================== PASSWORD HASHING ====================

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode('utf-8'), hashed.encode('utf-8'))


# ==================== JWT ====================

def create_access_token(data: dict, expires_delta: timedelta = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# ==================== AUTH DEPENDENCIES ====================

async def get_current_user(
    authorization: str = Header(None),
    db: AsyncSession = Depends(get_db)
) -> User:
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(status_code=401, detail="Not authenticated")

    token = authorization.replace('Bearer ', '')
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get('sub')
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        # Special-purpose tokens (e.g. password-reset links) are not login sessions
        if payload.get('purpose'):
            raise HTTPException(status_code=401, detail="Invalid token")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    return user


def is_admin(user: User) -> bool:
    return "admin" in (user.roles or [])


async def require_admin(user: User = Depends(get_current_user)) -> User:
    """Dependency: the caller must hold the admin role."""
    if not is_admin(user):
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def is_super_admin(user: User) -> bool:
    """The single platform owner account (bootstrapped once with manage_admin.py bootstrap-super)."""
    roles = user.roles or []
    return "super_admin" in roles and "admin" in roles


async def require_super_admin(user: User = Depends(get_current_user)) -> User:
    """Dependency: only the super admin may add/remove strapQ admins."""
    if not is_super_admin(user):
        raise HTTPException(status_code=403, detail="Super admin access required")
    return user


def ensure_feature(feature: str) -> None:
    """Raise 403 feature_disabled when a launch-phase flag (config.feature_flags) is off."""
    from config import feature_flags
    if not feature_flags().get(feature, False):
        raise HTTPException(status_code=403, detail={
            "code": "feature_disabled",
            "feature": feature,
            "message": f"{feature.capitalize()} features are coming soon on strapQ.",
        })


def require_feature(feature: str):
    """Dependency factory: `dependencies=[Depends(require_feature("providers"))]`."""
    async def _dep() -> None:
        ensure_feature(feature)
    return _dep


async def verify_api_key(
    x_api_key: str = Header(None),
    db: AsyncSession = Depends(get_db)
) -> APIKey:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")

    result = await db.execute(
        select(APIKey).where(and_(APIKey.key == x_api_key, APIKey.is_active == True))
    )
    api_key = result.scalar_one_or_none()
    if not api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")

    return api_key


# ==================== USER RESPONSE BUILDER ====================

def build_user_response(user: User) -> UserResponse:
    """Build a complete UserResponse from a User model — single source of truth for all auth endpoints."""
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        business_name=user.business_name,
        roles=user.roles,
        active_role=user.active_role,
        trust_tier=user.trust_tier,
        kyc_verified=user.kyc_verified,
        rating=user.rating,
        wallet_balance=user.wallet_balance,
        dva_bank_name=user.dva_bank_name,
        dva_account_number=user.dva_account_number,
        dva_account_name=user.dva_account_name,
        wallet_type=user.wallet_type,
        current_debt=user.current_debt,
        debt_blocked=user.debt_blocked,
        verification_status=user.verification_status,
        whatsapp_number=user.whatsapp_number,
        notification_preference=user.notification_preference,
        business_type=user.business_type,
        business_address=user.business_address,
        business_city=user.business_city,
        business_state=user.business_state,
        business_description=user.business_description,
        business_logo_url=user.business_logo_url,
        business_website=user.business_website,
        business_slug=user.business_slug,
        employee_count=user.employee_count,
        annual_shipment_volume=user.annual_shipment_volume,
        average_order_weight_kg=user.average_order_weight_kg,
        industry_vertical=user.industry_vertical,
        certifications=user.certifications,
        operating_hours=user.operating_hours,
        service_level_expectation=user.service_level_expectation,
        offers_transportation=user.offers_transportation,
        offers_warehousing=user.offers_warehousing,
        vehicle_type=user.vehicle_type,
        vehicle_size_class=user.vehicle_size_class,
        vehicle_wheels=user.vehicle_wheels,
        vehicle_seats=user.vehicle_seats,
        vehicle_fuel_type=user.vehicle_fuel_type,
        vehicle_plate=user.vehicle_plate,
        vehicle_make=user.vehicle_make,
        vehicle_model_name=user.vehicle_model_name,
        vehicle_year=user.vehicle_year,
        vehicle_color=user.vehicle_color,
        vehicle_body_type=getattr(user, "vehicle_body_type", None),
        vehicle_photo_url=user.vehicle_photo_url,
        driver_onboarding_complete=user.driver_onboarding_complete,
    )


# ==================== GENERATORS ====================

def generate_tracking_code() -> str:
    return f"STQ-{uuid.uuid4().hex[:8].upper()}"

def generate_api_key_value() -> str:
    # Same prefix the /v1 API authenticates (services/v1/auth.py)
    return f"stpq_{secrets.token_hex(24)}"

def generate_slug(name: str) -> str:
    """Generate URL-safe slug from a business name."""
    slug = re.sub(r'[^\w\s-]', '', name.lower().strip())
    slug = re.sub(r'[-\s]+', '-', slug)
    # Words used by /api/business/* routes can't be a business's page address
    if slug in ("me", "directory", ""):
        slug = f"{slug or 'business'}-co"
    return slug[:90]


# ==================== DISTANCE CALCULATION ====================

def calculate_distance(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate distance between two coordinates in kilometers (Haversine)"""
    R = 6371  # Earth's radius in km
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lng = math.radians(lng2 - lng1)

    a = math.sin(delta_lat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lng/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

    return R * c


# ==================== STORAGE SLOT CALCULATIONS ====================

def calculate_storage_slots(length_m: float, width_m: float, height_m: float = None) -> dict:
    """Calculate storage slots with 85% buffer rule using square meters (floor area)

    1 strapQ Slot = 1 square meter (1m²) of floor space
    """
    floor_area = length_m * width_m
    raw_slots = int(floor_area)
    available_slots = int(raw_slots * 0.85)
    return {
        "floor_area_sqm": floor_area,
        "raw_slots": raw_slots,
        "available_slots": available_slots,
        "height_m": height_m
    }


# ==================== COMPREHENSIVE SLOT MATRIX ====================
# 1 strapQ Slot = 1 square meter (1m²) of floor space
# Benchmark: 1 Slot (1m²) safely holds 2 standard 50kg bags of rice tightly stacked

SLOT_MATRIX = {
    "agricultural_non_perishable": {
        "quadrant": "Q1",
        "items": [
            {"name": "50kg Bag of Rice", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Bags of Rice"},
            {"name": "25L Jerrycan (Palm Oil)", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Jerrycans"},
            {"name": "Large Sack of Watermelons/Oranges", "slot_value": 2.5, "reference": "2.5 Slots (2.5m²) holds 1 Large Sack"},
        ],
        "examples": ["Grains", "Nuts", "Tubers", "Hard Fruits", "Rice", "Beans", "Palm Oil"]
    },
    "agricultural_perishable": {
        "quadrant": "Q2",
        "items": [
            {"name": "Standard Plastic Crate (Tomatoes)", "slot_value": 0.33, "reference": "1 Slot (1m²) holds 3 Plastic Crates"},
        ],
        "examples": ["Fresh Produce", "Soft Fruits", "Vegetables", "Tomatoes", "Peppers"]
    },
    "non_agricultural_non_perishable": {
        "quadrant": "Q3",
        "items": [
            {"name": "Solar Panel (400W/500W)", "slot_value": 0.2, "reference": "1 Slot (1m²) holds 5 Solar Panels (Stacked)"},
            {"name": "Small Inverter & Battery", "slot_value": 0.3, "reference": "1 Slot (1m²) holds 3 Small Inverters/Batteries"},
            {"name": "Small Carton (Laptop, Blender)", "slot_value": 0.3, "reference": "1 Slot (1m²) holds 3 Small Cartons"},
            {"name": "Medium Carton", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Medium Cartons"},
            {"name": "Large Inverter & Large Battery", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Large Inverters/Batteries"},
            {"name": "Large Carton (Small Tiger Gen, Computer)", "slot_value": 1.0, "reference": "1 Slot (1m²) holds 1 Large Carton"},
        ],
        "examples": ["Tech", "Electronics", "Hardware", "Appliances", "Solar", "Inverters"]
    },
    "non_agricultural_perishable": {
        "quadrant": "Q4",
        "items": [
            {"name": "Medium Skincare/Pharma Carton", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Medium Cartons"},
        ],
        "examples": ["Skincare", "Pharmaceuticals", "Cosmetics", "Temperature-Sensitive Goods"]
    }
}

VISUAL_PROXY_OPTIONS = [
    {"label": "Half the size of a rice bag", "slot_value": 0.25, "items_per_slot": 4},
    {"label": "Exactly the same size as a rice bag", "slot_value": 0.5, "items_per_slot": 2},
    {"label": "Twice as big as a rice bag", "slot_value": 1.0, "items_per_slot": 1},
    {"label": "Five times as big as a rice bag", "slot_value": 2.5, "items_per_slot": 0.4},
]

from schemas import SlotReferenceResponse

def get_slot_reference(storage_category: str, perishable_type: str) -> SlotReferenceResponse:
    """Get visual reference for slot capacity based on 4-quadrant system"""
    matrix_key = f"{storage_category}_{perishable_type}"
    matrix_data = SLOT_MATRIX.get(matrix_key, SLOT_MATRIX["non_agricultural_non_perishable"])

    primary_item = matrix_data["items"][0] if matrix_data["items"] else None
    reference_text = primary_item["reference"] if primary_item else "1 Slot holds standard items"

    return SlotReferenceResponse(
        quadrant=matrix_data["quadrant"],
        category=storage_category,
        perishable=perishable_type,
        reference_text=reference_text,
        examples=matrix_data["examples"]
    )


# ==================== PUSH NOTIFICATIONS ====================

async def notify_user(user_id: str, title: str, body: str, url: str, db: AsyncSession):
    """Record an in-app notification, then send web push if configured.

    Commits the session (sessions use expire_on_commit=False); callers notify
    after their own commit, so this only persists the inbox row.
    """
    if user_id:
        try:
            db.add(Notification(user_id=user_id, title=(title or "")[:200], body=body, link=url))
            await db.commit()
        except Exception as e:  # inbox is best-effort
            logger.warning(f"in-app notification failed: {e}")
            try:
                await db.rollback()
            except Exception:
                pass

    if not user_id:
        return False

    sent_mobile = await _send_expo_push(user_id, title, body, url, db)

    if not PUSH_AVAILABLE or not VAPID_PRIVATE_KEY:
        return sent_mobile

    result = await db.execute(
        select(PushSubscription).where(PushSubscription.user_id == user_id)
    )
    subscriptions = result.scalars().all()

    payload = json.dumps({"title": title, "body": body, "url": url})
    for sub in subscriptions:
        try:
            webpush(
                subscription_info=sub.subscription,
                data=payload,
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims={"sub": VAPID_SUBJECT}
            )
        except WebPushException as e:
            logger.error(f"Push notification failed: {e}")

    return True


EXPO_PUSH_URL = "https://exp.host/--/api/v2/push/send"


async def _send_expo_push(user_id: str, title: str, body: str, url: str, db: AsyncSession) -> bool:
    """Push to the user's registered mobile devices (Expo push tokens). Best-effort."""
    from models import MobileDevice
    try:
        devices = (await db.execute(select(MobileDevice).where(MobileDevice.user_id == user_id))).scalars().all()
    except Exception as e:
        logger.warning(f"mobile device lookup failed: {e}")
        return False
    tokens = [d.token for d in devices if (d.token or "").startswith(("ExponentPushToken", "ExpoPushToken"))]
    if not tokens:
        return False

    import httpx
    messages = [{"to": t, "title": title, "body": body, "sound": "default", "priority": "high",
                 "channelId": "default", "data": {"url": url}} for t in tokens]
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.post(EXPO_PUSH_URL, json=messages, headers={"Accept": "application/json"})
        tickets = (resp.json() or {}).get("data", []) if resp.status_code == 200 else []
    except Exception as e:
        logger.warning(f"Expo push failed: {e}")
        return False

    # Forget tokens Expo says are dead (app uninstalled / token rotated)
    dead = [tokens[i] for i, t in enumerate(tickets)
            if isinstance(t, dict) and t.get("status") == "error"
            and (t.get("details") or {}).get("error") == "DeviceNotRegistered" and i < len(tokens)]
    if dead:
        try:
            from sqlalchemy import delete as sa_delete
            await db.execute(sa_delete(MobileDevice).where(MobileDevice.token.in_(dead)))
            await db.commit()
        except Exception:
            await db.rollback()
    return any(isinstance(t, dict) and t.get("status") == "ok" for t in tickets)


# ==================== TEAM MEMBERS: ACTING FOR A BUSINESS ====================

from dataclasses import dataclass, field
from typing import Optional as _Optional


@dataclass
class Actor:
    """Who is calling and on whose behalf.

    user   — the logged-in account (use for audit / timeline actor ids)
    owner  — the business the request acts for (use for data scope: merchant_id, user_id, …)
    """
    user: User
    owner: User
    permissions: set = field(default_factory=lambda: {"*"})
    is_owner: bool = True
    membership_id: _Optional[str] = None

    def can(self, perm: str) -> bool:
        from services.permissions import has_permission
        return has_permission(self.permissions, perm)

    def audit_meta(self) -> _Optional[dict]:
        """Order.meta stamp recording which team member acted (None for the owner)."""
        if self.is_owner or self.user is None:
            return None
        return {"created_by": self.user.id, "created_by_name": self.user.full_name,
                "membership_id": self.membership_id}


def as_actor(value) -> Actor:
    """Accept an Actor or a bare User (direct calls / legacy tests) and return an Actor."""
    if isinstance(value, Actor):
        return value
    return Actor(user=value, owner=value, permissions={"*"}, is_owner=True)


async def resolve_actor(user: User, act_as: _Optional[str], db: AsyncSession) -> Actor:
    """Owner actor when act_as is empty / self; otherwise the ACTIVE membership's role perms."""
    from models import BusinessMember, BusinessRole
    act_as = (act_as or "").strip()
    if not act_as or act_as == user.id:
        return Actor(user=user, owner=user, permissions={"*"}, is_owner=True)

    row = (await db.execute(
        select(BusinessMember, BusinessRole)
        .join(BusinessRole, BusinessRole.id == BusinessMember.role_id)
        .where(and_(
            BusinessMember.owner_id == act_as,
            BusinessMember.member_user_id == user.id,
            BusinessMember.status == "active",
        ))
    )).first()
    if not row:
        raise HTTPException(status_code=403, detail="You are not an active team member of this business")
    member, role = row
    owner = (await db.execute(select(User).where(User.id == act_as))).scalar_one_or_none()
    if not owner:
        raise HTTPException(status_code=403, detail="Business account not found")
    return Actor(user=user, owner=owner, permissions=set(role.permissions or []),
                 is_owner=False, membership_id=member.id)


async def get_actor(
    x_act_as: _Optional[str] = Header(None, alias="X-Act-As"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Actor:
    """Dependency: resolve the caller (and the business they act for via X-Act-As)."""
    return await resolve_actor(user, x_act_as, db)


def require_permission(*perms: str):
    """Dependency factory: the actor must hold ALL of `perms` for the business it acts for.

        actor: Actor = Depends(require_permission("orders:create"))
    """
    async def _dep(actor: Actor = Depends(get_actor)) -> Actor:
        missing = [p for p in perms if not actor.can(p)]
        if missing:
            raise HTTPException(status_code=403, detail={
                "code": "permission_denied",
                "missing": missing,
                "message": "Your role doesn't allow this. Ask the account owner for access.",
            })
        return actor
    return _dep
