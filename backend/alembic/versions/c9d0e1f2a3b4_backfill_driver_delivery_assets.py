"""backfill delivery assets for onboarded drivers

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-10-31

P0-6: drivers who completed vehicle onboarding before the driver→Asset sync
existed have no delivery Asset, so the matcher never offers them jobs. Create
one per such driver from their User vehicle fields. Idempotent: skips any driver
who already owns a delivery-type asset. Downgrade is a no-op (rows may since
have been edited/used by orders).
"""
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = 'c9d0e1f2a3b4'
down_revision = 'b8c9d0e1f2a3'
branch_labels = None
depends_on = None

# Frozen copy of services.matching.DELIVERY_ASSET_TYPES at time of writing
DELIVERY_TYPES = ("truck", "minivan", "bike", "drone", "tanker", "car", "van", "bus",
                  "bicycle", "motorcycle", "tricycle", "reefer_truck")


def upgrade() -> None:
    bind = op.get_bind()
    types_sql = ", ".join(f"'{t}'" for t in DELIVERY_TYPES)
    drivers = bind.execute(sa.text(f"""
        SELECT u.id, u.vehicle_type, u.vehicle_size_class, u.vehicle_wheels, u.vehicle_seats,
               u.vehicle_plate, u.vehicle_make, u.vehicle_model_name, u.vehicle_year,
               u.vehicle_photo_url, u.current_city
        FROM users u
        WHERE u.driver_onboarding_complete = :yes
          AND u.vehicle_type IN ({types_sql})
          AND NOT EXISTS (
              SELECT 1 FROM assets a
              WHERE a.owner_id = u.id AND a.asset_type IN ({types_sql})
          )
    """), {"yes": True}).mappings().all()

    if not drivers:
        return

    assets = sa.table(
        'assets',
        sa.column('id', sa.String), sa.column('owner_id', sa.String),
        sa.column('name', sa.String), sa.column('asset_type', sa.String),
        sa.column('status', sa.String), sa.column('size_class', sa.String),
        sa.column('wheeler_type', sa.Integer), sa.column('seat_count', sa.Integer),
        sa.column('registration_number', sa.String), sa.column('vehicle_make', sa.String),
        sa.column('vehicle_model', sa.String), sa.column('vehicle_year', sa.Integer),
        sa.column('city', sa.String), sa.column('photos', sa.JSON),
        sa.column('features', sa.JSON), sa.column('allowed_items', sa.JSON),
        sa.column('created_at', sa.DateTime(timezone=True)),
    )
    now = datetime.now(timezone.utc)
    rows = []
    for d in drivers:
        label = " ".join(p for p in (d["vehicle_make"], d["vehicle_model_name"]) if p) \
            or d["vehicle_type"].replace("_", " ").title()
        rows.append({
            "id": str(uuid.uuid4()), "owner_id": d["id"],
            "name": f"{label} ({d['vehicle_plate']})" if d["vehicle_plate"] else label,
            "asset_type": d["vehicle_type"], "status": "available",
            "size_class": d["vehicle_size_class"], "wheeler_type": d["vehicle_wheels"],
            "seat_count": d["vehicle_seats"], "registration_number": d["vehicle_plate"],
            "vehicle_make": d["vehicle_make"] or None, "vehicle_model": d["vehicle_model_name"] or None,
            "vehicle_year": d["vehicle_year"], "city": d["current_city"],
            "photos": [d["vehicle_photo_url"]] if d["vehicle_photo_url"] else [],
            "features": [], "allowed_items": [], "created_at": now,
        })
    op.bulk_insert(assets, rows)
    print(f"[c9d0e1f2a3b4] created delivery assets for {len(rows)} onboarded driver(s)")


def downgrade() -> None:
    pass
