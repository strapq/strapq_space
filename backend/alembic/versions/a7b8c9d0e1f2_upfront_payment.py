"""Upfront payment: driver-requested % paid before pickup

Revision ID: a7b8c9d0e1f2
Revises: f0a1b2c3d4e5
Create Date: 2026-12-11

orders:             upfront_percent, upfront_amount, upfront_paid_at
price_negotiations: upfront_percent (what the driver asked with their price)
return_trips:       upfront_percent
Guarded / re-runnable; SQLite + Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = "a7b8c9d0e1f2"
down_revision = "f0a1b2c3d4e5"
branch_labels = None
depends_on = None

COLUMNS = {
    "orders": [
        sa.Column("upfront_percent", sa.Integer(), nullable=True),
        sa.Column("upfront_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("upfront_paid_at", sa.DateTime(timezone=True), nullable=True),
    ],
    "price_negotiations": [sa.Column("upfront_percent", sa.Integer(), nullable=True)],
    "return_trips": [sa.Column("upfront_percent", sa.Integer(), nullable=True)],
}


def upgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())
    for table, cols in COLUMNS.items():
        if table not in tables:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        for col in cols:
            if col.name not in have:
                op.add_column(table, col.copy())


def downgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())
    for table, cols in COLUMNS.items():
        if table not in tables:
            continue
        have = {c["name"] for c in insp.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for col in cols:
                if col.name in have:
                    batch.drop_column(col.name)
