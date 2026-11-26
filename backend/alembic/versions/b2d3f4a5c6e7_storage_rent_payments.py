"""storage rent paid through strapQ (renter fee)

Revision ID: b2d3f4a5c6e7
Revises: a1c2e3f4b5d6
Create Date: 2026-11-16

storage_requests: billing_period, rent_per_period, platform_fee_rate, paid_until,
total_rent_paid, total_fees_paid, last_paid_at (services/storage_rent.py).
Guarded / re-runnable; SQLite + Postgres.
"""
from alembic import op
import sqlalchemy as sa

revision = 'b2d3f4a5c6e7'
down_revision = 'a1c2e3f4b5d6'
branch_labels = None
depends_on = None

COLUMNS = [
    ("billing_period", lambda: sa.Column("billing_period", sa.String(10), nullable=True, server_default="monthly")),
    ("rent_per_period", lambda: sa.Column("rent_per_period", sa.Numeric(14, 2), nullable=True)),
    ("platform_fee_rate", lambda: sa.Column("platform_fee_rate", sa.Numeric(6, 4), nullable=True)),
    ("paid_until", lambda: sa.Column("paid_until", sa.DateTime(timezone=True), nullable=True)),
    ("total_rent_paid", lambda: sa.Column("total_rent_paid", sa.Numeric(14, 2), nullable=True, server_default="0")),
    ("total_fees_paid", lambda: sa.Column("total_fees_paid", sa.Numeric(14, 2), nullable=True, server_default="0")),
    ("last_paid_at", lambda: sa.Column("last_paid_at", sa.DateTime(timezone=True), nullable=True)),
]


def _cols():
    insp = sa.inspect(op.get_bind())
    if "storage_requests" not in insp.get_table_names():
        return None
    return {c["name"] for c in insp.get_columns("storage_requests")}


def upgrade():
    have = _cols()
    if have is None:
        return
    for name, make in COLUMNS:
        if name not in have:
            op.add_column("storage_requests", make())


def downgrade():
    have = _cols() or set()
    for name, _ in reversed(COLUMNS):
        if name in have:
            op.drop_column("storage_requests", name)

