"""business profile, driver live-status and instant-order columns

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-10-04

These columns were added to models.py without a migration. Because server.py's
create_all() never ALTERs existing tables, any query touching them crashed
(e.g. registration returned 500). Guarded so it is safe to re-run.
"""
from alembic import op
import sqlalchemy as sa

revision = 'd5e6f7a8b9c0'
down_revision = 'c4d5e6f7a8b9'
branch_labels = None
depends_on = None


COLUMNS = {
    'users': [
        # Business profile
        sa.Column('employee_count', sa.String(20), nullable=True),
        sa.Column('annual_shipment_volume', sa.String(30), nullable=True),
        sa.Column('average_order_weight_kg', sa.Float(), nullable=True),
        sa.Column('industry_vertical', sa.String(50), nullable=True),
        sa.Column('certifications', sa.JSON(), nullable=True),
        sa.Column('operating_hours', sa.String(30), nullable=True),
        sa.Column('service_level_expectation', sa.String(20), nullable=True),
        # Driver live status
        sa.Column('driver_status', sa.String(20), server_default='offline', nullable=True),
        sa.Column('current_lat', sa.Float(), nullable=True),
        sa.Column('current_lng', sa.Float(), nullable=True),
        sa.Column('last_location_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('total_trips', sa.Integer(), server_default='0', nullable=True),
        sa.Column('total_distance_km', sa.Float(), server_default='0', nullable=True),
    ],
    'orders': [
        sa.Column('is_instant', sa.Boolean(), server_default=sa.true(), nullable=True),
    ],
}


def _existing(table: str) -> set:
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    for table, cols in COLUMNS.items():
        have = _existing(table)
        for col in cols:
            if col.name not in have:
                op.add_column(table, col)


def downgrade() -> None:
    for table, cols in COLUMNS.items():
        have = _existing(table)
        for col in reversed(cols):
            if col.name in have:
                op.drop_column(table, col.name)
