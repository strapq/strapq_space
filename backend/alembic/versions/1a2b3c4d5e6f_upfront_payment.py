"""Upfront payment (driver-requested % before pickup) + truck body type

Revision ID: 1a2b3c4d5e6f
Revises: f0a1b2c3d4e5
Create Date: 2026-12-11

orders:             upfront_percent, upfront_amount, upfront_paid_at
price_negotiations: upfront_percent (what the driver asked with their price)
return_trips:       upfront_percent
users:              vehicle_body_type (trucks: open | closed)
Guarded / re-runnable; SQLite + Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = "1a2b3c4d5e6f"
down_revision = "f0a1b2c3d4e5"
branch_labels = None
depends_on = None


def _columns():
    # fresh Column objects per call (a Column can only be attached to one table)
    return {
        "orders": [
            sa.Column("upfront_percent", sa.Integer(), nullable=True),
            sa.Column("upfront_amount", sa.Numeric(14, 2), nullable=True),
            sa.Column("upfront_paid_at", sa.DateTime(timezone=True), nullable=True),
        ],
        "price_negotiations": [sa.Column("upfront_percent", sa.Integer(), nullable=True)],
        "return_trips": [sa.Column("upfront_percent", sa.Integer(), nullable=True)],
        "users": [sa.Column("vehicle_body_type", sa.String(20), nullable=True)],
    }


def upgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())
    for table, cols in _columns().items():
        if table not in tables:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        for col in cols:
            if col.name not in have:
                op.add_column(table, col)


def downgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())
    for table, cols in _columns().items():
        if table not in tables:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for col in cols:
                if col.name in have:
                    batch.drop_column(col.name)
