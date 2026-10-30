# /app/backend/routers/v1/shipments.py
# strapQ Public API v1 — Shipment endpoints.
# Wraps internal Order model + matching + commission services.

import uuid
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query, Header
from sqlalchemy import select, update, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import (
    User, Order, OrderLocation, LogisticsPartner, PartnerConnection,
    WalletTransaction, EcommerceOrder,
)
from dependencies import generate_tracking_code, notify_user
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, error, paginated_list
from services.v1.idempotency import check_idempotency, save_idempotency
from services.v1.webhook_dispatcher import fire_shipment_event
from schemas_v1.shipments import CreateShipmentRequest

router = APIRouter(prefix="/v1", tags=["Shipments"])


# ── Helpers ──

def _order_to_shipment(order: Order, metadata: dict = None) -> dict:
    """Transform an internal Order into a public Shipment response."""
    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "type": order.order_type,
        "pickup": {
            "address": order.pickup_address,
            "city": order.pickup_city,
            "state": order.pickup_state,
            "lat": order.pickup_lat,
            "lng": order.pickup_lng,
        } if order.pickup_city else None,
        "delivery": {
            "address": order.delivery_address,
            "city": order.delivery_city,
            "state": order.delivery_state,
            "lat": order.delivery_lat,
            "lng": order.delivery_lng,
        } if order.delivery_city else None,
        "items": order.items or [],
        "pricing": {
            "delivery_fee": order.delivery_fee or 0,
            "total_price": order.total_price or 0,
            "currency": "NGN",
            "cost_bearer": order.payment_bearer or "customer",
        },
        "assigned_carrier": order.assigned_partner_id,
        "assigned_driver": None,  # Populated separately if needed
        "notes": order.notes,
        "preferred_date": order.preferred_date,
        "created_at": order.created_at.isoformat() if order.created_at else None,
        "updated_at": order.updated_at.isoformat() if order.updated_at else None,
        "metadata": metadata,
    }


# ── Endpoints ──

@router.post("/shipments", summary="Create a shipment")
async def create_shipment(
    data: CreateShipmentRequest,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
    x_idempotency_key: Optional[str] = Header(None, alias="X-Idempotency-Key"),
):
    """
    Create a new shipment through the strapQ logistics infrastructure.

    Supports delivery, storage, and bundled order types.
    The `metadata` field is pass-through — it will be returned in responses
    and included in webhook payloads so you can correlate with your system.
    """

    # Check idempotency — return cached response if this key was used before
    cached = await check_idempotency(db, auth.api_key_id, x_idempotency_key)
    if cached:
        return cached

    tracking_code = generate_tracking_code()

    order = Order(
        merchant_id=auth.user_id,
        order_type=data.type,
        tracking_code=tracking_code,
        items=[item.model_dump() for item in data.items],
        # Pickup
        pickup_address=data.pickup.address,
        pickup_city=data.pickup.city,
        pickup_state=data.pickup.state,
        pickup_lat=data.pickup.lat,
        pickup_lng=data.pickup.lng,
        # Delivery
        delivery_address=data.delivery.address if data.delivery else None,
        delivery_city=data.delivery.city if data.delivery else None,
        delivery_state=data.delivery.state if data.delivery else None,
        delivery_lat=data.delivery.lat if data.delivery else None,
        delivery_lng=data.delivery.lng if data.delivery else None,
        # Pricing & routing
        is_instant=(data.urgency == "instant"),
        preferred_date=data.preferred_date,
        notes=data.notes,
        # Storage fields
        storage_duration_days=data.storage_duration_days,
        slots_booked=data.slots_needed,
        # Timeline seed
        timeline_events=[{
            "status": "pending",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": "api_v1",
            "note": "Shipment created via API",
        }],
    )

    db.add(order)
    await db.flush()

    # ── Auto-match to carrier if possible ──
    if data.type == "delivery" and data.routing and data.pickup.city and data.delivery and data.delivery.city:
        # Find connected partners
        connections_result = await db.execute(
            select(PartnerConnection, LogisticsPartner)
            .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
            .where(and_(
                PartnerConnection.business_id == auth.user_id,
                PartnerConnection.status == "approved",
                LogisticsPartner.is_active == True,
            ))
            .order_by(PartnerConnection.priority_order)
        )
        connections = connections_result.all()

        best_partner = None
        best_price = None

        for conn, partner in connections:
            # Check coverage
            for zone in (partner.coverage_zones or []):
                origin_match = data.pickup.city in (zone.get("origin_cities") or zone.get("origin") or [])
                dest_match = data.delivery.city in (zone.get("destination_cities") or zone.get("destination") or [])
                if origin_match and dest_match:
                    # Calculate price
                    if partner.pricing_model == "static":
                        route_key = f"{data.pickup.city}->{data.delivery.city}"
                        price = (partner.static_rates or {}).get(route_key, 2000)
                    else:
                        price = (partner.base_drop_fee or 1000) + (partner.price_per_km or 100) * 10
                    
                    if best_price is None or price < best_price:
                        best_partner = partner
                        best_price = price
                    break

        if best_partner:
            order.assigned_partner_id = best_partner.id
            order.delivery_fee = best_price
            order.total_price = best_price
            order.status = "matched"
            order.timeline_events = order.timeline_events + [{
                "status": "matched",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "actor": "api_v1",
                "note": f"Auto-matched to {best_partner.business_name}",
            }]

    await db.commit()
    await db.refresh(order)

    shipment = _order_to_shipment(order, metadata=data.metadata)
    response = success(shipment)

    # Cache idempotency key
    await save_idempotency(db, auth.api_key_id, x_idempotency_key, response)

    # Fire webhook event
    event_name = "shipment.matched" if order.status == "matched" else "shipment.created"
    await fire_shipment_event(db, user_id=auth.user_id, event=event_name, order=order)

    return response


@router.get("/shipments", summary="List shipments")
async def list_shipments(
    auth: V1AuthContext = Depends(require_scopes("shipments:read")),
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None, description="Filter by status"),
    type: Optional[str] = Query(None, description="Filter by order type"),
):
    """List shipments for your account, with pagination and filters."""

    base_query = select(Order).where(Order.merchant_id == auth.user_id)

    if status:
        base_query = base_query.where(Order.status == status)
    if type:
        base_query = base_query.where(Order.order_type == type)

    # Count total
    count_query = select(func.count()).select_from(base_query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    # Fetch page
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

    result = await db.execute(
        select(Order).where(and_(
            Order.id == shipment_id,
            Order.merchant_id == auth.user_id,
        ))
    )
    order = result.scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Shipment not found"))

    shipment = _order_to_shipment(order)

    # Add driver info if assigned
    if order.assigned_driver_id:
        driver_result = await db.execute(
            select(User).where(User.id == order.assigned_driver_id)
        )
        driver = driver_result.scalar_one_or_none()
        if driver:
            vehicle_desc = " ".join(filter(None, [
                driver.vehicle_make, driver.vehicle_model_name,
                f"({driver.vehicle_color})" if driver.vehicle_color else None,
            ]))
            shipment["assigned_driver"] = {
                "name": driver.full_name,
                "phone": driver.phone,
                "vehicle": vehicle_desc or None,
                "rating": driver.rating,
            }

    return success(shipment)


@router.post("/shipments/{shipment_id}/cancel", summary="Cancel a shipment")
async def cancel_shipment(
    shipment_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
):
    """Cancel a shipment. Only possible before it's in transit."""

    result = await db.execute(
        select(Order).where(and_(
            Order.id == shipment_id,
            Order.merchant_id == auth.user_id,
        ))
    )
    order = result.scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Shipment not found"))

    from services.order_state import can_transition, CANCELLED
    if not can_transition(order.status, CANCELLED):
        raise HTTPException(
            status_code=409,
            detail=error(
                "SHIPMENT_NOT_CANCELLABLE",
                f"Cannot cancel a shipment with status '{order.status}'",
            ),
        )

    order.status = "cancelled"
    events = list(order.timeline_events or [])
    events.append({
        "status": "cancelled",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor": "api_v1",
        "note": "Cancelled via API",
    })
    order.timeline_events = events

    await db.commit()
    await db.refresh(order)

    # Fire webhook event
    await fire_shipment_event(db, user_id=auth.user_id, event="shipment.cancelled", order=order)

    return success({"id": order.id, "status": "cancelled", "tracking_code": order.tracking_code})


@router.get("/shipments/{shipment_id}/timeline", summary="Get shipment timeline")
async def get_shipment_timeline(
    shipment_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:read")),
    db: AsyncSession = Depends(get_db),
):
    """Get the full status history / timeline for a shipment."""

    result = await db.execute(
        select(Order).where(and_(
            Order.id == shipment_id,
            Order.merchant_id == auth.user_id,
        ))
    )
    order = result.scalar_one_or_none()

    if not order:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Shipment not found"))

    return success({
        "shipment_id": order.id,
        "tracking_code": order.tracking_code,
        "current_status": order.status,
        "timeline": order.timeline_events or [],
    })
