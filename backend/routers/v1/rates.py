# /app/backend/routers/v1/rates.py
# strapQ Public API v1 — Rate/quote endpoints.
# Wraps internal partner pricing logic.

from typing import Optional, List
from pydantic import BaseModel

from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import (
    LogisticsPartner, PartnerConnection, Asset,
)
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, error

router = APIRouter(prefix="/v1", tags=["Rates"])


# ── Request schemas ──

class DeliveryRateItem(BaseModel):
    quantity: int = 1
    weight_kg: Optional[float] = None
    requires_cold_chain: bool = False


class DeliveryRateRequest(BaseModel):
    pickup_city: str
    pickup_state: Optional[str] = None
    delivery_city: str
    delivery_state: Optional[str] = None
    items: List[DeliveryRateItem] = []
    vehicle_preference: Optional[str] = None


class StorageRateRequest(BaseModel):
    city: str
    state: Optional[str] = None
    storage_category: Optional[str] = None      # agricultural | non_agricultural
    perishable_type: Optional[str] = None        # perishable | non_perishable
    slots_needed: int = 1
    duration_days: int = 1


# ── Endpoints ──

@router.post("/rates/delivery", summary="Get delivery rate quotes")
async def get_delivery_rates(
    data: DeliveryRateRequest,
    auth: V1AuthContext = Depends(require_scopes("rates:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get delivery rate quotes from available carriers in the strapQ network.

    Returns all carriers that cover the requested route, sorted by price.
    Use the `carrier_id` from the response when creating a shipment
    with `routing: "preferred_partner"`.
    """

    # Get connected partners for this user
    connections_result = await db.execute(
        select(PartnerConnection, LogisticsPartner)
        .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
        .where(and_(
            PartnerConnection.business_id == auth.user_id,
            PartnerConnection.status == "approved",
            LogisticsPartner.is_active == True,
        ))
    )
    connections = connections_result.all()

    total_weight = sum((item.weight_kg or 1) * item.quantity for item in data.items)
    total_items = sum(item.quantity for item in data.items) or 1

    quotes = []
    for conn, partner in connections:
        # Check coverage zones
        covers_route = False
        for zone in (partner.coverage_zones or []):
            origin_cities = zone.get("origin_cities") or zone.get("origin") or []
            dest_cities = zone.get("destination_cities") or zone.get("destination") or []
            if data.pickup_city in origin_cities and data.delivery_city in dest_cities:
                covers_route = True
                break

        if not covers_route:
            continue

        # Calculate price based on partner's pricing model
        if partner.pricing_model == "static":
            route_key = f"{data.pickup_city}->{data.delivery_city}"
            price = (partner.static_rates or {}).get(route_key, 2000)
        else:
            base_fee = partner.base_drop_fee or 1000
            per_item = (partner.price_per_slot or 50) * total_items
            price = base_fee + per_item

        quotes.append({
            "carrier_id": partner.id,
            "carrier_name": partner.business_name,
            "price": price,
            "currency": "NGN",
            "pricing_model": partner.pricing_model,
            "rating": partner.rating or 0,
            "completed_jobs": partner.completed_jobs or 0,
        })

    # Sort by price
    quotes.sort(key=lambda x: x["price"])

    if not quotes:
        return success({
            "quotes": [],
            "recommended": None,
            "message": "No carriers currently cover this route. Connect with logistics partners in the strapQ marketplace.",
        })

    return success({
        "route": {
            "pickup": {"city": data.pickup_city, "state": data.pickup_state},
            "delivery": {"city": data.delivery_city, "state": data.delivery_state},
        },
        "items_count": total_items,
        "total_weight_kg": round(total_weight, 2),
        "quotes": quotes,
        "recommended": quotes[0]["carrier_id"] if quotes else None,
    })


@router.post("/rates/storage", summary="Get storage rate quotes")
async def get_storage_rates(
    data: StorageRateRequest,
    auth: V1AuthContext = Depends(require_scopes("rates:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get storage facility pricing and availability.

    Returns available warehouses/cold stores in the requested area
    with their per-slot and per-day pricing.
    """

    STORAGE_TYPES = {"warehouse", "dark_store", "cold_storage", "fulfillment_centre", "mini_storage"}

    query = select(Asset).where(and_(
        Asset.status == "available",
        Asset.asset_type.in_(STORAGE_TYPES),
        Asset.vetting_status.in_(["virtually_vetted", "inspected"]),
        Asset.available_slots >= data.slots_needed,
    ))

    if data.city:
        query = query.where(Asset.city.ilike(f"%{data.city}%"))
    if data.state:
        query = query.where(Asset.state.ilike(f"%{data.state}%"))
    if data.storage_category:
        query = query.where(Asset.storage_category == data.storage_category)
    if data.perishable_type:
        query = query.where(Asset.perishable_type == data.perishable_type)

    result = await db.execute(query.order_by(Asset.price_per_slot.asc()))
    assets = result.scalars().all()

    quotes = []
    for a in assets:
        per_slot = a.price_per_slot or 0
        per_day = a.price_per_day or 0
        estimated_total = (per_slot * data.slots_needed * data.duration_days) or (per_day * data.duration_days)

        quotes.append({
            "facility_id": a.id,
            "facility_name": a.name,
            "type": a.asset_type,
            "city": a.city,
            "state": a.state,
            "address": a.address,
            "available_slots": a.available_slots,
            "total_slots": a.total_slots,
            "price_per_slot": per_slot,
            "price_per_day": per_day,
            "estimated_total": round(estimated_total, 2),
            "currency": "NGN",
            "storage_category": a.storage_category,
            "perishable_type": a.perishable_type,
            "features": a.features or [],
            "vetting_score": a.vetting_score,
            "temperature": a.temperature,
        })

    return success({
        "location": {"city": data.city, "state": data.state},
        "slots_needed": data.slots_needed,
        "duration_days": data.duration_days,
        "quotes": quotes,
        "total_facilities": len(quotes),
    })
