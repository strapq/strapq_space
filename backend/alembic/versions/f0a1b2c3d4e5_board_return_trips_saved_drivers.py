"""Delivery board (later deliveries), 2-counter negotiation, My Drivers, return trips

Revision ID: f0a1b2c3d4e5
Revises: e5f6a7b8c9d0
Create Date: 2026-12-08

orders:             date_window_end, delivery_audience, target_driver_ids, return_trip_id (+index),
                    pickup_landmark, delivery_landmark
price_negotiations: merchant_counters, driver_counters
users:              social_links (public business page)
new tables:         saved_drivers, return_trips
Guarded / re-runnable; SQLite + Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = "f0a1b2c3d4e5"
down_revision = "e5f6a7b8c9d0"
branch_labels = None
depends_on = None

ORDER_COLUMNS = [
    sa.Column("date_window_end", sa.String(50), nullable=True),
    sa.Column("delivery_audience", sa.String(20), nullable=True, server_default="general"),
    sa.Column("target_driver_ids", sa.JSON(), nullable=True),
    sa.Column("return_trip_id", sa.String(36), nullable=True),
    sa.Column("pickup_landmark", sa.String(255), nullable=True),
    sa.Column("delivery_landmark", sa.String(255), nullable=True),
]
NEG_COLUMNS = [
    sa.Column("merchant_counters", sa.Integer(), nullable=True, server_default="0"),
    sa.Column("driver_counters", sa.Integer(), nullable=True, server_default="0"),
]
USER_COLUMNS = [sa.Column("social_links", sa.JSON(), nullable=True)]


def _add(insp, table, cols):
    have = {c["name"] for c in insp.get_columns(table)}
    for col in cols:
        if col.name not in have:
            op.add_column(table, col)


def upgrade():
    insp = sa.inspect(op.get_bind())
    _add(insp, "orders", ORDER_COLUMNS)
    _add(insp, "price_negotiations", NEG_COLUMNS)
    _add(insp, "users", USER_COLUMNS)
    if "ix_orders_return_trip_id" not in {i["name"] for i in insp.get_indexes("orders")}:
        op.create_index("ix_orders_return_trip_id", "orders", ["return_trip_id"])

    tables = set(insp.get_table_names())
    if "saved_drivers" not in tables:
        op.create_table(
            "saved_drivers",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("sender_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("driver_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("preferred_name", sa.String(100), nullable=False),
            sa.Column("last_order_id", sa.String(36), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("sender_id", "driver_id", name="uq_saved_driver"),
        )
        op.create_index("ix_saved_drivers_sender_id", "saved_drivers", ["sender_id"])
        op.create_index("ix_saved_drivers_driver_id", "saved_drivers", ["driver_id"])

    if "return_trips" not in tables:
        op.create_table(
            "return_trips",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("driver_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("asset_id", sa.String(36), nullable=True),
            sa.Column("vehicle_type", sa.String(50), nullable=False),
            sa.Column("vehicle_wheels", sa.Integer(), nullable=True),
            sa.Column("origin_city", sa.String(100), nullable=True),
            sa.Column("origin_state", sa.String(100), nullable=False),
            sa.Column("destination_city", sa.String(100), nullable=True),
            sa.Column("destination_state", sa.String(100), nullable=False),
            sa.Column("cargo_types", sa.JSON(), nullable=True),
            sa.Column("depart_date", sa.String(20), nullable=False),
            sa.Column("depart_time", sa.String(20), nullable=True),
            sa.Column("price", sa.Numeric(14, 2), nullable=True),
            sa.Column("capacity_note", sa.String(255), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="open"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
        for col in ("driver_id", "origin_state", "destination_state", "status", "created_at"):
            op.create_index(f"ix_return_trips_{col}", "return_trips", [col])


def downgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())
    for t in ("return_trips", "saved_drivers"):
        if t in tables:
            op.drop_table(t)
    if "ix_orders_return_trip_id" in {i["name"] for i in insp.get_indexes("orders")}:
        op.drop_index("ix_orders_return_trip_id", table_name="orders")
    for table, cols in (("users", USER_COLUMNS), ("price_negotiations", NEG_COLUMNS), ("orders", ORDER_COLUMNS)):
        have = {c["name"] for c in insp.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for col in cols:
                if col.name in have:
                    batch.drop_column(col.name)
