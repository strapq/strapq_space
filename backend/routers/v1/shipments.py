# /app/backend/routers/v1/shipments.py
# strapQ Public API v1 — Shipment endpoints.
#
# Every create goes through services.shipment_service.create_shipment (same
# pricing, geocoding, vehicle rules and driver dispatch as the web dashboard).
#
#   POST /v1/shipments                     one shipment (single vendor, or one marketplace vendor)
#   POST /v1/shipments/batch               multi-vendor cart: one shipment per vendor, same drop-off
#   GET  /v1/shipments                     list (filter by status, type, external_order_id, store_id)
#   GET  /v1/shipments/{id}                details (+ assigned driver)
#   GET  /v1/shipments/{id}/candidates     drivers who could take it right now (no offer sent)
#   POST /v1/shipments/{id}/dispatch       (re)start finding drivers
#   POST /v1/shipments/{id}/cancel
#   GET  /v1/shipments/{id}/timeline

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query, Header
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User, Order
from schemas import OrderCreate, LocationModel, ItemModel
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, error, paginated_list
from services.v1.idempotency import check_idempotency, save_idempotency
from services.v1.webhook_dispatcher import fire_shipment_event
from services.shipment_service import create_shipment as create_shipment_service, get_store, DELIVERY_TYPES
from services.matching import fill_offers, search_drivers, public_driver_view, OFFER_TARGET
from services.geo_city import match_city_keys
from services.vehicle_class import compatible_types_for, order_vehicle_types
from schemas_v1.shipments import CreateShipmentRequest, CreateShipmentBatchRequest

router = APIRouter(prefix="/v1", tags=["Shipments"])

_ERROR_CODES = {400: "BAD_REQUEST", 403: "FEATURE_DISABLED", 404: "NOT_FOUND", 409: "CONFLICT", 422: "VALIDATION_ERROR"}


# ── Helpers ──

def _v1_error(e: HTTPException) -> HTTPException:
    """Re-shape a service HTTPException into the v1 error envelope."""
    detail = e.detail
    if isinstance(detail, dict) and detail.get("code") == "feature_disabled":
        return HTTPException(status_code=e.status_code, detail=error("FEATURE_DISABLED", detail.get("message", "Not available yet")))
    if isinstance(detail, dict) and "error" in detail:
        return e
    if isinstance(detail, dict) and detail.get("code"):
        # e.g. {"code": "verification_required", "message": ...} → VERIFICATION_REQUIRED
        extra = {k: v for k, v in detail.items() if k not in ("code", "message")}
        return HTTPException(status_code=e.status_code, detail=error(
            str(detail["code"]).upper(), str(detail.get("message") or detail["code"]), details=extra or None))
    return HTTPException(status_code=e.status_code, detail=error(_ERROR_CODES.get(e.status_code, "ERROR"), str(detail)))


def _loc(loc) -> Optional[LocationModel]:
    if loc is None:
        return None
    return LocationModel(address=loc.address, city=loc.city, state=loc.state, lat=loc.lat, lng=loc.lng)


def _items(items) -> list[ItemModel]:
    return [ItemModel(name=i.name, quantity=i.quantity, unit=i.unit, weight_kg=i.weight_kg,
                      image_url=getattr(i, "image_url", None)) for i in items or []]


def _order_create(*, type_, pickup, delivery, items, urgency, preferred_date=None, recipient=None,
                  vehicle_type=None, vehicle_size=None, min_seats=None, offered_price=None,
                  notes=None, dispatch=True, partner_id=None, storage=None, vehicle_types=None) -> OrderCreate:
    contact_name = getattr(delivery, "contact_name", None) if delivery else None
    contact_phone = getattr(delivery, "contact_phone", None) if delivery else None
    storage = storage or {}
    return OrderCreate(
        order_type=type_,
        items=_items(items),
        pickup_location=_loc(pickup),
        delivery_location=_loc(delivery),
        is_instant=(urgency == "instant"),
        preferred_date=preferred_date,
        notes=notes,
        vehicle_type=vehicle_type,
        vehicle_types=vehicle_types,
        vehicle_size=vehicle_size,
        min_seats=min_seats,
        offered_price=offered_price,
        recipient_name=(recipient.name if recipient and recipient.name else contact_name),
        recipient_phone=(recipient.phone if recipient and recipient.phone else contact_phone),
        recipient_email=(recipient.email if recipient else None),
        logistics_partner_id=partner_id,
        pricing_mode="logistics_company" if partner_id else "name_price",
        auto_dispatch=dispatch,
        **storage,
    )


def _order_to_shipment(order: Order, offered_to: Optional[int] = None) -> dict:
    """Transform an internal Order into a public Shipment response."""
    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "type": order.order_type,
        "external_order_id": order.external_order_id,
        "store_id": order.store_id,
        "pickup": {
            "address": order.pickup_address,
            "city": order.pickup_city,
            "state": order.pickup_state,
            "lat": order.pickup_lat,
            "lng": order.pickup_lng,
        },
        "delivery": {
            "address": order.delivery_address,
            "city": order.delivery_city,
            "state": order.delivery_state,
            "lat": order.delivery_lat,
            "lng": order.delivery_lng,
        } if (order.delivery_city or order.delivery_address) else None,
        "recipient": {
            "name": order.off_platform_recipient_name,
            "phone": order.off_platform_recipient_phone,
            "email": order.recipient_email,
        },
        "items": order.items or [],
        "vehicle": {
            "type": order.vehicle_type,
            "types": order_vehicle_types(order) or [],   # [] = any vehicle
            "min_size": order.vehicle_size,
            "min_seats": order.min_seats,
        },
        "pricing": {
            "delivery_fee": order.delivery_fee or 0,
            "total_price": order.total_price or 0,
            "currency": "NGN",
            "cost_bearer": order.payment_bearer or "sender",
        },
        "dispatch": {
            "auto_dispatch": bool(order.auto_dispatch),
            "offered_to": offered_to,
            "accepted_at": order.job_accepted_at.isoformat() if order.job_accepted_at else None,
        },
        "assigned_carrier": order.assigned_partner_id,
        "assigned_driver": None,  # Populated on GET /v1/shipments/{id}
        "tracking_url": f"/track/{order.tracking_code}",
        "notes": order.notes,
        "preferred_date": order.preferred_date,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if getattr(order, "updated_at", None) else None,
        "metadata": order.meta,
    }


async def _seed_timeline(db: AsyncSession, order: Order, note: str) -> None:
    events = list(order.timeline_events or [])
    events.insert(0, {
        "status": "pending",
        "timestamp": (order.created_at or datetime.now(timezone.utc)).isoformat(),
        "actor": "api_v1",
        "note": note,
    })
    order.timeline_events = events
    await db.commit()


async def _owned_shipment(db: AsyncSession, auth: V1AuthContext, shipment_id: str) -> Order:
    order = (await db.execute(
        select(Order).where(and_(Order.id == shipment_id, Order.merchant_id == auth.user_id))
    )).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Shipment not found"))
    return order


async def _create_one(db, user, auth, *, oc: OrderCreate, store_id, store_external_id,
                      external_order_id, metadata, dispatch) -> tuple[Order, Optional[int]]:
    try:
        store = await get_store(db, user.id, store_id, store_external_id)
        order, result = await create_shipment_service(
            db, user, oc, source="api", dispatch=dispatch, store=store,
            external_order_id=external_order_id, meta=metadata,
        )
    except HTTPException as e:
        raise _v1_error(e)
    await _seed_timeline(db, order, "Shipment created via API")
    offered = len(result["new"]) if result else None
    await fire_shipment_event(db, user_id=auth.user_id, event="shipment.created", order=order)
    if offered:
        await fire_shipment_event(db, user_id=auth.user_id, event="shipment.dispatched", order=order,
                                  extra={"offered_to": offered})
    return order, offered


# ── Endpoints ──

@router.post("/shipments", summary="Create a shipment")
async def create_shipment(
    data: CreateShipmentRequest,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    """
    Create a shipment and (by default) start finding drivers immediately.

    - Single vendor: send `pickup` (address + city; lat/lng optional — we geocode).
    - Marketplace vendor: send `store_external_id` (or `store_id`) instead of `pickup`.
    - `vehicle_type` / `vehicle_types` restrict drivers, e.g. ["tricycle", "motorcycle"]:
      riders with ANY of them qualify. Drivers are searched 100 m → 500 m → 1 km → 5 km from pickup.
    - `offered_price` is the delivery fee offered to drivers (min ₦500).
    - `metadata` is echoed back in responses and webhook payloads.
    """
    cached = await check_idempotency(db, auth.api_key_id, x_idempotency_key)
    if cached:
        return cached

    user = await db.get(User, auth.user_id)
    from config import PROVIDERS_ENABLED
    partner_id = data.preferred_partner_id if (PROVIDERS_ENABLED and data.routing == "preferred_partner") else None
    oc = _order_create(
        type_=data.type, pickup=data.pickup, delivery=data.delivery, items=data.items,
        urgency=data.urgency, preferred_date=data.preferred_date, recipient=data.recipient,
        vehicle_type=data.vehicle_type or data.vehicle_preference, vehicle_types=data.vehicle_types,
        vehicle_size=data.vehicle_size,
        min_seats=data.min_seats, offered_price=data.offered_price, notes=data.notes,
        dispatch=data.dispatch, partner_id=partner_id,
        storage=dict(storage_duration_days=data.storage_duration_days, slots_needed=data.slots_needed,
                     storage_category=data.storage_category, perishable_type=data.perishable_type),
    )
    order, offered = await _create_one(
        db, user, auth, oc=oc, store_id=data.store_id, store_external_id=data.store_external_id,
        external_order_id=data.external_order_id, metadata=data.metadata,
        dispatch=data.dispatch and data.type in DELIVERY_TYPES,
    )

    response = success(_order_to_shipment(order, offered_to=offered))
    await save_idempotency(db, auth.api_key_id, x_idempotency_key, response)
    return response


@router.post("/shipments/batch", summary="Create a multi-vendor order (one shipment per vendor)")
async def create_shipment_batch(
    data: CreateShipmentBatchRequest,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    """
    For marketplaces (Jumia / Konga style): one customer order containing items
    from several vendors. Each entry in `shipments` is picked up from its own
    store and delivered to the same `delivery` address / `recipient`.
    All entries share `external_order_id`.
    """
    cached = await check_idempotency(db, auth.api_key_id, x_idempotency_key)
    if cached:
        return cached

    user = await db.get(User, auth.user_id)
    # Validate every store up front so a bad vendor id doesn't leave a half-created batch
    for part in data.shipments:
        try:
            await get_store(db, user.id, part.store_id, part.store_external_id)
        except HTTPException as e:
            raise _v1_error(e)

    created = []
    for part in data.shipments:
        oc = _order_create(
            type_="delivery", pickup=part.pickup, delivery=data.delivery, items=part.items,
            urgency=data.urgency, recipient=data.recipient, vehicle_type=part.vehicle_type,
            vehicle_types=part.vehicle_types,
            offered_price=part.offered_price, notes=part.notes, dispatch=data.dispatch,
        )
        meta = {**(data.metadata or {}), **(part.metadata or {})} or None
        order, offered = await _create_one(
            db, user, auth, oc=oc, store_id=part.store_id, store_external_id=part.store_external_id,
            external_order_id=data.external_order_id, metadata=meta, dispatch=data.dispatch,
        )
        created.append(_order_to_shipment(order, offered_to=offered))

    response = success({
        "external_order_id": data.external_order_id,
        "count": len(created),
        "shipments": created,
    })
    await save_idempotency(db, auth.api_key_id, x_idempotency_key, response)
    return response


@router.get("/shipments", summary="List shipments")
async def list_shipments(
    auth: V1AuthContext = Depends(require_scopes("shipments:read")),
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, description="Filter by status"),
    type: Optional[str] = Query(None, description="Filter by order type"),
    external_order_id: Optional[str] = Query(None, description="Your order reference"),
    store_id: Optional[str] = Query(None, description="strapQ store id"),
):
    """List shipments for your account, with pagination and filters."""

    base_query = select(Order).where(Order.merchant_id == auth.user_id)

    if status:
        base_query = base_query.where(Order.status == status)
    if type:
        base_query = base_query.where(Order.order_type == type)
    if external_order_id:
        base_query = base_query.where(Order.external_order_id == external_order_id)
    if store_id:
        base_query = base_query.where(Order.store_id == store_id)

    total = (await db.execute(select(func.count()).select_from(base_query.subquery()))).scalar() or 0

    result = await db.execute(
        base_query
        .order_by(Order.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    orders = result.scalars().all()

    items = [{
        "id": o.id,
        "tracking_code": o.tracking_code,
        "status": o.status,
        "type": o.order_type,
        "external_order_id": o.external_order_id,
        "store_id": o.store_id,
        "pickup_city": o.pickup_city,
        "delivery_city": o.delivery_city,
        "delivery_fee": o.delivery_fee or 0,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    } for o in orders]

    return paginated_list(items, total, page, per_page)


@router.get("/shipments/{shipment_id}", summary="Get shipment details")
async def get_shipment(
    shipment_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:read")),
    db: AsyncSession = Depends(get_db),
):
    """Get full details for a single shipment."""
    order = await _owned_shipment(db, auth, shipment_id)
    shipment = _order_to_shipment(order)

    if order.assigned_driver_id:
        driver = await db.get(User, order.assigned_driver_id)
        if driver:
            vehicle_desc = " ".join(filter(None, [
                driver.vehicle_make, driver.vehicle_model_name,
                f"({driver.vehicle_color})" if driver.vehicle_color else None,
            ]))
            shipment["assigned_driver"] = {
                "name": driver.full_name,
                "phone": driver.phone,
                "vehicle": vehicle_desc or None,
                "vehicle_type": driver.vehicle_type,
                "plate": driver.vehicle_plate,
                "rating": driver.rating,
            }

    return success(shipment)


@router.get("/shipments/{shipment_id}/candidates", summary="Drivers available for this shipment")
async def get_shipment_candidates(
    shipment_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:read")),
    db: AsyncSession = Depends(get_db),
):
    """Top drivers near the pickup who match the vehicle requirement. Read-only: no offer is sent."""
    order = await _owned_shipment(db, auth, shipment_id)
    if order.pickup_lat is None or order.pickup_lng is None:
        raise HTTPException(status_code=422, detail=error("VALIDATION_ERROR", "Shipment has no pickup coordinates"))
    _, city = await match_city_keys(order.pickup_lat, order.pickup_lng, order.pickup_city)
    search = await search_drivers(
        pickup_lat=order.pickup_lat, pickup_lng=order.pickup_lng,
        order_type=order.order_type or "delivery",
        is_instant=order.is_instant if order.is_instant is not None else True,
        limit=OFFER_TARGET, db=db,
        vehicle_types=compatible_types_for(order_vehicle_types(order)),
        min_vehicle_size=order.vehicle_size, min_seats=order.min_seats,
    )
    drivers = search["drivers"]
    return success({"city": city, "count": len(drivers), "search_radius_km": search["radius_km"],
                    "searched_radii_km": search["searched_km"],
                    "drivers": [public_driver_view(d) for d in drivers]})


@router.post("/shipments/{shipment_id}/dispatch", summary="Find drivers for a shipment")
async def dispatch_shipment(
    shipment_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
):
    """Offer the shipment to the best available drivers now and keep searching until one accepts."""
    order = await _owned_shipment(db, auth, shipment_id)
    if order.order_type not in DELIVERY_TYPES:
        raise HTTPException(status_code=422, detail=error("VALIDATION_ERROR", "Only delivery shipments can be dispatched"))
    if order.job_accepted_at:
        raise HTTPException(status_code=409, detail=error("ALREADY_ASSIGNED", "A driver has already accepted this shipment"))
    if order.status in ("cancelled", "delivered", "completed"):
        raise HTTPException(status_code=409, detail=error("CONFLICT", f"Shipment is {order.status}"))

    order.auto_dispatch = True
    await db.commit()
    result = await fill_offers(order, db)
    offered = len(result["new"])
    if offered:
        await fire_shipment_event(db, user_id=auth.user_id, event="shipment.dispatched", order=order,
                                  extra={"offered_to": offered})
    return success({
        "id": order.id,
        "status": order.status,
        "offered_to": offered,
        "live_offers": result["active_count"],
        "message": (f"Offered to {offered} driver(s)" if offered
                    else "No new drivers available right now — we'll keep searching automatically."),
    })


@router.post("/shipments/{shipment_id}/cancel", summary="Cancel a shipment")
async def cancel_shipment(
    shipment_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a shipment. Only possible before it's in transit."""
    order = await _owned_shipment(db, auth, shipment_id)

    from services.order_state import can_transition, CANCELLED
    if not can_transition(order.status, CANCELLED):
        raise HTTPException(
            status_code=409,
            detail=error("SHIPMENT_NOT_CANCELLABLE", f"Cannot cancel a shipment with status '{order.status}'"),
        )

    from sqlalchemy import update
    from models import OrderOffer
    now = datetime.now(timezone.utc)
    order.status = "cancelled"
    events = list(order.timeline_events or [])
    events.append({"status": "cancelled", "timestamp": now.isoformat(), "actor": "api_v1", "note": "Cancelled via API"})
    order.timeline_events = events
    if order.commission_deducted and not order.pickup_verified:
        from services.commission import refund_commission
        await refund_commission(order, db, reason="shipment cancelled via API before pickup")
    # Withdraw live driver offers
    await db.execute(
        update(OrderOffer)
        .where(and_(OrderOffer.order_id == order.id, OrderOffer.status == "offered"))
        .values(status="superseded", reason="order_cancelled", responded_at=now)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    await db.refresh(order)

    await fire_shipment_event(db, user_id=auth.user_id, event="shipment.cancelled", order=order)

    return success({"id": order.id, "status": "cancelled", "tracking_code": order.tracking_code})


@router.get("/shipments/{shipment_id}/timeline", summary="Get shipment timeline")
async def get_shipment_timeline(
    shipment_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:read")),
    db: AsyncSession = Depends(get_db),
):
    """Get the full status history / timeline for a shipment."""
    order = await _owned_shipment(db, auth, shipment_id)
    return success({
        "shipment_id": order.id,
        "tracking_code": order.tracking_code,
        "current_status": order.status,
        "timeline": order.timeline_events or [],
    })
