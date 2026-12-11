# /app/backend/services/dispatch_cycle.py
# P1-4 — periodic dispatch maintenance, built on services.matching.fill_offers.
#
# One cycle:
#   1. Expire driver offers left unanswered longer than OFFER_TTL_SECONDS
#      (status 'offered' → 'expired', reason 'timeout').
#   2. Top up every open delivery order (pending / dispatched, not yet accepted)
#      back to 3 live offers. This both refills slots freed in step 1 and gives
#      orders that found no drivers at creation time a fresh chance as drivers
#      come online.
#
# Safe to run concurrently / repeatedly: expiry is idempotent and fill_offers
# already tolerates concurrent refills (unique (order, driver) constraint).
# A driver is never re-offered the same order (see OrderOffer docstring).
#
# Only orders with auto_dispatch = True are re-dispatched (the merchant can
# switch it off per order). Offers with a live price negotiation are not timed
# out; the negotiation's own expiry (NEGOTIATION_TTL_MINUTES) applies instead.

import logging
from datetime import datetime, timezone, timedelta

from sqlalchemy import select, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from models import Order, OrderOffer, PriceNegotiation
from services.matching import fill_offers
from services.job_claim import ACTIVE_NEGOTIATION_STATUSES

logger = logging.getLogger("strapq")

OPEN_DISPATCH_STATUSES = ("pending", "dispatched")


async def expire_stale_negotiations(db: AsyncSession, now: datetime | None = None) -> int:
    """Close open negotiations whose expiry has passed. Returns how many."""
    now = now or datetime.now(timezone.utc)
    rows = await db.execute(
        select(PriceNegotiation).where(and_(
            PriceNegotiation.status.in_(ACTIVE_NEGOTIATION_STATUSES),
            PriceNegotiation.expires_at.isnot(None),
            PriceNegotiation.expires_at < now,
        ))
    )
    stale = rows.scalars().all()
    for n in stale:
        n.status = "expired"
    if stale:
        await db.commit()
    return len(stale)


async def expire_stale_offers(db: AsyncSession, ttl_seconds: int, now: datetime | None = None) -> dict:
    """Mark unanswered offers older than ttl_seconds as expired. Returns {"expired", "order_ids"}."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=ttl_seconds)
    await expire_stale_negotiations(db, now=now)
    negotiating = {
        (n.order_id, n.driver_id)
        for n in (await db.execute(
            select(PriceNegotiation).where(PriceNegotiation.status.in_(ACTIVE_NEGOTIATION_STATUSES))
        )).scalars().all()
    }
    # Only instant jobs time out — offers on 'Later' (board) deliveries wait for the sender
    rows = await db.execute(
        select(OrderOffer).join(Order, Order.id == OrderOffer.order_id).where(and_(
            OrderOffer.status == "offered",
            OrderOffer.offered_at < cutoff,
            or_(Order.is_instant.is_(None), Order.is_instant == True),  # noqa: E712
        ))
    )
    stale = [o for o in rows.scalars().all() if (o.order_id, o.driver_id) not in negotiating]
    order_ids = set()
    for offer in stale:
        offer.status = "expired"
        offer.reason = "timeout"
        offer.responded_at = now
        order_ids.add(offer.order_id)
    if stale:
        await db.commit()
        logger.info(f"Dispatch cycle: expired {len(stale)} stale offer(s) across {len(order_ids)} order(s)")
    return {"expired": len(stale), "order_ids": order_ids}


async def open_delivery_orders(db: AsyncSession, max_age_hours: int, limit: int, now: datetime | None = None) -> list[Order]:
    """Delivery orders with auto-dispatch on that are still waiting for a driver, oldest first."""
    now = now or datetime.now(timezone.utc)
    rows = await db.execute(
        select(Order).where(and_(
            Order.order_type == "delivery",
            Order.auto_dispatch == True,  # noqa: E712
            Order.status.in_(OPEN_DISPATCH_STATUSES),
            Order.job_accepted_at.is_(None),
            Order.assigned_driver_id.is_(None),
            Order.pickup_lat.isnot(None),
            Order.pickup_lng.isnot(None),
            Order.created_at >= now - timedelta(hours=max_age_hours),
        ))
        .order_by(Order.created_at.asc())
        .limit(limit)
    )
    return list(rows.scalars().all())


async def run_dispatch_cycle(
    db: AsyncSession,
    *,
    ttl_seconds: int,
    max_age_hours: int,
    batch_limit: int,
    now: datetime | None = None,
) -> dict:
    """Expire stale offers, then top up open delivery orders. Returns a summary."""
    now = now or datetime.now(timezone.utc)
    expiry = await expire_stale_offers(db, ttl_seconds, now=now)

    orders = await open_delivery_orders(db, max_age_hours, batch_limit, now=now)
    # Snapshot IDs: a rollback after one failure expires every loaded instance, and
    # expired attributes can't be lazy-loaded under asyncio. db.get() reloads safely.
    order_ids = [o.id for o in orders]
    new_offers = 0
    orders_topped_up = 0
    failures = 0
    for order_id in order_ids:
        try:
            order = await db.get(Order, order_id)
            if order is None:
                continue
            result = await fill_offers(order, db)
        except Exception as e:  # one bad order must not stop the cycle
            failures += 1
            await db.rollback()
            logger.error(f"Dispatch cycle: refill failed for order {order_id}: {e}")
            continue
        if result["new"]:
            orders_topped_up += 1
            new_offers += len(result["new"])

    summary = {
        "expired_offers": expiry["expired"],
        "orders_checked": len(order_ids),
        "orders_topped_up": orders_topped_up,
        "new_offers": new_offers,
        "failures": failures,
        "ran_at": now.isoformat(),
    }
    if expiry["expired"] or new_offers or failures:
        logger.info(f"Dispatch cycle summary: {summary}")
    return summary
