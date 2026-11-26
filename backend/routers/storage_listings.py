# /app/backend/routers/storage_listings.py
# Storage listings — launch Phase 1 (list + request; space is paid for off-platform).
#
# Storage owners (provider role, storage-only while transport providers are in Phase 2):
#   GET    /api/storage/config                         types, monthly fees, rules
#   GET    /api/storage/listings/mine                  my listings (+ billing state, pending requests)
#   POST   /api/storage/listings                       create (draft, or publish=true)
#   PUT    /api/storage/listings/{id}                  update (publish / unpublish)
#   DELETE /api/storage/listings/{id}                  archive
#   GET    /api/storage/listings/{id}/subscription
#   POST   /api/storage/listings/{id}/subscription/renew
#   GET    /api/storage/requests/received
#   POST   /api/storage/requests/{id}/accept           may charge the monthly subscription
#   POST   /api/storage/requests/{id}/decline
# Businesses / individuals:
#   GET    /api/storage/browse                         public: published listings
#   GET    /api/storage/browse/{id}                    public: one listing
#   POST   /api/storage/listings/{id}/requests         ask for space
#   GET    /api/storage/requests/sent
#   POST   /api/storage/requests/{id}/cancel

import html
import logging
from datetime import date, datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from config import STORAGE_MIN_PHOTOS, STORAGE_FREE_PERIOD_DAYS, STORAGE_SUB_PERIOD_DAYS, STORAGE_OWNER_SUBSCRIPTION_ENABLED
from services import storage_rent
from database import get_db
from dependencies import get_current_user, notify_user, require_feature
from models import Asset, User, StorageRequest, StorageSubscription
from services import storage_billing as billing
from services.money import money

logger = logging.getLogger("strapq")

router = APIRouter(tags=["Storage Listings"], dependencies=[Depends(require_feature("storage_listings"))])

# ── strapQ review ("vetting") before a listing is visible in the marketplace ──
#   unvetted        never submitted (draft)
#   pending_review  owner published; waiting for a strapQ admin
#   virtually_vetted / inspected  approved — visible to businesses
#   rejected        admin sent it back (see vetting_notes); owner edits + republishes
#   suspended       taken down by strapQ
APPROVED_VETTING = ("virtually_vetted", "inspected")
# Editing these on an approved listing sends it back for review
REVIEWED_FIELDS = ("name", "asset_type", "description", "address", "city", "state", "lat", "lng",
                   "floor_area_sqm", "photos", "photos_outside", "photos_inside", "video_url",
                   "storage_category", "perishable_type", "temp_min_c", "temp_max_c",
                   "storage_types", "facilities", "vehicle_access")

RENTAL_MODES = ("full", "shared_slot")          # whole space | shared (rent by m²)
CATEGORIES = ("agricultural", "non_agricultural")
PERISHABLE = ("perishable", "non_perishable")
# Storage zones on site (several allowed)
STORAGE_ZONE_TYPES = {
    "dry": {"label": "Dry storage", "hint": "Standard space"},
    "cold": {"label": "Cold storage", "hint": "Refrigerated / frozen"},
    "climate_controlled": {"label": "Climate-controlled", "hint": "Regulated temperature for sensitive products"},
    "hazmat": {"label": "HAZMAT zone", "hint": "Hazardous goods — fertiliser, chemicals, etc."},
}
TEMPERATURE_ZONES = ("cold", "climate_controlled")
# Facilities the owner can tick (several allowed)
FACILITIES = {
    "cctv": "CCTV",
    "security_24_7": "24/7 human security",
    "perimeter_fencing": "Perimeter fencing",
    "fire_fighting": "Fire-fighting system",
    "onsite_office": "On-site office space for merchants (clearing)",
    "restroom": "Restroom",
    "internet_wifi": "Internet / Wi-Fi",
    "call_network": "Phone network coverage",
}
FEATURE_OPTIONS = [
    "24/7 security", "CCTV", "Fenced compound", "Power backup / generator", "Fire safety equipment",
    "Loading bay", "Forklift", "Pallet racking", "Ventilation", "Air-conditioned",
    "Refrigerated", "Pest control", "Insurance", "24/7 access", "Truck access", "Staff on site",
]


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat() if dt else None


# ── listings: validation & serialization ──

class ListingInput(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    asset_type: Optional[str] = None
    description: Optional[str] = Field(None, max_length=5000)
    address: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=100)
    lat: Optional[float] = None
    lng: Optional[float] = None
    floor_area_sqm: Optional[float] = Field(None, ge=0)
    length_m: Optional[float] = Field(None, ge=0)
    width_m: Optional[float] = Field(None, ge=0)
    height_m: Optional[float] = Field(None, ge=0)
    capacity_mt: Optional[float] = Field(None, ge=0)
    rental_mode: Optional[str] = None
    price_per_month: Optional[float] = Field(None, ge=0)     # whole space / month
    price_per_slot: Optional[float] = Field(None, ge=0)      # per m² / month (shared)
    min_booking_days: Optional[int] = Field(None, ge=1, le=3650)
    storage_category: Optional[str] = None
    perishable_type: Optional[str] = None
    allowed_items: Optional[List[str]] = None
    features: Optional[List[str]] = None
    temp_min_c: Optional[float] = None
    temp_max_c: Optional[float] = None
    photos: Optional[List[str]] = None              # legacy; set automatically from outside + inside
    photos_outside: Optional[List[str]] = None      # camera-only, at least STORAGE_MIN_PHOTOS
    photos_inside: Optional[List[str]] = None       # camera-only, at least STORAGE_MIN_PHOTOS
    storage_types: Optional[List[str]] = None       # dry | cold | climate_controlled | hazmat
    facilities: Optional[List[str]] = None          # keys of FACILITIES
    vehicle_access: Optional[List[str]] = None      # vehicle types that can reach the site
    video_url: Optional[str] = Field(None, max_length=500)
    publish: Optional[bool] = None


def missing_fields(a: Asset) -> list[str]:
    """What still has to be filled in before a listing can be published."""
    miss = []
    if not (a.name and len(a.name.strip()) >= 3):
        miss.append("name")
    if a.asset_type not in billing.STORAGE_TYPES:
        miss.append("asset_type")
    if not (a.description and len(a.description.strip()) >= 30):
        miss.append("description (at least 30 characters)")
    for f in ("city", "state"):
        if not (getattr(a, f) or "").strip():
            miss.append(f)
    if not (a.address or "").strip() and (a.lat is None or a.lng is None):
        miss.append("address (type it, or use your current location)")
    if not (a.floor_area_sqm or 0) > 0:
        miss.append("floor_area_sqm")
    if a.rental_mode not in RENTAL_MODES:
        miss.append("rental_mode")
    elif a.rental_mode == "full" and not (a.price_per_month or 0) > 0:
        miss.append("price_per_month")
    elif a.rental_mode == "shared_slot" and not (a.price_per_slot or 0) > 0:
        miss.append("price_per_slot (per m² per month)")
    if a.storage_category not in CATEGORIES:
        miss.append("storage_category")
    if a.perishable_type not in PERISHABLE:
        miss.append("perishable_type")
    zones = a.storage_types or []
    if not zones:
        miss.append("storage type (dry, cold, climate-controlled or HAZMAT)")
    needs_temp = a.asset_type == "cold_storage" or any(z in TEMPERATURE_ZONES for z in zones)
    if needs_temp and (a.temp_min_c is None or a.temp_max_c is None):
        miss.append("temperature range (cold / climate-controlled storage)")
    if not (a.vehicle_access or []):
        miss.append("vehicle access (which vehicles can reach the site)")
    for side, label in (("photos_outside", "outside"), ("photos_inside", "inside")):
        n = len([p for p in (getattr(a, side) or []) if p])
        if n < STORAGE_MIN_PHOTOS:
            miss.append(f"photos of the {label} (at least {STORAGE_MIN_PHOTOS} taken with your camera, you have {n})")
    return miss


def _camera_photos(values, owner_id: str, label: str) -> list[str]:
    """Storage photos must be taken with the in-app camera and uploaded from the owner's account."""
    from services import storage_service as storage
    photos = list(dict.fromkeys(str(p).strip() for p in (values or []) if str(p or "").strip()))[:20]
    for ref in photos:
        if len(ref) > 1000 or not storage.key_from_ref(ref):
            raise HTTPException(status_code=422, detail=f"{label} photos must be taken in the app")
        if storage.owner_id_from_ref(ref) != owner_id:
            raise HTTPException(status_code=422, detail=f"{label} photos must be uploaded from your own account")
        if storage.capture_source(ref) != "camera":
            raise HTTPException(status_code=422, detail=f"{label} photos must be taken with your camera — gallery uploads aren't accepted")
    return photos


def _subset(values, allowed, label: str) -> list[str]:
    out = list(dict.fromkeys(str(v).strip().lower() for v in (values or []) if str(v or "").strip()))
    bad = [v for v in out if v not in allowed]
    if bad:
        raise HTTPException(status_code=422, detail=f"Unknown {label}: {', '.join(bad)}. Use: {', '.join(allowed)}")
    return out


def _apply(a: Asset, data: dict) -> None:
    if "asset_type" in data and data["asset_type"] is not None and data["asset_type"] not in billing.STORAGE_TYPES:
        raise HTTPException(status_code=422, detail=f"asset_type must be one of {list(billing.STORAGE_TYPES)}")
    if data.get("rental_mode") not in (None, *RENTAL_MODES):
        raise HTTPException(status_code=422, detail="rental_mode must be 'full' (whole space) or 'shared_slot' (shared, by m²)")
    if data.get("storage_category") not in (None, *CATEGORIES):
        raise HTTPException(status_code=422, detail=f"storage_category must be one of {list(CATEGORIES)}")
    if data.get("perishable_type") not in (None, *PERISHABLE):
        raise HTTPException(status_code=422, detail=f"perishable_type must be one of {list(PERISHABLE)}")
    data.pop("photos", None)       # derived from outside + inside below
    if data.get("photos_outside") is not None:
        data["photos_outside"] = _camera_photos(data["photos_outside"], a.owner_id, "Outside")
    if data.get("photos_inside") is not None:
        data["photos_inside"] = _camera_photos(data["photos_inside"], a.owner_id, "Inside")
    if data.get("storage_types") is not None:
        data["storage_types"] = _subset(data["storage_types"], list(STORAGE_ZONE_TYPES), "storage type")
    if data.get("facilities") is not None:
        data["facilities"] = _subset(data["facilities"], list(FACILITIES), "facility")
    if data.get("vehicle_access") is not None:
        from services.shipment_service import normalize_vehicle_types
        data["vehicle_access"] = normalize_vehicle_types(None, data["vehicle_access"]) or []
    for key, value in data.items():
        if key == "publish":
            continue
        if isinstance(value, str):
            value = value.strip()
        setattr(a, key, value)
    if "photos_outside" in data or "photos_inside" in data:
        a.photos = list(a.photos_outside or []) + list(a.photos_inside or [])
    # Size: derive floor area from L x W when given; capacity in 1 m² slots (85% usable)
    if (data.get("length_m") or data.get("width_m")) and a.length_m and a.width_m and not data.get("floor_area_sqm"):
        a.floor_area_sqm = round(a.length_m * a.width_m, 2)
    if a.floor_area_sqm:
        total = int((a.floor_area_sqm or 0) * 0.85)
        a.total_slots = total
        a.available_slots = max(0, total - (a.booked_slots or 0))


def serialize_listing(a: Asset, *, owner_view: bool, owner: Optional[User] = None,
                      sub: Optional[StorageSubscription] = None, pending: int = 0) -> dict:
    d = {
        "id": a.id,
        "name": a.name,
        "asset_type": a.asset_type,
        "type_label": billing.TYPE_LABELS.get(a.asset_type, a.asset_type),
        "description": a.description,
        "city": a.city,
        "state": a.state,
        "floor_area_sqm": a.floor_area_sqm,
        "length_m": a.length_m, "width_m": a.width_m, "height_m": a.height_m,
        "capacity_mt": a.capacity_mt,
        "rental_mode": a.rental_mode,
        "price_per_month": a.price_per_month,
        "price_per_slot": a.price_per_slot,
        "min_booking_days": a.min_booking_days,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "allowed_items": a.allowed_items or [],
        "features": a.features or [],
        "temp_min_c": a.temp_min_c, "temp_max_c": a.temp_max_c,
        "photos": a.photos or [],
        "photos_outside": a.photos_outside or [],
        "photos_inside": a.photos_inside or [],
        "storage_types": a.storage_types or [],
        "storage_type_labels": [STORAGE_ZONE_TYPES[z]["label"] for z in (a.storage_types or []) if z in STORAGE_ZONE_TYPES],
        "facilities": a.facilities or [],
        "facility_labels": [FACILITIES[f] for f in (a.facilities or []) if f in FACILITIES],
        "vehicle_access": a.vehicle_access or [],
        "video_url": a.video_url,
        "is_trusted": bool(a.is_trusted),
        "vetting_status": a.vetting_status,
        "created_at": _iso(a.created_at),
    }
    if owner is not None:
        d["provider"] = {"business_name": owner.business_name or owner.full_name,
                         "logo_url": owner.business_logo_url,
                         "verified": owner.verification_status == "verified"}
    if owner_view:
        d.update({
            "address": a.address, "lat": a.lat, "lng": a.lng,
            "status": a.status,
            "published": a.status == "available",
            # Visible to businesses only once published AND approved by strapQ
            "live": a.status == "available" and a.vetting_status in APPROVED_VETTING,
            "review": {
                "status": "approved" if a.vetting_status in APPROVED_VETTING else (a.vetting_status or "unvetted"),
                "notes": a.vetting_notes,
                "reviewed_at": _iso(a.vetting_reviewed_at),
            },
            "missing": missing_fields(a),
            "subscription": billing.state_of(sub, a.asset_type) if STORAGE_OWNER_SUBSCRIPTION_ENABLED else None,
            "pending_requests": pending,
        })
    return d


async def _require_provider(user: User) -> None:
    if "provider" not in (user.roles or []):
        raise HTTPException(status_code=403, detail="Only storage providers can list space. Add the provider role first.")


async def _my_listing(db: AsyncSession, user: User, listing_id: str) -> Asset:
    a = (await db.execute(select(Asset).where(and_(
        Asset.id == listing_id, Asset.owner_id == user.id, Asset.asset_type.in_(billing.STORAGE_TYPES)))
    )).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Listing not found")
    return a


def _publish_or_raise(a: Asset) -> None:
    miss = missing_fields(a)
    if miss:
        raise HTTPException(status_code=422, detail={
            "code": "listing_incomplete", "missing": miss,
            "message": "Complete your listing before publishing: " + ", ".join(miss),
        })
    if a.vetting_status == "suspended":
        raise HTTPException(status_code=403, detail="This listing was suspended by strapQ. Contact support.")
    a.status = "available"
    if a.vetting_status not in APPROVED_VETTING:
        # Not visible until a strapQ admin approves it (owner KYC + photos + details)
        a.vetting_status = "pending_review"


# ── config ──

@router.get("/api/storage/config")
async def storage_config():
    return {
        "types": billing.fee_table(),
        "rental_modes": [{"value": "full", "label": "Whole space"},
                         {"value": "shared_slot", "label": "Shared — rent by m²"}],
        "categories": list(CATEGORIES),
        "perishable_types": list(PERISHABLE),
        "feature_options": FEATURE_OPTIONS,
        "storage_types": [{"value": k, **v} for k, v in STORAGE_ZONE_TYPES.items()],
        "facilities": [{"value": k, "label": v} for k, v in FACILITIES.items()],
        "min_photos": STORAGE_MIN_PHOTOS,              # per side: outside AND inside
        "photo_rules": f"Take at least {STORAGE_MIN_PHOTOS} photos of the outside and {STORAGE_MIN_PHOTOS} of the inside with your camera.",
        "free_period_days": STORAGE_FREE_PERIOD_DAYS,
        "period_days": STORAGE_SUB_PERIOD_DAYS,
        "renter_fee_rate": storage_rent.fee_rate(),
        "billing_periods": ["monthly", "yearly"],
        "owner_subscription": STORAGE_OWNER_SUBSCRIPTION_ENABLED,
        "rules": [
            "Listing your space is free. strapQ reviews every listing before it goes live.",
            "Renters pay rent monthly or yearly through strapQ, plus a "
            f"{storage_rent.fee_rate() * 100:g}% service fee. You receive the full rent in your wallet.",
            "The exact address and contacts are shared once the renter pays.",
        ] if not STORAGE_OWNER_SUBSCRIPTION_ENABLED else [
            "Listing your space is free.",
            "Your first customer is free and starts a free month.",
            "After that — a second customer, or any customer once the free month ends — "
            "you pay the monthly subscription from your wallet to accept.",
            "One paid month covers every customer you accept in that month.",
        ],
    }


# ── owner: listings ──

@router.get("/api/storage/listings/mine")
async def my_listings(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    assets = (await db.execute(
        select(Asset).where(and_(Asset.owner_id == user.id, Asset.asset_type.in_(billing.STORAGE_TYPES),
                                 Asset.status != "archived"))
        .order_by(Asset.created_at.desc())
    )).scalars().all()
    ids = [a.id for a in assets]
    subs, pending = {}, {}
    if ids:
        subs = {s.asset_id: s for s in (await db.execute(
            select(StorageSubscription).where(StorageSubscription.asset_id.in_(ids)))).scalars().all()}
        pending = dict((await db.execute(
            select(StorageRequest.asset_id, func.count(StorageRequest.id))
            .where(and_(StorageRequest.asset_id.in_(ids), StorageRequest.status == "pending"))
            .group_by(StorageRequest.asset_id))).all())
    return {"listings": [serialize_listing(a, owner_view=True, sub=subs.get(a.id), pending=pending.get(a.id, 0))
                         for a in assets]}


@router.post("/api/storage/listings")
async def create_listing(data: ListingInput, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    await _require_provider(user)
    payload = data.model_dump(exclude_unset=True)
    if not payload.get("name"):
        raise HTTPException(status_code=422, detail="Give your space a name")
    a = Asset(owner_id=user.id, name=payload["name"], asset_type=payload.get("asset_type") or "warehouse",
              status="draft", rental_mode="full", photos=[], features=[], allowed_items=[],
              photos_outside=[], photos_inside=[], storage_types=[], facilities=[], vehicle_access=[],
              vetting_status="unvetted")
    _apply(a, payload)
    if payload.get("publish"):
        _publish_or_raise(a)
    db.add(a)
    await db.commit()
    return serialize_listing(a, owner_view=True)


@router.put("/api/storage/listings/{listing_id}")
async def update_listing(listing_id: str, data: ListingInput, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    a = await _my_listing(db, user, listing_id)
    payload = data.model_dump(exclude_unset=True)
    before = {f: getattr(a, f) for f in REVIEWED_FIELDS}
    _apply(a, payload)
    if a.vetting_status in APPROVED_VETTING and any(getattr(a, f) != before[f] for f in REVIEWED_FIELDS):
        a.vetting_status = "pending_review"   # changed photos/details must be re-checked
    publish = payload.get("publish")
    if publish is True or (publish is None and a.status == "available"):
        _publish_or_raise(a)          # a published listing must stay complete
    elif publish is False and a.status == "available":
        a.status = "inactive"         # pause (drafts stay drafts)
    await db.commit()
    sub = await billing.get_subscription(db, a, create=False)
    return serialize_listing(a, owner_view=True, sub=sub)


@router.delete("/api/storage/listings/{listing_id}")
async def archive_listing(listing_id: str, user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    a = await _my_listing(db, user, listing_id)
    a.status = "archived"
    await db.commit()
    return {"id": a.id, "status": "archived"}


@router.get("/api/storage/listings/{listing_id}/subscription")
async def listing_subscription(listing_id: str, user: User = Depends(get_current_user),
                               db: AsyncSession = Depends(get_db)):
    a = await _my_listing(db, user, listing_id)
    sub = await billing.get_subscription(db, a, create=False)
    return billing.state_of(sub, a.asset_type)


@router.post("/api/storage/listings/{listing_id}/subscription/renew")
async def renew_subscription(listing_id: str, user: User = Depends(get_current_user),
                             db: AsyncSession = Depends(get_db)):
    a = await _my_listing(db, user, listing_id)
    charged = await billing.renew(db, a)
    await db.commit()
    sub = await billing.get_subscription(db, a, create=False)
    return {"charged": charged, "subscription": billing.state_of(sub, a.asset_type)}


# ── public browse ──

def _published_query():
    return select(Asset, User).join(User, User.id == Asset.owner_id).where(and_(
        Asset.status == "available",
        Asset.asset_type.in_(billing.STORAGE_TYPES),
        Asset.vetting_status.in_(APPROVED_VETTING),   # approved by a strapQ admin
    ))


@router.get("/api/storage/browse")
async def browse_listings(
    state: Optional[str] = Query(None),
    city: Optional[str] = Query(None),
    asset_type: Optional[str] = Query(None),
    rental_mode: Optional[str] = Query(None),
    min_sqm: Optional[float] = Query(None, ge=0),
    q: Optional[str] = Query(None, max_length=100),
    storage_type: Optional[List[str]] = Query(None, description="dry | cold | climate_controlled | hazmat (any of)"),
    facility: Optional[List[str]] = Query(None, description="facility keys the site must ALL have"),
    vehicle: Optional[str] = Query(None, description="a vehicle type that must be able to reach the site"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = _published_query()
    if state:
        query = query.where(Asset.state.ilike(f"%{state.strip()}%"))
    if city:
        query = query.where(Asset.city.ilike(f"%{city.strip()}%"))
    if asset_type:
        query = query.where(Asset.asset_type == asset_type)
    if rental_mode:
        query = query.where(Asset.rental_mode == rental_mode)
    if min_sqm:
        query = query.where(Asset.floor_area_sqm >= min_sqm)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Asset.name.ilike(like), Asset.description.ilike(like), Asset.city.ilike(like)))
    ordered = query.order_by(Asset.is_trusted.desc(), Asset.created_at.desc())
    json_filters = bool(storage_type or facility or vehicle)
    # JSON-list filters run in Python (portable across SQLite / Postgres); cap the scan
    rows = (await db.execute(ordered.limit(500) if json_filters else ordered.limit(limit).offset(offset))).all()
    zones = {z.strip().lower() for z in (storage_type or []) if z}
    needs = {f.strip().lower() for f in (facility or []) if f}
    vehicle_ok = set()
    if vehicle:
        from services.vehicle_class import compatible_types
        vehicle_ok = set(compatible_types(vehicle.strip().lower()) or [])
    out = []
    for a, u in rows:
        if zones and not zones & set(a.storage_types or []):
            continue
        if needs and not needs <= set(a.facilities or []):
            continue
        if vehicle and not vehicle_ok & set(a.vehicle_access or []):
            continue
        out.append((a, u))
    if json_filters:
        out = out[offset:offset + limit]
    listings = [serialize_listing(a, owner_view=False, owner=u) for a, u in out]
    return {"listings": listings, "count": len(listings)}


@router.get("/api/storage/browse/{listing_id}")
async def browse_listing(listing_id: str, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(_published_query().where(Asset.id == listing_id))).first()
    if not row:
        raise HTTPException(status_code=404, detail="This space is not available")
    a, u = row
    d = serialize_listing(a, owner_view=False, owner=u)
    d["address_hint"] = ("The exact address and the owner's contact are shared once the owner accepts "
                         "your request and you pay the first rent through strapQ.")
    return d


# ── requests ──

class RequestInput(BaseModel):
    goods_description: str = Field(..., min_length=3, max_length=500)
    billing_period: str = Field("monthly", pattern="^(monthly|yearly)$")   # how rent is paid
    space_sqm: Optional[float] = Field(None, gt=0)
    start_date: Optional[date] = None
    duration_months: Optional[int] = Field(None, ge=1, le=60)
    notes: Optional[str] = Field(None, max_length=2000)
    contact_phone: Optional[str] = Field(None, max_length=30)


class DeclineInput(BaseModel):
    reason: Optional[str] = Field(None, max_length=255)


def _party(u: Optional[User]) -> Optional[dict]:
    if not u:
        return None
    return {"id": u.id, "name": u.full_name, "business_name": u.business_name,
            "phone": u.phone, "whatsapp": u.whatsapp_number or u.phone, "email": u.email}


def serialize_request(r: StorageRequest, a: Optional[Asset], *, viewer: str,
                      requester: Optional[User] = None, owner: Optional[User] = None,
                      sub: Optional[StorageSubscription] = None) -> dict:
    status = storage_rent.effective_status(r)
    # Exact address + contacts are shared once the renter has paid (keeps payment on-platform)
    accepted = status in ("active", "expired")
    d = {
        "id": r.id,
        "status": status,
        "billing_period": r.billing_period or "monthly",
        "payment": ({
            **storage_rent.quote(r, 1),
            "paid_until": _iso(r.paid_until),
            "total_rent_paid": r.total_rent_paid or 0,
            "last_paid_at": _iso(r.last_paid_at),
        } if r.rent_per_period else None),
        "goods_description": r.goods_description,
        "space_sqm": r.space_sqm,
        "start_date": r.start_date.isoformat() if r.start_date else None,
        "duration_months": r.duration_months,
        "notes": r.notes,
        "decline_reason": r.decline_reason,
        "charged_amount": r.charged_amount,
        "created_at": _iso(r.created_at),
        "responded_at": _iso(r.responded_at),
        "listing": {
            "id": a.id, "name": a.name, "asset_type": a.asset_type,
            "type_label": billing.TYPE_LABELS.get(a.asset_type, a.asset_type),
            "city": a.city, "state": a.state, "photo": (a.photos or [None])[0],
            "address": a.address if (accepted or viewer == "owner") else None,
        } if a else None,
    }
    if viewer == "owner":
        who = requester
        d["requester"] = {
            "name": who.full_name if who else None,
            "business_name": who.business_name if who else None,
            "verified": bool(who and who.verification_status == "verified"),
        }
        if accepted:
            d["requester"].update(_party(who) or {})
            if r.contact_phone:
                d["requester"]["phone"] = r.contact_phone
        if r.status == "pending" and a is not None and STORAGE_OWNER_SUBSCRIPTION_ENABLED:
            d["billing"] = billing.state_of(sub, a.asset_type)
        if d.get("payment"):
            d["payment"].pop("platform_fee", None)   # owners see the rent they receive
            d["payment"].pop("total", None)
    else:
        d["owner"] = _party(owner) if accepted else (
            {"business_name": (owner.business_name or owner.full_name)} if owner else None)
    return d


async def _notify_email(to: Optional[User], subject: str, body_html: str) -> None:
    if not to or not to.email:
        return
    try:
        from notifications import send_email, email_template_wrapper
        await send_email(to.email, to.full_name or "", subject, email_template_wrapper(subject, body_html))
    except Exception as e:  # best-effort
        logger.warning(f"storage email failed: {e}")


@router.post("/api/storage/listings/{listing_id}/requests")
async def request_space(listing_id: str, data: RequestInput, user: User = Depends(get_current_user),
                        db: AsyncSession = Depends(get_db)):
    row = (await db.execute(_published_query().where(Asset.id == listing_id))).first()
    if not row:
        raise HTTPException(status_code=404, detail="This space is not available")
    a, owner = row
    if a.owner_id == user.id:
        raise HTTPException(status_code=400, detail="You can't request your own space")
    if data.space_sqm and a.floor_area_sqm and data.space_sqm > a.floor_area_sqm:
        raise HTTPException(status_code=422, detail=f"This space is {a.floor_area_sqm:g} m² in total")
    dup = (await db.execute(select(StorageRequest.id).where(and_(
        StorageRequest.asset_id == a.id, StorageRequest.requester_id == user.id,
        StorageRequest.status == "pending")).limit(1))).scalar_one_or_none()
    if dup:
        raise HTTPException(status_code=409, detail="You already have a pending request for this space")

    r = StorageRequest(asset_id=a.id, owner_id=a.owner_id, requester_id=user.id,
                       goods_description=data.goods_description.strip(), space_sqm=data.space_sqm,
                       start_date=data.start_date, duration_months=data.duration_months,
                       notes=(data.notes or None), contact_phone=(data.contact_phone or user.phone),
                       billing_period=data.billing_period, status="pending")
    db.add(r)
    await db.commit()

    who = user.business_name or user.full_name
    try:
        await notify_user(a.owner_id, "New storage request",
                          f"{who} wants space in {a.name}: {r.goods_description[:80]}", "/storage/requests", db)
    except Exception as e:
        logger.warning(f"storage request notify failed: {e}")
    await _notify_email(owner, f"New storage request for {a.name}",
                        f"<p><b>{html.escape(who)}</b> wants space in <b>{html.escape(a.name)}</b>.</p>"
                        f"<p>Goods: {html.escape(r.goods_description)}</p>"
                        f"<p>Open strapQ → Storage requests to accept or decline.</p>")
    return serialize_request(r, a, viewer="requester", owner=owner)


@router.get("/api/storage/requests/sent")
async def sent_requests(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(
        select(StorageRequest, Asset, User)
        .join(Asset, Asset.id == StorageRequest.asset_id)
        .join(User, User.id == StorageRequest.owner_id)
        .where(StorageRequest.requester_id == user.id)
        .order_by(StorageRequest.created_at.desc())
    )).all()
    return {"requests": [serialize_request(r, a, viewer="requester", owner=o) for r, a, o in rows]}


@router.get("/api/storage/requests/received")
async def received_requests(status: Optional[str] = Query(None), user: User = Depends(get_current_user),
                            db: AsyncSession = Depends(get_db)):
    q = (select(StorageRequest, Asset, User)
         .join(Asset, Asset.id == StorageRequest.asset_id)
         .join(User, User.id == StorageRequest.requester_id)
         .where(StorageRequest.owner_id == user.id))
    if status:
        q = q.where(StorageRequest.status == status)
    rows = (await db.execute(q.order_by(StorageRequest.created_at.desc()))).all()
    asset_ids = list({a.id for _, a, _ in rows})
    subs = {}
    if asset_ids:
        subs = {s.asset_id: s for s in (await db.execute(
            select(StorageSubscription).where(StorageSubscription.asset_id.in_(asset_ids)))).scalars().all()}
    return {"requests": [serialize_request(r, a, viewer="owner", requester=u, sub=subs.get(a.id))
                         for r, a, u in rows]}


async def _owned_request(db: AsyncSession, user: User, request_id: str, *, for_update: bool = False):
    q = select(StorageRequest).where(and_(StorageRequest.id == request_id, StorageRequest.owner_id == user.id))
    if for_update:
        q = q.with_for_update()
    r = (await db.execute(q)).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    return r


@router.post("/api/storage/requests/{request_id}/accept")
async def accept_request(request_id: str, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    r = await _owned_request(db, user, request_id, for_update=True)
    if r.status != "pending":
        raise HTTPException(status_code=409, detail=f"This request is already {r.status}")
    a = await db.get(Asset, r.asset_id)
    if not a:
        raise HTTPException(status_code=404, detail="Listing not found")
    try:
        storage_rent.fix_terms_on_accept(r, a)
        charged = await billing.charge_for_acceptance(db, a) if STORAGE_OWNER_SUBSCRIPTION_ENABLED else 0
    except HTTPException:
        await db.rollback()
        raise
    r.status = "accepted"
    r.responded_at = _now()
    r.charged_amount = money(charged)
    await db.commit()

    requester = await db.get(User, r.requester_id)
    try:
        first = storage_rent.quote(r, 1)
        await notify_user(r.requester_id, "Storage request accepted — pay to confirm",
                          f"{user.business_name or user.full_name} accepted your request for {a.name}. "
                          f"Pay ₦{first['total']:,.0f} ({r.billing_period}) from your wallet to confirm and get the address.",
                          "/storage/my-requests", db)
    except Exception as e:
        logger.warning(f"storage accept notify failed: {e}")
    await _notify_email(requester, f"Your storage request for {a.name} was accepted",
                        f"<p>{html.escape(user.business_name or user.full_name)} accepted your request.</p>"
                        f"<p>Pay from your strapQ wallet to confirm the booking — the exact address and the "
                        f"owner's contact are shared as soon as payment is made.</p>")
    sub = await billing.get_subscription(db, a, create=False)
    payload = serialize_request(r, a, viewer="owner", requester=requester)
    payload["charged"] = money(charged)
    payload["subscription"] = billing.state_of(sub, a.asset_type)
    return payload


@router.post("/api/storage/requests/{request_id}/decline")
async def decline_request(request_id: str, body: DeclineInput, user: User = Depends(get_current_user),
                          db: AsyncSession = Depends(get_db)):
    r = await _owned_request(db, user, request_id)
    if r.status != "pending":
        raise HTTPException(status_code=409, detail=f"This request is already {r.status}")
    r.status = "declined"
    r.decline_reason = body.reason
    r.responded_at = _now()
    await db.commit()
    a = await db.get(Asset, r.asset_id)
    try:
        await notify_user(r.requester_id, "Storage request declined",
                          f"Your request for {a.name if a else 'a storage space'} was declined"
                          f"{': ' + body.reason if body.reason else '.'}", "/storage/my-requests", db)
    except Exception as e:
        logger.warning(f"storage decline notify failed: {e}")
    return {"id": r.id, "status": r.status}


@router.post("/api/storage/requests/{request_id}/cancel")
async def cancel_request(request_id: str, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    r = (await db.execute(select(StorageRequest).where(and_(
        StorageRequest.id == request_id, StorageRequest.requester_id == user.id)))).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    if r.status != "pending":
        raise HTTPException(status_code=409, detail=f"This request is already {r.status}")
    r.status = "cancelled"
    r.responded_at = _now()
    await db.commit()
    return {"id": r.id, "status": r.status}


# ── rent payment (renter) ──

class PayInput(BaseModel):
    periods: int = Field(1, ge=1, le=24)


async def _my_rental(db: AsyncSession, user: User, request_id: str, *, for_update: bool = False) -> StorageRequest:
    q = select(StorageRequest).where(and_(StorageRequest.id == request_id, StorageRequest.requester_id == user.id))
    if for_update:
        q = q.with_for_update()
    r = (await db.execute(q)).scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Request not found")
    return r


@router.get("/api/storage/requests/{request_id}/quote")
async def rent_quote(request_id: str, periods: int = Query(1, ge=1, le=24),
                     user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """What you'll pay now: rent for `periods` months/years + strapQ's service fee."""
    r = await _my_rental(db, user, request_id)
    if not r.rent_per_period:
        raise HTTPException(status_code=409, detail="The owner hasn't accepted this request yet")
    return {**storage_rent.quote(r, periods), "wallet_balance": user.wallet_balance or 0,
            "paid_until": _iso(r.paid_until)}


@router.post("/api/storage/requests/{request_id}/pay")
async def pay_rent(request_id: str, body: PayInput, user: User = Depends(get_current_user),
                   db: AsyncSession = Depends(get_db)):
    """Pay rent (+ strapQ fee) from your wallet. First payment confirms the booking and
    shares the address/contacts; later payments renew it."""
    r = await _my_rental(db, user, request_id, for_update=True)
    first_payment = r.status == "accepted"
    try:
        result = await storage_rent.pay(db, r, user, body.periods)
    except HTTPException:
        await db.rollback()
        raise
    await db.commit()

    a = await db.get(Asset, r.asset_id)
    owner = await db.get(User, r.owner_id)
    who = user.business_name or user.full_name
    try:
        await notify_user(r.owner_id, "Storage rent received" if not first_payment else "New storage booking paid",
                          f"{who} paid ₦{result['rent']:,.0f} rent for {a.name if a else 'your space'} "
                          f"(until {r.paid_until:%d %b %Y}).", "/storage/requests", db)
    except Exception as e:
        logger.warning(f"rent notify failed: {e}")
    if first_payment:
        await _notify_email(owner, f"{who} booked {a.name if a else 'your space'}",
                            f"<p><b>{html.escape(who)}</b> paid ₦{result['rent']:,.2f} rent "
                            f"({result['periods']} {result['billing_period']}). It's in your strapQ wallet.</p>"
                            f"<p>Contact: {html.escape(user.phone or r.contact_phone or '')} · {html.escape(user.email or '')}</p>")
    return {"payment": result, "request": serialize_request(r, a, viewer="requester", owner=owner)}
