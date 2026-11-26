# /app/backend/services/trust_tier.py
# Trust tier evaluation — computes and persists trust tiers for users.

import logging
from datetime import datetime, timezone
from sqlalchemy import select, and_, update
from sqlalchemy import func as sql_func
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Order, Asset
from dependencies import notify_user

logger = logging.getLogger("strapq")

TIER_ORDER = ["newbie", "copper", "bronze", "silver", "gold", "platinum", "diamond"]
TIER_LABELS = {
    "newbie": "Newbie", "copper": "Copper", "bronze": "Bronze",
    "silver": "Silver", "gold": "Gold", "platinum": "Platinum", "diamond": "Diamond"
}
TIER_COLOURS = {
    "newbie": "#94a3b8", "copper": "#b87333", "bronze": "#cd7f32",
    "silver": "#94a3b8", "gold": "#f59e0b", "platinum": "#7dd3fc", "diamond": "#a78bfa"
}

VEHICLE_TYPES = {
    "truck", "minivan", "van", "bike", "bicycle", "car", "bus",
    "tanker", "reefer_truck", "motorcycle", "tricycle"
}


async def get_user_stats(user_id: str, db: AsyncSession) -> dict:
    """Gather all stats needed for trust tier evaluation."""
    # Completed orders as merchant
    merchant_orders = await db.execute(
        select(sql_func.count(Order.id)).where(and_(
            Order.merchant_id == user_id, Order.status == "delivered"
        ))
    )
    completed_as_merchant = merchant_orders.scalar() or 0

    # Total spend as merchant
    spend_result = await db.execute(
        select(sql_func.sum(Order.total_price)).where(and_(
            Order.merchant_id == user_id, Order.status == "delivered"
        ))
    )
    total_spend = spend_result.scalar() or 0.0

    # Completed orders as driver
    driver_orders_result = await db.execute(
        select(Order).where(and_(
            Order.assigned_driver_id == user_id, Order.status == "delivered"
        ))
    )
    driver_orders = driver_orders_result.scalars().all()
    completed_as_driver = len(driver_orders)

    # Average driver rating
    ratings = [o.driver_rating for o in driver_orders if o.driver_rating is not None]
    avg_rating = sum(ratings) / len(ratings) if ratings else 0.0

    # Account age in days
    user = await db.get(User, user_id)
    created = user.created_at if user else None
    if created is not None and created.tzinfo is None:   # SQLite returns naive datetimes
        created = created.replace(tzinfo=timezone.utc)
    account_age_days = (datetime.now(timezone.utc) - created).days if created else 0

    # Assets owned
    assets_result = await db.execute(
        select(Asset).where(Asset.owner_id == user_id)
    )
    owned_assets = assets_result.scalars().all()

    # Verified / inspected storage assets
    inspected_assets = [
        a for a in owned_assets
        if getattr(a, 'vetting_status', None) == 'inspected'
    ]
    virtually_vetted_assets = [
        a for a in owned_assets
        if getattr(a, 'vetting_status', None) in ('inspected', 'virtually_vetted')
    ]

    # Vehicle assets
    vehicles = [a for a in owned_assets if a.asset_type in VEHICLE_TYPES]

    return {
        "completed_as_merchant": completed_as_merchant,
        "total_spend": total_spend,
        "completed_as_driver": completed_as_driver,
        "avg_rating": round(avg_rating, 2),
        "account_age_days": account_age_days,
        "inspected_assets": len(inspected_assets),
        "virtually_vetted_assets": len(virtually_vetted_assets),
        "owned_assets": len(owned_assets),
        "vehicle_count": len(vehicles),
        "kyc_verified": user.kyc_verified if user else False,
        "verification_status": getattr(user, 'verification_status', 'pending') if user else 'pending',
        "identity_verified": getattr(user, 'identity_verified', False) if user else False,
        "guarantor_verified": getattr(user, 'guarantor_verified', False) if user else False,
    }


def compute_tier_for_role(role: str, stats: dict, user) -> str:
    """
    Compute the highest trust tier a user qualifies for.

    Tier mapping (corrected):
      Newbie  → Copper   — first real activity
      Copper  → Bronze   — active contributor
      Bronze  → Silver   — trusted core
      Silver  → Gold     — high velocity
      Gold    → Platinum — ecosystem anchor
      Diamond: top aspirational tier — no automatic path defined yet
    """
    age = stats["account_age_days"]
    rating = stats["avg_rating"]

    if role == "merchant":
        orders = stats["completed_as_merchant"]
        spend  = stats["total_spend"]
        kyc    = stats["kyc_verified"]

        if orders >= 500 and spend >= 12_000_000 and age >= 180:
            return "platinum"
        if orders >= 100 and spend >= 2_500_000 and age >= 60:
            return "gold"
        if orders >= 25 and spend >= 500_000:
            return "bronze"
        if orders >= 5 and spend >= 50_000 and kyc:
            return "copper"
        return "newbie"

    elif role in ("provider", "logistics"):
        inspected  = stats["inspected_assets"]
        vetted     = stats["virtually_vetted_assets"]
        vehicles   = stats["vehicle_count"]
        deliveries = stats["completed_as_driver"]

        # Storage path
        storage_tier = "newbie"
        if inspected > 0 or vetted > 0:
            if vetted >= 15 and stats.get("completed_as_merchant", 0) >= 250 and rating >= 4.85:
                storage_tier = "platinum"
            elif vetted >= 5 and rating >= 4.7:
                storage_tier = "gold"
            elif vetted >= 2 and rating >= 4.5:
                storage_tier = "bronze"
            elif inspected >= 1 and rating >= 4.2:
                storage_tier = "copper"

        # Fleet/Logistics path
        fleet_tier = "newbie"
        if vehicles > 0 or deliveries > 0:
            if deliveries >= 600 and rating >= 4.85 and vehicles >= 12:
                fleet_tier = "platinum"
            elif deliveries >= 150 and rating >= 4.7 and vehicles >= 5:
                fleet_tier = "gold"
            elif deliveries >= 40 and rating >= 4.5 and vehicles >= 2:
                fleet_tier = "bronze"
            elif deliveries >= 10 and rating >= 4.2 and stats["kyc_verified"]:
                fleet_tier = "copper"

        # Combined: take the higher of the two paths
        if TIER_ORDER.index(storage_tier) >= TIER_ORDER.index(fleet_tier):
            return storage_tier
        return fleet_tier

    elif role == "driver":
        runs      = stats["completed_as_driver"]
        verified  = stats["verification_status"] == "verified"
        identity  = stats["identity_verified"]
        guarantor = stats["guarantor_verified"]

        if runs >= 650 and rating >= 4.88 and age >= 180:
            return "platinum"
        if runs >= 200 and rating >= 4.75 and age >= 90 and verified:
            return "gold"
        if runs >= 50 and rating >= 4.6 and verified:
            return "bronze"
        if runs >= 10 and rating >= 4.3 and verified and identity and guarantor:
            return "copper"
        return "newbie"

    return "newbie"


async def evaluate_trust_tier(user_id: str, db: AsyncSession):
    """
    Compute and persist trust tier for a user.
    Call after: order delivered, rating submitted, KYC approved, vetting changed.
    """
    try:
        user = await db.get(User, user_id)
        if not user:
            return
        old_tier = user.trust_tier or "newbie"
        stats = await get_user_stats(user_id, db)
        new_tier = compute_tier_for_role(user.active_role, stats, user)

        if new_tier != old_tier and TIER_ORDER.index(new_tier) > TIER_ORDER.index(old_tier):
            await db.execute(
                update(User).where(User.id == user_id).values(
                    trust_tier=new_tier,
                    trust_tier_updated_at=datetime.now(timezone.utc)
                )
            )
            await db.commit()
            await notify_user(
                user_id,
                f"🎉 Tier Upgrade!",
                f"Congratulations! You've been upgraded to {TIER_LABELS[new_tier]} tier.",
                "/dashboard",
                db
            )
            logger.info(f"Trust tier upgraded: user={user_id} {old_tier}→{new_tier}")
    except Exception as e:
        logger.error(f"evaluate_trust_tier error for {user_id}: {e}")
