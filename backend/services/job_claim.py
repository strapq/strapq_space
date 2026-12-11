# /app/backend/services/job_claim.py
# Single path for a driver taking an order — used by "Accept" and by an agreed
# price negotiation, so both get the same wallet check, atomic claim, trip log,
# delivery code and offer clean-up.
#
# Multi-order drivers: a driver may carry up to `driver_capacity()` accepted,
# unfinished orders. They stay 'online' (and keep receiving offers) until they
# reach that limit, then switch to 'busy' and their other open offers are freed.

import logging
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select, update, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from config import MAX_DRIVER_ACTIVE_ORDERS, REQUIRE_DELIVERY_CODE
from models import User, Order, OrderOffer, DriverTrip, LogisticsPartner, PriceNegotiation
from services.money import money

logger = logging.getLogger("strapq")

CLOSED_ORDER_STATUSES = ("delivered", "cancelled", "completed")
ACTIVE_NEGOTIATION_STATUSES = ("pending", "driver_countered", "merchant_countered")


async def company_partner_for_driver(db: AsyncSession, driver: User) -> LogisticsPartner | None:
    """The logistics company a managed driver works for (None for independents)."""
    if not driver.company_id:
        return None
    return (await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.user_id == driver.company_id).limit(1)
    )).scalars().first()


async def active_order_count(db: AsyncSession, driver_id: str) -> int:
    return (await db.execute(
        select(func.count()).select_from(Order).where(and_(
            Order.assigned_driver_id == driver_id,
            Order.job_accepted_at.isnot(None),
            Order.status.notin_(CLOSED_ORDER_STATUSES),
        ))
    )).scalar() or 0


async def driver_capacity(db: AsyncSession, driver: User, partner: LogisticsPartner | None = None) -> int:
    """How many concurrent orders this driver may carry (1..MAX_DRIVER_ACTIVE_ORDERS)."""
    cap = max(1, min(int(driver.max_active_orders or 1), MAX_DRIVER_ACTIVE_ORDERS))
    if driver.company_id:
        partner = partner or await company_partner_for_driver(db, driver)
        if partner and partner.max_orders_per_driver:
            cap = min(cap, max(1, int(partner.max_orders_per_driver)))
    return cap


async def close_negotiations(
    db: AsyncSession,
    order_id: str,
    *,
    driver_id: str | None = None,
    except_id: str | None = None,
    status: str = "expired",
) -> None:
    """Close open negotiations on an order (optionally only one driver's). Caller commits."""
    conds = [PriceNegotiation.order_id == order_id, PriceNegotiation.status.in_(ACTIVE_NEGOTIATION_STATUSES)]
    if driver_id:
        conds.append(PriceNegotiation.driver_id == driver_id)
    if except_id:
        conds.append(PriceNegotiation.id != except_id)
    await db.execute(
        update(PriceNegotiation).where(and_(*conds)).values(status=status)
        .execution_options(synchronize_session=False)
    )


async def claim_order(
    db: AsyncSession,
    *,
    order_id: str,
    driver: User,
    agreed_price: float | None = None,
    negotiation_id: str | None = None,
    upfront_percent: int | None = None,
) -> Order:
    """
    Give `order_id` to `driver`. The driver must hold a live ('offered') offer.
    First claim wins (atomic conditional update). Raises HTTPException on conflict.
    When `agreed_price` is set (negotiated), it becomes the order's delivery fee.
    """
    from dependencies import notify_user
    from services.commission import check_wallet_for_job
    from services.delivery_codes import issue_codes_for_order, send_code_emails
    from services.matching import expire_driver_offers

    offer = (await db.execute(
        select(OrderOffer)
        .where(and_(OrderOffer.order_id == order_id, OrderOffer.driver_id == driver.id))
        .with_for_update()
    )).scalar_one_or_none()
    if not offer:
        raise HTTPException(status_code=403, detail="This job was not offered to you")
    if offer.status != "offered":
        raise HTTPException(status_code=409, detail="This offer is no longer available")

    order = (await db.execute(select(Order).where(Order.id == order_id))).scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    now = datetime.now(timezone.utc)

    if order.job_accepted_at or order.status in CLOSED_ORDER_STATUSES:
        offer.status = "superseded"
        offer.responded_at = now
        await db.commit()
        raise HTTPException(status_code=409, detail="Job already accepted by another driver")

    capacity = await driver_capacity(db, driver)
    active = await active_order_count(db, driver.id)
    if active >= capacity:
        raise HTTPException(
            status_code=409,
            detail=(f"You're carrying {active} active deliver{'y' if active == 1 else 'ies'} "
                    f"(your limit is {capacity}). Finish one before accepting another."),
        )

    fee = money(agreed_price) if agreed_price is not None else (order.delivery_fee or order.total_price or 0)

    # WALLET CHECK: Ensure driver/provider can cover StrapQ commission
    if fee and float(fee) > 0:
        wallet_check = await check_wallet_for_job(driver, float(fee), db)
        if not wallet_check.get("allowed"):
            raise HTTPException(
                status_code=402,
                detail={
                    "message": wallet_check.get("message", "Insufficient wallet balance"),
                    "commission": wallet_check.get("commission", 0),
                    "dva_details": wallet_check.get("dva_details"),
                },
            )

    values = dict(
        job_accepted_at=now,
        assigned_driver_id=driver.id,
        assigned_assets=[offer.asset_id] if offer.asset_id else [],
        status="matched" if REQUIRE_DELIVERY_CODE else "in_transit",
    )
    if agreed_price is not None:
        values.update(delivery_fee=fee, total_price=fee)
    # Upfront: the negotiated condition wins; otherwise keep what the order carries (return trips)
    from services import upfront as upfront_rules
    pct = upfront_rules.normalize(upfront_percent) if upfront_percent is not None else order.upfront_percent
    values.update(upfront_percent=pct, upfront_amount=upfront_rules.amount(fee, pct), upfront_paid_at=None)

    # Atomic claim: only succeeds if nobody else accepted in the meantime
    claim = await db.execute(
        update(Order)
        .where(and_(Order.id == order_id, Order.job_accepted_at.is_(None)))
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount == 0:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Job already accepted by another driver")

    offer.status = "accepted"
    offer.responded_at = now

    # Withdraw the other live offers and close every other negotiation on this order
    await db.execute(
        update(OrderOffer)
        .where(and_(
            OrderOffer.order_id == order_id,
            OrderOffer.id != offer.id,
            OrderOffer.status == "offered",
        ))
        .values(status="superseded", responded_at=now)
        .execution_options(synchronize_session=False)
    )
    await close_negotiations(db, order_id, except_id=negotiation_id)

    at_capacity = active + 1 >= capacity
    if at_capacity:
        driver.driver_status = "busy"

    db.add(DriverTrip(
        driver_id=driver.id,
        order_id=order_id,
        status="started",
        started_at=now,
        pickup_lat=order.pickup_lat,
        pickup_lng=order.pickup_lng,
        dropoff_lat=order.delivery_lat,
        dropoff_lng=order.delivery_lng,
    ))

    # strapQ's 2% commission is taken from the driver's wallet on acceptance
    # (same transaction; refunded if the job is released/cancelled before pickup)
    from services.commission import deduct_commission
    await deduct_commission(order, db, commit=False)
    # Flush first: refresh() would otherwise discard the unflushed commission fields
    await db.flush()

    # Recipient's one-time delivery code (same transaction as the claim)
    await db.refresh(order)
    issued = await issue_codes_for_order(db, order)
    # Off-platform recipient: the tracker link the sender shares (/r/{token}, unlocked with the
    # last 4 digits of the recipient's phone). Closes itself once the delivery is confirmed.
    from services.recipient_tracker import ensure_tracker
    tracker = ensure_tracker(order)

    await db.commit()
    await send_code_emails(order, issued, db=db)

    # At the limit, this driver's other open offers are moot — free those slots
    if at_capacity:
        await expire_driver_offers(driver.id, db, reason="driver_busy")

    price_note = f" at ₦{float(fee):,.0f}" if agreed_price is not None else ""
    if pct:
        price_note += (f". The driver asked for {upfront_rules.label(fee, pct)} — pay it before pickup "
                       f"and the driver will confirm")
    share_note = " Share the tracking link with your recipient from the order page." if tracker else ""
    await notify_user(order.merchant_id, "Job Accepted!",
        f"Your delivery {order.tracking_code} has been accepted by {driver.full_name or 'a driver'}{price_note}."
        f"{share_note} Chat with your driver from the tracking page.",
        f"/track/{order.tracking_code}", db)

    if order.assigned_partner_id:
        from services.fms import fire_job_event
        await fire_job_event(db, order, "job.assigned")

    # Integrators (API / ecommerce) learn a driver is on the way
    try:
        from services.v1.webhook_dispatcher import fire_shipment_event
        await fire_shipment_event(db, user_id=order.merchant_id, event="shipment.accepted", order=order,
                                  extra={"driver_name": driver.full_name, "vehicle_type": driver.vehicle_type})
    except Exception as exc:  # noqa: BLE001 — webhooks are best-effort
        import logging
        logging.getLogger("strapq").warning(f"shipment.accepted webhook failed for {order.id}: {exc}")

    return order
