"""storage listings: requests, subscriptions, monthly price

Revision ID: f9a0b1c2d3e4
Revises: e8f9a0b1c2d3
Create Date: 2026-11-11

- assets.price_per_month: whole-space monthly price for storage listings
- storage_requests:      businesses asking a storage owner for space (models.StorageRequest)
- storage_subscriptions: per-listing billing state (models.StorageSubscription)
- independent drivers' wallet reserve aligned with DRIVER_MIN_WALLET_BALANCE (₦300 -> ₦100)

Guarded / re-runnable; works on SQLite (local) and Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = 'f9a0b1c2d3e4'
down_revision = 'e8f9a0b1c2d3'
branch_labels = None
depends_on = None

MONEY = sa.Numeric(14, 2)


def _insp():
    return sa.inspect(op.get_bind())


def _tables():
    return set(_insp().get_table_names())


def _cols(table):
    return {c["name"] for c in _insp().get_columns(table)}


def _indexes(table):
    return {i["name"] for i in _insp().get_indexes(table)}


def upgrade():
    if "assets" in _tables() and "price_per_month" not in _cols("assets"):
        op.add_column("assets", sa.Column("price_per_month", MONEY, nullable=True))

    if "storage_requests" not in _tables():
        op.create_table(
            "storage_requests",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("asset_id", sa.String(36), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False),
            sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("requester_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("space_sqm", sa.Float(), nullable=True),
            sa.Column("start_date", sa.Date(), nullable=True),
            sa.Column("duration_months", sa.Integer(), nullable=True),
            sa.Column("goods_description", sa.String(500), nullable=False),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("contact_phone", sa.String(30), nullable=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("decline_reason", sa.String(255), nullable=True),
            sa.Column("charged_amount", MONEY, nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        )
    idx = _indexes("storage_requests")
    for name, cols in (
        ("ix_storage_requests_asset_id", ["asset_id"]),
        ("ix_storage_requests_owner_id", ["owner_id"]),
        ("ix_storage_requests_requester_id", ["requester_id"]),
        ("ix_storage_requests_status", ["status"]),
        ("idx_storage_request_owner_status", ["owner_id", "status"]),
    ):
        if name not in idx:
            op.create_index(name, "storage_requests", cols)

    if "storage_subscriptions" not in _tables():
        op.create_table(
            "storage_subscriptions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("asset_id", sa.String(36), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, unique=True),
            sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("first_customer_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("free_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("paid_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_fee", MONEY, nullable=True),
            sa.Column("last_paid_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("total_paid", MONEY, nullable=True, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "ix_storage_subscriptions_owner_id" not in _indexes("storage_subscriptions"):
        op.create_index("ix_storage_subscriptions_owner_id", "storage_subscriptions", ["owner_id"])

    # Independent drivers registered with a ₦300 reserve; the launch rule is ₦100.
    if "users" in _tables() and {"wallet_type", "min_wallet_balance"} <= _cols("users"):
        op.execute(sa.text(
            "UPDATE users SET min_wallet_balance = 100 "
            "WHERE wallet_type = 'dva_independent' AND min_wallet_balance = 300"
        ))


def downgrade():
    for table in ("storage_subscriptions", "storage_requests"):
        if table in _tables():
            op.drop_table(table)
    if "assets" in _tables() and "price_per_month" in _cols("assets"):
        op.drop_column("assets", "price_per_month")

