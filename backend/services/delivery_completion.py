"""
Single path for moving an order to `delivered`.

Before this existed, five endpoints each set status="delivered" themselves,
committed, and *then* tried to charge commission — so a crash in between
(or a repeated call) left orders delivered-but-uncharged or charged twice.

`complete_delivery` does everything money-related in ONE transaction:
    lock order → validate transition → mark delivered → close trip →
    deduct commission (idempotent) → commit
Then `run_delivery_side_effects` does best-effort notifications that must
never undo or block the money path.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models import Order, User, DriverTrip
from dependencies import calculate_distance, notify_user
from services.commission import deduct_commission
from services.order_state import DELIVERED, COMPLETED, assert_transition

logger = logging.getLogger("strapq")


def append_timeline(order: Order, status: str, actor_id: str | None, note: str | None = None) -> None:
    events = list(order.timeline_events or [])  # new list so SQLAlchemy sees the JSON change
    events.append({
        "status": status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "actor": actor_id,
        "note": note,
    })
    order.timeline_events = events


async def lock_order(db: AsyncSession, order_id: str) -> Order | None:
    # flush first: sessions use autoflush=False and populate_existing would discard
    # any unsaved changes the caller already made to this order in the transaction
    await db.flush()
    return (await db.execute(
        select(Order).where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()


async def _close_driver_trip(order: Order, db: AsyncSession, now: datetime) -> None:
    if not order.assigned_driver_id:
        return
    trip = (await db.execute(
        select(DriverTrip).where(and_(
            DriverTrip.order_id == order.id,
            DriverTrip.driver_id == order.assigned_driver_id,
            DriverTrip.status == "started",
        ))
    )).scalar_one_or_none()
    if trip:
        started = trip.started_at
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)   # SQLite returns naive datetimes
        duration = (now - started).total_seconds() / 60 if started else None
        distance = None
        if trip.pickup_lat and trip.pickup_lng and trip.dropoff_lat and trip.dropoff_lng:
            distance = calculate_distance(trip.pickup_lat, trip.pickup_lng, trip.dropoff_lat, trip.dropoff_lng)
        trip.status = "completed"
        trip.completed_at = now
        trip.duration_minutes = round(duration, 1) if duration else None
        trip.distance_km = round(distance, 2) if distance else None
        trip.earnings = order.delivery_fee or order.total_price or 0

    driver = await db.get(User, order.assigned_driver_id)
    if driver:
        driver.driver_status = "online"
        driver.total_trips = (driver.total_trips or 0) + 1
        if trip and trip.distance_km:
            driver.total_distance_km = (driver.total_distance_km or 0) + trip.distance_km


async def complete_delivery(
    db: AsyncSession,
    order_id: str,
    *,
    actor_id: str | None,
    method: str,
    extra_values: dict | None = None,
) -> tuple[Order, bool]:
    """
    Atomically mark an order delivered and charge commission.

    Returns (order, changed). `changed` is False if the order was already
    delivered/completed (idempotent no-op). Raises 404/409 via HTTPException.
    """
    from fastapi import HTTPException

    order = await lock_order(db, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status in (DELIVERED, COMPLETED):
        return order, False

    assert_transition(order.status, DELIVERED)

    now = datetime.now(timezone.utc)
    order.status = DELIVERED
    order.delivery_verified = True
    order.delivery_verified_at = now
    for key, value in (extra_values or {}).items():
        setattr(order, key, value)
    append_timeline(order, DELIVERED, actor_id, f"confirmed via {method}")

    await _close_driver_trip(order, db, now)
    await deduct_commission(order, db, commit=False)
    await db.commit()
    return order, True


async def run_delivery_side_effects(order: Order, db: AsyncSession, chat_message: str | None = None) -> None:
    """Best-effort follow-ups after a committed delivery. Failures are logged, never raised."""
    from routers.chat import post_system_chat  # local import: routers depend on services, not vice versa
    from services.trust_tier import evaluate_trust_tier
    from services.v1.webhook_dispatcher import fire_shipment_event

    steps = []
    if chat_message:
        async def _chat():
            await post_system_chat(order.id, chat_message, db)
            await db.commit()
        steps.append(("system chat", _chat))
    steps.append(("merchant trust tier", lambda: evaluate_trust_tier(order.merchant_id, db)))
    if order.assigned_driver_id:
        steps.append(("driver trust tier", lambda: evaluate_trust_tier(order.assigned_driver_id, db)))
    steps.append(("merchant notification", lambda: notify_user(
        order.merchant_id, "Delivery Complete",
        f"Your order {order.tracking_code} has been delivered!", "/orders", db)))
    steps.append(("shipment.delivered webhook", lambda: fire_shipment_event(
        db, user_id=order.merchant_id, event="shipment.delivered", order=order)))
    if order.assigned_partner_id:
        from services.fms import fire_job_event
        steps.append(("job.completed webhook", lambda: fire_job_event(db, order, "job.completed")))

    for name, step in steps:
        try:
            await step()
        except Exception as exc:  # noqa: BLE001 — side effects must not break delivery
            logger.warning(f"Delivery side effect '{name}' failed for order {order.id}: {exc}")
            await db.rollback()
