"""recipient tracker link + 'recipient is the sender' flag

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-11-23

orders: recipient_is_sender, recipient_track_token (unique), recipient_track_attempts,
        recipient_track_locked_until  (services/recipient_tracker.py)
Guarded / re-runnable; SQLite + Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None

COLUMNS = [
    sa.Column("recipient_is_sender", sa.Boolean(), nullable=True),
    sa.Column("recipient_track_token", sa.String(64), nullable=True),
    sa.Column("recipient_track_attempts", sa.Integer(), nullable=True, server_default="0"),
    sa.Column("recipient_track_locked_until", sa.DateTime(timezone=True), nullable=True),
]
INDEX = "ix_orders_recipient_track_token"


def upgrade():
    insp = sa.inspect(op.get_bind())
    have = {c["name"] for c in insp.get_columns("orders")}
    for col in COLUMNS:
        if col.name not in have:
            op.add_column("orders", col)
    if INDEX not in {i["name"] for i in insp.get_indexes("orders")}:
        op.create_index(INDEX, "orders", ["recipient_track_token"], unique=True)


def downgrade():
    insp = sa.inspect(op.get_bind())
    if INDEX in {i["name"] for i in insp.get_indexes("orders")}:
        op.drop_index(INDEX, table_name="orders")
    have = {c["name"] for c in insp.get_columns("orders")}
    with op.batch_alter_table("orders") as batch:
        for col in COLUMNS:
            if col.name in have:
                batch.drop_column(col.name)

