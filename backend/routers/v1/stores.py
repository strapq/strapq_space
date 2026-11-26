# /app/backend/routers/v1/stores.py
# strapQ Public API v1 — Stores (pickup locations / marketplace vendors).
#
#   GET    /v1/stores                         list
#   POST   /v1/stores                         create
#   PUT    /v1/stores/by-external/{ext_id}    create-or-update by YOUR vendor id (marketplace sync)
#   GET    /v1/stores/{id}
#   PATCH  /v1/stores/{id}
#   DELETE /v1/stores/{id}                    deactivates (history keeps the link)

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success
from services import stores as store_service
from schemas_v1.shipments import StoreInput, StoreUpdate

router = APIRouter(prefix="/v1", tags=["Stores"])


@router.get("/stores", summary="List stores / vendors")
async def list_stores(
    include_inactive: bool = Query(False),
    auth: V1AuthContext = Depends(require_scopes("shipments:read")),
    db: AsyncSession = Depends(get_db),
):
    stores = await store_service.list_stores(db, auth.user_id, include_inactive)
    return success({"count": len(stores), "stores": [store_service.serialize_store(s) for s in stores]})


@router.post("/stores", summary="Create a store / vendor")
async def create_store(
    data: StoreInput,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
):
    """Register a pickup location. Address is geocoded when lat/lng are omitted."""
    store = await store_service.create_store(db, auth.user_id, data.model_dump())
    return success(store_service.serialize_store(store))


@router.put("/stores/by-external/{external_id}", summary="Create or update a store by your own vendor id")
async def upsert_store(
    external_id: str,
    data: StoreInput,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
):
    """Idempotent vendor sync for marketplaces: call it whenever a vendor is added or edited."""
    store, created = await store_service.upsert_store_by_external(
        db, auth.user_id, external_id, data.model_dump(exclude={"external_id"}))
    return success({**store_service.serialize_store(store), "created": created})


@router.get("/stores/{store_id}", summary="Get a store")
async def get_store(
    store_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:read")),
    db: AsyncSession = Depends(get_db),
):
    store = await store_service.get_owned_store(db, auth.user_id, store_id)
    return success(store_service.serialize_store(store))


@router.patch("/stores/{store_id}", summary="Update a store")
async def update_store(
    store_id: str,
    data: StoreUpdate,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
):
    store = await store_service.get_owned_store(db, auth.user_id, store_id)
    store = await store_service.update_store(db, store, data.model_dump(exclude_unset=True))
    return success(store_service.serialize_store(store))


@router.delete("/stores/{store_id}", summary="Deactivate a store")
async def deactivate_store(
    store_id: str,
    auth: V1AuthContext = Depends(require_scopes("shipments:write")),
    db: AsyncSession = Depends(get_db),
):
    store = await store_service.get_owned_store(db, auth.user_id, store_id)
    store = await store_service.update_store(db, store, {"status": "inactive", "is_default": False})
    return success({"id": store.id, "status": store.status})
