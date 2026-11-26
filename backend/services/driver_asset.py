"""
Driver vehicle → delivery Asset sync (P0-6).

The matcher only offers jobs to drivers who own an *available* Asset whose type
is in DELIVERY_ASSET_TYPES, but driver onboarding only wrote vehicle fields on
the User row — so self-onboarded drivers could never be matched. Every write to
/api/driver/vehicle now upserts the driver's own vehicle Asset in the same
transaction. The caller commits.
"""
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models import Asset, User
from services.matching import DELIVERY_ASSET_TYPES


def _asset_name(user: User) -> str:
    label = " ".join(p for p in (user.vehicle_make, user.vehicle_model_name) if p) \
        or (user.vehicle_type or "vehicle").replace("_", " ").title()
    return f"{label} ({user.vehicle_plate})" if user.vehicle_plate else label


async def find_driver_asset(db: AsyncSession, user_id: str, *plates: str | None) -> Asset | None:
    """The driver's own vehicle asset: matched by plate, else their only delivery asset."""
    assets = (await db.execute(
        select(Asset).where(and_(
            Asset.owner_id == user_id,
            Asset.asset_type.in_(list(DELIVERY_ASSET_TYPES)),
        )).order_by(Asset.created_at)
    )).scalars().all()
    wanted = {p.upper().strip() for p in plates if p}
    for a in assets:
        if a.registration_number and a.registration_number.upper().strip() in wanted:
            return a
    return assets[0] if len(assets) == 1 else None


async def sync_driver_asset(db: AsyncSession, user: User, *, previous_plate: str | None = None) -> Asset:
    """
    Create or update the driver's vehicle Asset from the User's vehicle fields.
    `user` must already carry the new vehicle values. Does not commit.
    """
    asset = await find_driver_asset(db, user.id, user.vehicle_plate, previous_plate)
    if asset is None:
        asset = Asset(owner_id=user.id, status="available")
        db.add(asset)

    asset.name = _asset_name(user)
    asset.asset_type = user.vehicle_type
    asset.size_class = user.vehicle_size_class
    asset.wheeler_type = user.vehicle_wheels
    asset.seat_count = user.vehicle_seats
    asset.fuel_type = user.vehicle_fuel_type
    asset.registration_number = user.vehicle_plate
    asset.vehicle_make = user.vehicle_make or None
    asset.vehicle_model = user.vehicle_model_name or None
    asset.vehicle_year = user.vehicle_year
    if user.vehicle_photo_url:
        asset.photos = [user.vehicle_photo_url]
    if user.current_city and not asset.city:
        asset.city = user.current_city
    await db.flush()
    return asset
