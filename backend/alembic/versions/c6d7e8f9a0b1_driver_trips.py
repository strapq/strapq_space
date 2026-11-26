"""create driver_trips

Revision ID: c6d7e8f9a0b1
Revises: b5c6d7e8f9a0
Create Date: 2026-11-09

DriverTrip (models.py) was only ever created by Base.metadata.create_all in
development. No migration created it, so a production database built purely
from `alembic upgrade head` failed on job accept (job_claim) and delivery
completion. Guarded / re-runnable: skipped if the table already exists.
"""
from alembic import op
import sqlalchemy as sa

revision = 'c6d7e8f9a0b1'
down_revision = 'b5c6d7e8f9a0'
branch_labels = None
depends_on = None

MONEY = sa.Numeric(14, 2)


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade():
    if "driver_trips" in _tables():
        return
    op.create_table(
        "driver_trips",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("driver_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=True, server_default="started"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(255), nullable=True),
        sa.Column("pickup_lat", sa.Float(), nullable=True),
        sa.Column("pickup_lng", sa.Float(), nullable=True),
        sa.Column("dropoff_lat", sa.Float(), nullable=True),
        sa.Column("dropoff_lng", sa.Float(), nullable=True),
        sa.Column("distance_km", sa.Float(), nullable=True),
        sa.Column("duration_minutes", sa.Float(), nullable=True),
        sa.Column("earnings", MONEY, nullable=True, server_default="0"),
        sa.Column("commission_deducted", MONEY, nullable=True, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_driver_trips_driver_id", "driver_trips", ["driver_id"])
    op.create_index("ix_driver_trips_order_id", "driver_trips", ["order_id"])
    op.create_index("idx_trip_driver_status", "driver_trips", ["driver_id", "status"])
    op.create_index("idx_trip_driver_date", "driver_trips", ["driver_id", "started_at"])


def downgrade():
    if "driver_trips" in _tables():
        op.drop_table("driver_trips")
