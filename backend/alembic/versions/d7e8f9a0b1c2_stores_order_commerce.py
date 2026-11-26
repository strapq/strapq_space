"""stores + order commerce fields

Revision ID: d7e8f9a0b1c2
Revises: c6d7e8f9a0b1
Create Date: 2026-11-09

- stores: pickup locations / marketplace sub-vendors (models.Store)
- orders.vehicle_type, source, store_id, external_order_id, meta
- backfill: one store per existing ecommerce_vendors row (keyed by vendor_id)

Guarded / re-runnable; works on SQLite (local) and Postgres (Supabase).
"""
import uuid
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = 'd7e8f9a0b1c2'
down_revision = 'c6d7e8f9a0b1'
branch_labels = None
depends_on = None


def _insp():
    return sa.inspect(op.get_bind())


def _tables():
    return set(_insp().get_table_names())


def _cols(table):
    return {c["name"] for c in _insp().get_columns(table)}


def _indexes(table):
    return {i["name"] for i in _insp().get_indexes(table)}


def _is_pg():
    return op.get_bind().dialect.name == "postgresql"


def upgrade():
    if "stores" not in _tables():
        op.create_table(
            "stores",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("account_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("external_id", sa.String(100), nullable=True),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("contact_name", sa.String(200), nullable=True),
            sa.Column("phone", sa.String(30), nullable=True),
            sa.Column("email", sa.String(255), nullable=True),
            sa.Column("pickup_address", sa.String(500), nullable=True),
            sa.Column("pickup_city", sa.String(100), nullable=True),
            sa.Column("pickup_state", sa.String(100), nullable=True),
            sa.Column("pickup_lat", sa.Float(), nullable=True),
            sa.Column("pickup_lng", sa.Float(), nullable=True),
            sa.Column("is_default", sa.Boolean(), nullable=True, server_default=sa.false()),
            sa.Column("status", sa.String(20), nullable=True, server_default="active"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("account_id", "external_id", name="uq_store_account_external"),
        )
        op.create_index("ix_stores_account_id", "stores", ["account_id"])

    cols = _cols("orders")
    if "vehicle_type" not in cols:
        op.add_column("orders", sa.Column("vehicle_type", sa.String(50), nullable=True))
    if "source" not in cols:
        op.add_column("orders", sa.Column("source", sa.String(20), nullable=True, server_default="web"))
    if "store_id" not in cols:
        op.add_column("orders", sa.Column("store_id", sa.String(36), nullable=True))
        if _is_pg():
            op.create_foreign_key("fk_orders_store_id", "orders", "stores", ["store_id"], ["id"], ondelete="SET NULL")
    if "external_order_id" not in cols:
        op.add_column("orders", sa.Column("external_order_id", sa.String(100), nullable=True))
    if "meta" not in cols:
        op.add_column("orders", sa.Column("meta", sa.JSON(), nullable=True))

    idx = _indexes("orders")
    if "ix_orders_store_id" not in idx:
        op.create_index("ix_orders_store_id", "orders", ["store_id"])
    if "ix_orders_external_order_id" not in idx:
        op.create_index("ix_orders_external_order_id", "orders", ["external_order_id"])

    # Backfill stores from legacy marketplace vendors
    if "ecommerce_vendors" in _tables() and "ecommerce_integrations" in _tables():
        bind = op.get_bind()
        rows = bind.execute(sa.text(
            "SELECT v.vendor_id, v.vendor_name, v.pickup_address, v.pickup_city, v.pickup_state, "
            "v.pickup_lat, v.pickup_lng, v.pickup_phone, i.user_id "
            "FROM ecommerce_vendors v JOIN ecommerce_integrations i ON i.id = v.integration_id"
        )).fetchall()
        existing = {
            (r[0], r[1]) for r in bind.execute(sa.text("SELECT account_id, external_id FROM stores")).fetchall()
        }
        now = datetime.now(timezone.utc)
        for r in rows:
            key = (r.user_id, r.vendor_id)
            if not r.user_id or key in existing:
                continue
            existing.add(key)
            bind.execute(sa.text(
                "INSERT INTO stores (id, account_id, external_id, name, phone, pickup_address, pickup_city, "
                "pickup_state, pickup_lat, pickup_lng, is_default, status, created_at, updated_at) "
                "VALUES (:id, :acc, :ext, :name, :phone, :addr, :city, :state, :lat, :lng, :dflt, 'active', :now, :now)"
            ), dict(id=str(uuid.uuid4()), acc=r.user_id, ext=r.vendor_id, name=r.vendor_name or r.vendor_id,
                    phone=r.pickup_phone, addr=r.pickup_address, city=r.pickup_city, state=r.pickup_state,
                    lat=r.pickup_lat, lng=r.pickup_lng, dflt=False, now=now))


def downgrade():
    idx = _indexes("orders")
    for name in ("ix_orders_external_order_id", "ix_orders_store_id"):
        if name in idx:
            op.drop_index(name, table_name="orders")
    cols = _cols("orders")
    if "store_id" in cols and _is_pg():
        op.drop_constraint("fk_orders_store_id", "orders", type_="foreignkey")
    for col in ("meta", "external_order_id", "store_id", "source", "vehicle_type"):
        if col in cols:
            op.drop_column("orders", col)
    if "stores" in _tables():
        op.drop_table("stores")
