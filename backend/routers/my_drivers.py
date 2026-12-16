# /app/backend/routers/my_drivers.py
# "My Drivers" — a sender's saved drivers (added after rating a delivered order) with a preferred name.
# Saved drivers can be sent requests directly (delivery_audience = my_drivers | both).
#
#   GET    /api/my-drivers
#   POST   /api/my-drivers            {driver_id, preferred_name, order_id?}   → driver is notified
#   PATCH  /api/my-drivers/{id}       {preferred_name}
#   DELETE /api/my-drivers/{id}

from typing import Optional
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import Actor, as_actor, notify_user, require_permission
from models import User, Order, SavedDriver
from services.rate_limit import rate_limit

router = APIRouter(tags=["My Drivers"])


class SaveDriver(BaseModel):
    driver_id: str = Field(..., max_length=36)
    preferred_name: str = Field(..., min_length=1, max_length=100)
    order_id: Optional[str] = Field(None, max_length=36)


class RenameDriver(BaseModel):
    preferred_name: str = Field(..., min_length=1, max_length=100)


def _availability(d: User) -> dict:
    """online + fresh GPS = available now; busy = on a job (full); else offline (with last seen)."""
    from config import MATCH_LOCATION_STALE_MINUTES
    seen = d.last_location_at
    if seen is not None and seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    fresh = bool(seen and datetime.now(timezone.utc) - seen <= timedelta(minutes=MATCH_LOCATION_STALE_MINUTES))
    status = d.driver_status or "offline"
    if status == "online" and fresh:
        state, label = "available", "Available now"
    elif status == "busy" or (status == "online" and not fresh):
        state, label = ("busy", "On a delivery") if status == "busy" else ("away", "Online — location not updated")
    elif status == "away":
        state, label = "away", "Away"
    else:
        state, label = "offline", "Offline"
    return {"availability": state, "availability_label": label,
            "last_seen": seen.isoformat() if seen else None}


from services.vehicle_public import public_vehicle  # noqa: E402


def _view(sd: SavedDriver, d: User) -> dict:
    return {
        "id": sd.id,
        "driver_id": d.id,
        "preferred_name": sd.preferred_name,
        "full_name": d.full_name,
        "rating": d.rating or 0,
        "total_trips": d.total_trips or 0,
        "trust_tier": d.trust_tier or "newbie",
        "driver_status": d.driver_status or "offline",
        **_availability(d),
        "city": d.current_city,
        "vehicle": public_vehicle(d),
        "last_order_id": sd.last_order_id,
        "created_at": sd.created_at.isoformat() if sd.created_at else None,
    }


async def _mine(db: AsyncSession, saved_id: str, sender_id: str) -> SavedDriver:
    sd = await db.get(SavedDriver, saved_id)
    if not sd or sd.sender_id != sender_id:
        raise HTTPException(status_code=404, detail="Saved driver not found")
    return sd


@router.get("/api/my-drivers")
async def list_my_drivers(actor: Actor = Depends(require_permission("orders:view")),
                          db: AsyncSession = Depends(get_db)):
    sender = as_actor(actor).owner
    rows = (await db.execute(
        select(SavedDriver, User).join(User, User.id == SavedDriver.driver_id)
        .where(SavedDriver.sender_id == sender.id).order_by(SavedDriver.preferred_name)
    )).all()
    order = {"available": 0, "away": 1, "busy": 2, "offline": 3}
    views = sorted((_view(sd, d) for sd, d in rows), key=lambda v: (order.get(v["availability"], 9), v["preferred_name"].lower()))
    return {"drivers": views, "available_count": sum(1 for v in views if v["availability"] == "available")}


@router.post("/api/my-drivers", dependencies=[Depends(rate_limit("my_drivers_save", 20, 60))])
async def save_driver(body: SaveDriver, actor: Actor = Depends(require_permission("orders:create")),
                      db: AsyncSession = Depends(get_db)):
    sender = as_actor(actor).owner
    driver = await db.get(User, body.driver_id)
    if not driver or "driver" not in (driver.roles or []) or driver.id == sender.id:
        raise HTTPException(status_code=404, detail="Driver not found")
    delivered = (await db.execute(select(Order.id).where(and_(
        Order.merchant_id == sender.id, Order.assigned_driver_id == driver.id, Order.status == "delivered",
    )).order_by(Order.created_at.desc()).limit(1))).scalar_one_or_none()
    if not delivered:
        raise HTTPException(status_code=403, detail="You can add a driver after they complete a delivery for you")

    name = body.preferred_name.strip()
    sd = (await db.execute(select(SavedDriver).where(and_(
        SavedDriver.sender_id == sender.id, SavedDriver.driver_id == driver.id)))).scalar_one_or_none()
    created = sd is None
    if created:
        sd = SavedDriver(sender_id=sender.id, driver_id=driver.id, preferred_name=name,
                         last_order_id=body.order_id or delivered)
        db.add(sd)
    else:
        # pyrefly: ignore[read-only]
        sd.preferred_name = name
        # pyrefly: ignore[read-only]
        sd.last_order_id = body.order_id or sd.last_order_id
    await db.commit()
    await db.refresh(sd)

    if created:
        first = ((sender.full_name or sender.business_name or "A customer").split() or ["A customer"])[0]
        await notify_user(driver.id, "🎉 You have a new customer",
                          f"Congratulations, {first} is now your customer. "
                          f"You can now get multiple delivery offers from them.",
                          "/driver", db)
    return {"created": created, "driver": _view(sd, driver)}


@router.patch("/api/my-drivers/{saved_id}")
async def rename_driver(saved_id: str, body: RenameDriver,
                        actor: Actor = Depends(require_permission("orders:create")),
                        db: AsyncSession = Depends(get_db)):
    sender = as_actor(actor).owner
    sd = await _mine(db, saved_id, sender.id)
    # pyrefly: ignore[read-only]
    sd.preferred_name = body.preferred_name.strip()
    await db.commit()
    return {"driver": _view(sd, await db.get(User, sd.driver_id))}


@router.delete("/api/my-drivers/{saved_id}")
async def remove_driver(saved_id: str, actor: Actor = Depends(require_permission("orders:create")),
                        db: AsyncSession = Depends(get_db)):
    sender = as_actor(actor).owner
    sd = await _mine(db, saved_id, sender.id)
    await db.delete(sd)
    await db.commit()
    return {"deleted": True}
