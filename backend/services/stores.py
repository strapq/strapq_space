# /app/backend/services/stores.py
# Stores = pickup locations / marketplace sub-vendors (models.Store).
# Shared by /v1/stores (API key) and /api/stores (dashboard).

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select, update, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from models import Store

MAX_STORES_PER_ACCOUNT = 5000


def serialize_store(s: Store) -> dict:
    return {
        "id": s.id,
        "external_id": s.external_id,
        "name": s.name,
        "contact_name": s.contact_name,
        "phone": s.phone,
        "email": s.email,
        "pickup": {
            "address": s.pickup_address,
            "city": s.pickup_city,
            "state": s.pickup_state,
            "lat": s.pickup_lat,
            "lng": s.pickup_lng,
        },
        "is_default": bool(s.is_default),
        "status": s.status,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


async def _geocode_into(store: Store) -> None:
    if store.pickup_lat is not None and store.pickup_lng is not None:
        return
    if not (store.pickup_address or store.pickup_city):
        return
    from routers.geocoding import geocode_address
    from services.shipment_service import is_placeholder_coord
    found = await geocode_address(store.pickup_address or "", store.pickup_city or "", store.pickup_state or "")
    if found and not is_placeholder_coord(found["lat"], found["lng"]):
        store.pickup_lat, store.pickup_lng = found["lat"], found["lng"]


def _apply(store: Store, data: dict) -> None:
    mapping = {"address": "pickup_address", "city": "pickup_city", "state": "pickup_state",
               "lat": "pickup_lat", "lng": "pickup_lng"}
    for key, value in data.items():
        if key == "external_id":
            continue
        attr = mapping.get(key, key)
        if hasattr(store, attr):
            setattr(store, attr, str(value) if key == "email" and value else value)
    # A new address without new coordinates → drop the old pin so it is re-geocoded
    if any(k in data for k in ("address", "city", "state")) and data.get("lat") is None and data.get("lng") is None:
        store.pickup_lat = store.pickup_lng = None


async def _clear_other_defaults(db: AsyncSession, account_id: str, keep_id: str) -> None:
    await db.execute(
        update(Store).where(and_(Store.account_id == account_id, Store.id != keep_id))
        .values(is_default=False).execution_options(synchronize_session=False)
    )


async def list_stores(db: AsyncSession, account_id: str, include_inactive: bool = False) -> list[Store]:
    q = select(Store).where(Store.account_id == account_id)
    if not include_inactive:
        q = q.where(Store.status == "active")
    return list((await db.execute(q.order_by(Store.is_default.desc(), Store.name))).scalars().all())


async def get_owned_store(db: AsyncSession, account_id: str, store_id: str) -> Store:
    store = (await db.execute(
        select(Store).where(and_(Store.id == store_id, Store.account_id == account_id))
    )).scalar_one_or_none()
    if not store:
        raise HTTPException(status_code=404, detail="Store not found")
    return store


async def create_store(db: AsyncSession, account_id: str, data: dict) -> Store:
    count = (await db.execute(select(func.count()).select_from(Store).where(Store.account_id == account_id))).scalar() or 0
    if count >= MAX_STORES_PER_ACCOUNT:
        raise HTTPException(status_code=400, detail=f"Store limit reached ({MAX_STORES_PER_ACCOUNT})")
    ext = (data.get("external_id") or "").strip() or None
    if ext:
        dup = (await db.execute(select(Store.id).where(and_(Store.account_id == account_id, Store.external_id == ext)))).scalar()
        if dup:
            raise HTTPException(status_code=409, detail=f"A store with external_id '{ext}' already exists")
    store = Store(account_id=account_id, external_id=ext, name=data["name"])
    _apply(store, {k: v for k, v in data.items() if k != "name"})
    if count == 0:
        store.is_default = True
    await _geocode_into(store)
    db.add(store)
    await db.flush()
    if store.is_default:
        await _clear_other_defaults(db, account_id, store.id)
    await db.commit()
    await db.refresh(store)
    return store


async def update_store(db: AsyncSession, store: Store, data: dict) -> Store:
    _apply(store, data)
    await _geocode_into(store)
    if data.get("is_default"):
        await _clear_other_defaults(db, store.account_id, store.id)
    await db.commit()
    await db.refresh(store)
    return store


async def upsert_store_by_external(db: AsyncSession, account_id: str, external_id: str, data: dict) -> tuple[Store, bool]:
    """Create or update the store with this external id. Returns (store, created)."""
    store = (await db.execute(
        select(Store).where(and_(Store.account_id == account_id, Store.external_id == external_id))
    )).scalar_one_or_none()
    if store is None:
        return await create_store(db, account_id, {**data, "external_id": external_id}), True
    return await update_store(db, store, data), False


async def default_store(db: AsyncSession, account_id: str) -> Optional[Store]:
    return (await db.execute(
        select(Store).where(and_(Store.account_id == account_id, Store.status == "active", Store.is_default == True))  # noqa: E712
    )).scalars().first()
