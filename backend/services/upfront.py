# /app/backend/services/upfront.py
# Upfront payment a driver may ask for with their price (instant offers, Delivery Requests offers,
# counter-offers, return trips). It is a % of the agreed delivery fee the sender pays the driver
# before pickup (same method as the rest: cash or transfer, directly to the driver — strapQ's
# commission is still taken from the driver's wallet on acceptance). The driver confirms receipt.
#
# 0 / None = no upfront. Stored as a whole percent (0-100) on the negotiation / return trip while
# it's being agreed, and on the order (percent + naira amount) once a driver gets the job.

from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

MAX_PERCENT = 100


def normalize(percent: Optional[int | float]) -> Optional[int]:
    """None/0 -> None; 1-100 -> int; anything else -> 422."""
    if percent is None:
        return None
    try:
        p = int(round(float(percent)))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="Upfront payment must be a percentage between 0 and 100")
    if p < 0 or p > MAX_PERCENT:
        raise HTTPException(status_code=422, detail="Upfront payment must be a percentage between 0 and 100")
    return p or None


def amount(fee, percent: Optional[int]) -> Optional[float]:
    if not percent or not fee:
        return None
    return round(float(fee) * percent / 100.0, 2)


def label(fee, percent: Optional[int]) -> str:
    """'30% (₦3,000) upfront' or ''."""
    amt = amount(fee, percent)
    return f"{percent}% (₦{amt:,.0f}) upfront" if amt else ""


def order_view(order) -> dict:
    pct = getattr(order, "upfront_percent", None)
    amt = getattr(order, "upfront_amount", None)
    if amt is None:
        amt = amount(order.delivery_fee or order.total_price, pct)
    paid = getattr(order, "upfront_paid_at", None)
    return {
        "upfront_percent": pct or 0,
        "upfront_amount": float(amt) if amt else 0,
        "upfront_required": bool(pct),
        "upfront_paid": bool(paid),
        "upfront_paid_at": paid.isoformat() if paid else None,
    }
