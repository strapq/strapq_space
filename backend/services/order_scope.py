"""
SQL filters for "orders this carrier/provider worked on".

Replaces `Order.assigned_assets.contains([...])`, which is not supported on a
plain JSON column (Postgres has no `@>` for `json`, SQLite has none at all) and
crashed the provider analytics / fleet endpoints.

`assigned_assets` is also overwritten with *offered* assets while an order is
being dispatched (services.matching.fill_offers), so a bare membership test
would count jobs a driver was merely offered. We therefore only count an asset
match once the order has been accepted, or when it was directly assigned
without going through offers.
"""
from sqlalchemy import Text, and_, cast, or_, false

from models import Order


def _asset_member(asset_id: str):
    # JSON arrays serialise as ["id1", "id2"]; UUIDs contain no LIKE wildcards.
    return cast(Order.assigned_assets, Text).like(f'%"{asset_id}"%')


def orders_for_assets_filter(asset_ids: list[str]):
    """Orders actually carried by any of these assets (not just offered to them)."""
    if not asset_ids:
        return false()
    return and_(
        or_(*[_asset_member(a) for a in asset_ids]),
        Order.status.notin_(["pending", "dispatched"]),
        or_(Order.job_accepted_at.isnot(None), Order.job_offered_at.is_(None)),
    )


def carrier_order_filter(user_id: str, asset_ids: list[str]):
    """Orders this user carried: as the assigned driver, or via one of their assets."""
    return or_(Order.assigned_driver_id == user_id, orders_for_assets_filter(asset_ids))
