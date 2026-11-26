"""radius-based driver search + multi-select vehicle types

Revision ID: c3e4f5a6b7d8
Revises: b2d3f4a5c6e7
Create Date: 2026-11-16

- orders.vehicle_types (JSON): any of these vehicle types may take the job.
- ix_users_driver_geo (driver_status, current_lat, current_lng): serves the bounding-box
  pre-filter of the expanding-radius search (services/matching.search_drivers).
Guarded / re-runnable; SQLite + Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = 'c3e4f5a6b7d8'
down_revision = 'b2d3f4a5c6e7'
branch_labels = None
depends_on = None

INDEX = "ix_users_driver_geo"


def upgrade():
    insp = sa.inspect(op.get_bind())
    if "vehicle_types" not in {c["name"] for c in insp.get_columns("orders")}:
        op.add_column("orders", sa.Column("vehicle_types", sa.JSON(), nullable=True))
    if INDEX not in {i["name"] for i in insp.get_indexes("users")}:
        op.create_index(INDEX, "users", ["driver_status", "current_lat", "current_lng"])


def downgrade():
    insp = sa.inspect(op.get_bind())
    if INDEX in {i["name"] for i in insp.get_indexes("users")}:
        op.drop_index(INDEX, table_name="users")
    if "vehicle_types" in {c["name"] for c in insp.get_columns("orders")}:
        with op.batch_alter_table("orders") as batch:
            batch.drop_column("vehicle_types")

