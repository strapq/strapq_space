# /app/backend/services/negotiation.py
# Price negotiation rules, layered on top of driver offers (OrderOffer).
#
# Who may counter:
#   - Only a driver holding a live ('offered') offer on the order.
#   - Logistics-company orders (order.assigned_partner_id): only that company's
#     drivers, only if the company allows negotiation, and the driver's price is
#     capped at the rate-card fee + negotiation_max_markup_pct.
#   - Name-your-price orders: independent drivers freely; managed drivers follow
#     their own company's setting and cap.
# Merchants can counter any open negotiation (floor ₦500, no cap).
# Max NEGOTIATION_MAX_ROUNDS rounds; each round refreshes a NEGOTIATION_TTL_MINUTES expiry.

from datetime import datetime, timezone

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from config import NEGOTIATION_MAX_ROUNDS, NEGOTIATION_MAX_COUNTERS  # noqa: F401
from models import User, Order, LogisticsPartner, PriceNegotiation
from services.job_claim import ACTIVE_NEGOTIATION_STATUSES, company_partner_for_driver
from services.money import money

MIN_PRICE = 500.0


def _aware(dt):
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _cap(base_fee, partner: LogisticsPartner | None) -> float | None:
    if not partner or not base_fee:
        return None
    pct = max(0, int(partner.negotiation_max_markup_pct or 0))
    return money(float(base_fee) * (1 + pct / 100))


async def driver_policy(db: AsyncSession, order: Order, driver: User) -> dict:
    """{"allowed": bool, "max_price": float|None, "reason": str|None} for this driver on this order."""
    base_fee = order.delivery_fee or order.total_price or 0

    if order.assigned_partner_id:
        partner = await db.get(LogisticsPartner, order.assigned_partner_id)
        if not partner:
            return {"allowed": False, "max_price": None, "reason": "Carrier not found"}
        if not (driver.company_id == partner.user_id or driver.id == partner.user_id):
            return {"allowed": False, "max_price": None, "reason": "Not a driver for this carrier"}
        if not partner.allow_driver_negotiation:
            return {"allowed": False, "max_price": None, "reason": f"{partner.business_name} uses fixed rates"}
        return {"allowed": True, "max_price": _cap(base_fee, partner), "reason": None}

    if driver.driver_type == "managed" and driver.company_id:
        partner = await company_partner_for_driver(db, driver)
        if partner and not partner.allow_driver_negotiation:
            return {"allowed": False, "max_price": None, "reason": "Your company uses fixed rates"}
        return {"allowed": True, "max_price": _cap(base_fee, partner), "reason": None}

    return {"allowed": True, "max_price": None, "reason": None}


async def active_negotiation(db: AsyncSession, order_id: str, driver_id: str) -> PriceNegotiation | None:
    return (await db.execute(
        select(PriceNegotiation).where(and_(
            PriceNegotiation.order_id == order_id,
            PriceNegotiation.driver_id == driver_id,
            PriceNegotiation.status.in_(ACTIVE_NEGOTIATION_STATUSES),
        )).order_by(PriceNegotiation.created_at.desc()).limit(1)
    )).scalars().first()


def is_live(neg: PriceNegotiation | None, now: datetime | None = None) -> bool:
    if not neg or neg.status not in ACTIVE_NEGOTIATION_STATUSES:
        return False
    exp = _aware(neg.expires_at)
    return exp is None or exp > (now or datetime.now(timezone.utc))


def counters_used(neg: PriceNegotiation, side: str) -> int:
    return int((neg.merchant_counters if side == "merchant" else neg.driver_counters) or 0)


def counters_left(neg: PriceNegotiation, side: str) -> int:
    return max(0, NEGOTIATION_MAX_COUNTERS - counters_used(neg, side))


from services import upfront as _upfront  # noqa: E402


def serialize(neg: PriceNegotiation | None, viewer: str) -> dict | None:
    """Compact negotiation state for the driver ('driver') or merchant ('merchant') UI.
    Each side may send NEGOTIATION_MAX_COUNTERS counter-offers; rounds_left is the viewer's own."""
    if not neg:
        return None
    rounds_left = counters_left(neg, viewer)
    waiting_on = "merchant" if neg.latest_by == "driver" else "driver"
    return {
        "id": neg.id,
        "status": neg.status,
        "latest_price": float(neg.latest_price) if neg.latest_price is not None else None,
        "latest_by": neg.latest_by,
        "merchant_price": float(neg.merchant_price) if neg.merchant_price is not None else None,
        "driver_price": float(neg.driver_price) if neg.driver_price is not None else None,
        "round": neg.round_count or 0,
        "merchant_counters": counters_used(neg, "merchant"),
        "driver_counters": counters_used(neg, "driver"),
        "max_counters": NEGOTIATION_MAX_COUNTERS,
        "rounds_left": rounds_left,
        "your_turn": waiting_on == viewer,
        "can_counter": waiting_on == viewer and rounds_left > 0,
        "expires_at": _aware(neg.expires_at).isoformat() if neg.expires_at else None,
        # driver's upfront condition on the latest price (0 = none)
        "upfront_percent": int(getattr(neg, "upfront_percent", None) or 0),
        "upfront_amount": _upfront.amount(neg.latest_price, getattr(neg, "upfront_percent", None)) or 0,
    }
