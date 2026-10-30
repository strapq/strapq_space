"""
Order status state machine — the single source of truth for which status
changes are legal. Every code path that changes Order.status should go
through `assert_transition` (or `complete_delivery` for → delivered).

Status vocabulary (kept compatible with the existing web/mobile UI):

    pending     created, no live driver offers
    dispatched  up to 3 live OrderOffer rows outstanding
    matched     a carrier is assigned (accepted offer / manual assign /
                negotiation / partner) and is heading to pickup
    in_transit  goods picked up and on the way
    delivered   delivery confirmed (commission is charged on entry)
    completed   merchant closed the order after delivery
    cancelled   cancelled before pickup

    pending ─┬─► dispatched ─┬─► matched ──► in_transit ──► delivered ──► completed
             │               │      │
             └───────────────┴──────┴──► cancelled  (only before pickup)
"""
from fastapi import HTTPException

PENDING = "pending"
DISPATCHED = "dispatched"
MATCHED = "matched"
IN_TRANSIT = "in_transit"
DELIVERED = "delivered"
COMPLETED = "completed"
CANCELLED = "cancelled"

ALL_STATUSES = frozenset({PENDING, DISPATCHED, MATCHED, IN_TRANSIT, DELIVERED, COMPLETED, CANCELLED})
CLOSED_STATUSES = frozenset({DELIVERED, COMPLETED, CANCELLED})

TRANSITIONS: dict[str, frozenset[str]] = {
    PENDING:    frozenset({DISPATCHED, MATCHED, CANCELLED}),
    # dispatched → in_transit: driver accept currently starts the trip directly
    DISPATCHED: frozenset({PENDING, MATCHED, IN_TRANSIT, CANCELLED}),
    MATCHED:    frozenset({IN_TRANSIT, PENDING, CANCELLED}),
    IN_TRANSIT: frozenset({DELIVERED}),
    DELIVERED:  frozenset({COMPLETED}),
    COMPLETED:  frozenset(),
    CANCELLED:  frozenset(),
}


def can_transition(current: str | None, new: str) -> bool:
    return new in TRANSITIONS.get(current or PENDING, frozenset())


def assert_transition(current: str | None, new: str) -> None:
    """Raise 400 for unknown statuses and 409 for illegal transitions."""
    if new not in ALL_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown status '{new}'. Allowed: {sorted(ALL_STATUSES)}",
        )
    if not can_transition(current, new):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot move order from '{current}' to '{new}'",
        )
