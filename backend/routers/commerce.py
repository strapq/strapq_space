# /app/backend/routers/commerce.py
# Dashboard (JWT) endpoints for ecommerce merchants — same services as the /v1 API.
#
#   GET/POST          /api/stores               pickup locations / vendors
#   PATCH/DELETE      /api/stores/{id}
#   POST              /api/orders/bulk          paste / CSV rows → preview (dry_run) or create + find drivers

from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, EmailStr
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User
from dependencies import get_current_user, Actor, as_actor, require_permission
from schemas import OrderCreate, LocationModel, ItemModel
from services import stores as store_service
from services.shipment_service import (
    create_shipment, resolve_delivery_locations, calculate_delivery_price,
    normalize_vehicle_type, get_store, _apply_store_pickup,
)
from schemas_v1.shipments import StoreInput, StoreUpdate

router = APIRouter(tags=["Commerce"])

MAX_BULK_ROWS = 50


# ── Stores ──

@router.get("/api/stores")
async def list_my_stores(
    include_inactive: bool = False,
    actor: Actor = Depends(require_permission("stores:manage")),
    db: AsyncSession = Depends(get_db),
):
    user = as_actor(actor).owner
    stores = await store_service.list_stores(db, user.id, include_inactive)
    return {"stores": [store_service.serialize_store(s) for s in stores]}


@router.post("/api/stores")
async def create_my_store(
    data: StoreInput,
    actor: Actor = Depends(require_permission("stores:manage")),
    db: AsyncSession = Depends(get_db),
):
    user = as_actor(actor).owner
    store = await store_service.create_store(db, user.id, data.model_dump())
    return store_service.serialize_store(store)


@router.patch("/api/stores/{store_id}")
async def update_my_store(
    store_id: str,
    data: StoreUpdate,
    actor: Actor = Depends(require_permission("stores:manage")),
    db: AsyncSession = Depends(get_db),
):
    user = as_actor(actor).owner
    store = await store_service.get_owned_store(db, user.id, store_id)
    store = await store_service.update_store(db, store, data.model_dump(exclude_unset=True))
    return store_service.serialize_store(store)


@router.delete("/api/stores/{store_id}")
async def deactivate_my_store(
    store_id: str,
    actor: Actor = Depends(require_permission("stores:manage")),
    db: AsyncSession = Depends(get_db),
):
    user = as_actor(actor).owner
    store = await store_service.get_owned_store(db, user.id, store_id)
    await store_service.update_store(db, store, {"status": "inactive", "is_default": False})
    return {"id": store.id, "status": "inactive"}


# ── Bulk dispatch ──

class BulkOrderRow(BaseModel):
    """One delivery. Pickup comes from `store_id`, the pickup_* fields, or your default store."""
    store_id: Optional[str] = None
    pickup_address: Optional[str] = Field(None, max_length=500)
    pickup_city: Optional[str] = Field(None, max_length=100)
    pickup_state: Optional[str] = Field(None, max_length=100)
    delivery_address: Optional[str] = Field(None, max_length=500)
    delivery_city: Optional[str] = Field(None, max_length=100)
    delivery_state: Optional[str] = Field(None, max_length=100)
    recipient_name: Optional[str] = Field(None, max_length=255)
    recipient_phone: Optional[str] = Field(None, max_length=30)
    recipient_email: Optional[EmailStr] = None
    items: Optional[str] = Field("Package", max_length=500, description='e.g. "2 x Shoes, 1 x Bag"')
    offered_price: Optional[float] = Field(None, ge=0)
    vehicle_type: Optional[str] = None
    external_order_id: Optional[str] = Field(None, max_length=100)
    notes: Optional[str] = Field(None, max_length=1000)


class BulkOrderRequest(BaseModel):
    rows: List[BulkOrderRow] = Field(..., min_length=1, max_length=MAX_BULK_ROWS)
    dry_run: bool = True
    dispatch: bool = True


def _parse_items(text: Optional[str]) -> list[ItemModel]:
    """'2 x Shoes, Bag' → [Shoes ×2, Bag ×1]."""
    items = []
    for part in (text or "Package").split(","):
        part = part.strip()
        if not part:
            continue
        qty, name = 1, part
        for sep in (" x ", "x ", " X ", "*"):
            head, _, tail = part.partition(sep)
            if tail and head.strip().isdigit():
                qty, name = int(head.strip()), tail.strip()
                break
        items.append(ItemModel(name=name[:200], quantity=max(1, qty)))
    return items or [ItemModel(name="Package", quantity=1)]


def _row_to_order(row: BulkOrderRow, dispatch: bool) -> OrderCreate:
    pickup = None
    if row.pickup_address or row.pickup_city:
        pickup = LocationModel(address=row.pickup_address, city=row.pickup_city, state=row.pickup_state)
    return OrderCreate(
        order_type="delivery",
        items=_parse_items(row.items),
        pickup_location=pickup,
        delivery_location=LocationModel(address=row.delivery_address, city=row.delivery_city, state=row.delivery_state),
        recipient_name=row.recipient_name,
        recipient_phone=row.recipient_phone,
        recipient_email=row.recipient_email,
        offered_price=row.offered_price,
        vehicle_type=row.vehicle_type,
        notes=row.notes,
        auto_dispatch=dispatch,
    )


@router.post("/api/orders/bulk")
async def bulk_orders(
    body: BulkOrderRequest,
    actor: Actor = Depends(require_permission("orders:create")),
    db: AsyncSession = Depends(get_db),
):
    """
    Create many deliveries at once (paste from a spreadsheet or upload CSV).

    dry_run=true  → validate + geocode + price every row, create nothing.
    dry_run=false → create each valid row and (dispatch=true) find drivers.
    Rows are independent: one bad row never blocks the others.
    """
    actor = as_actor(actor)
    user = actor.owner  # orders/stores belong to the business the actor works for
    fallback_store = await store_service.default_store(db, user.id)
    results = []
    for index, row in enumerate(body.rows):
        entry = {"row": index + 1, "external_order_id": row.external_order_id}
        try:
            if not (row.delivery_address or row.delivery_city):
                raise HTTPException(status_code=422, detail="Delivery address or city is required")
            if not (row.recipient_phone or row.recipient_email):
                raise HTTPException(status_code=422, detail="Recipient phone or email is required")
            oc = _row_to_order(row, body.dispatch)
            store = await get_store(db, user.id, row.store_id) if row.store_id else None
            if store is None and oc.pickup_location is None:
                store = fallback_store
                if store is None:
                    raise HTTPException(status_code=422, detail="Pickup address is required (or add a default store)")

            if body.dry_run:
                if store is not None:
                    _apply_store_pickup(oc, store)
                normalize_vehicle_type(oc.vehicle_type)
                await resolve_delivery_locations(oc)
                fee, _, _ = await calculate_delivery_price(oc, db)
                entry.update({
                    "ok": True,
                    "delivery_fee": fee,
                    "pickup": {"city": oc.pickup_location.city, "lat": oc.pickup_location.lat, "lng": oc.pickup_location.lng},
                    "delivery": {"city": oc.delivery_location.city, "lat": oc.delivery_location.lat, "lng": oc.delivery_location.lng},
                })
            else:
                order, result = await create_shipment(
                    db, user, oc, source="bulk", dispatch=body.dispatch, store=store,
                    external_order_id=row.external_order_id, meta=actor.audit_meta(),
                )
                entry.update({
                    "ok": True,
                    "order_id": order.id,
                    "tracking_code": order.tracking_code,
                    "status": order.status,
                    "delivery_fee": order.delivery_fee,
                    "offered_to": len(result["new"]) if result else 0,
                })
        except HTTPException as e:
            detail = e.detail.get("message") if isinstance(e.detail, dict) else e.detail
            entry.update({"ok": False, "error": str(detail)})
        results.append(entry)

    ok = sum(1 for r in results if r["ok"])
    return {
        "dry_run": body.dry_run,
        "total": len(results),
        "ok": ok,
        "failed": len(results) - ok,
        "total_fees": round(sum(r.get("delivery_fee") or 0 for r in results if r["ok"]), 2),
        "rows": results,
    }
