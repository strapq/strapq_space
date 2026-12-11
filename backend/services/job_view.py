# /app/backend/services/job_view.py
# What a driver may see about a job BEFORE accepting it (offers tab + Delivery Requests).
#
#   Instant ("Now") jobs: full pickup and drop-off addresses — the driver is nearby and must judge
#                         the route right away.
#   Later jobs:           city / state + landmark only. Street, house number and exact pins come
#                         with acceptance (the order's live view), as do all contacts.
#   Items:                name, quantity + unit (e.g. "3 bags"), photo, cold-chain flag. Not weight:
#                         the sender's unit is the source of truth (quantity isn't always kg).

from __future__ import annotations

ITEM_FIELDS = ("name", "quantity", "unit", "image_url", "requires_refrigeration")


def safe_items(items) -> list[dict]:
    return [{k: it.get(k) for k in ITEM_FIELDS if k in it} for it in (items or []) if isinstance(it, dict)]


def _full(o, side: str) -> dict:
    return {
        "city": getattr(o, f"{side}_city"),
        "state": getattr(o, f"{side}_state"),
        "address": getattr(o, f"{side}_address"),
        "landmark": getattr(o, f"{side}_landmark", None),
        "lat": getattr(o, f"{side}_lat"),
        "lng": getattr(o, f"{side}_lng"),
    }


def _area(o, side: str) -> dict:
    city, state = getattr(o, f"{side}_city"), getattr(o, f"{side}_state")
    return {
        "city": city,
        "state": state,
        "area": ", ".join(p for p in (city, state) if p) or None,
        "landmark": getattr(o, f"{side}_landmark", None),
        "address": None, "lat": None, "lng": None,
    }


def pre_accept_locations(o) -> tuple[dict, dict]:
    """(pickup, drop-off) as a driver may see them before accepting this order."""
    if o.is_instant is False:
        return _area(o, "pickup"), _area(o, "delivery")
    return _full(o, "pickup"), _full(o, "delivery")


def closes_at(o) -> str | None:
    """When a Later request leaves Delivery Requests: end of the window's last day, Lagos time (UTC+1)."""
    from datetime import datetime, timedelta, timezone
    day = getattr(o, "date_window_end", None) or getattr(o, "preferred_date", None)
    try:
        d = datetime.strptime((day or "")[:10], "%Y-%m-%d")
    except ValueError:
        return None
    return (d.replace(hour=23, minute=59, second=59, tzinfo=timezone.utc) - timedelta(hours=1)).isoformat()
