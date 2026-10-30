"""vehicle size class (micro..xx_large), wheels and seats

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-10-27

- assets.size_class / assets.seat_count        (fleet vehicles; wheels stay in wheeler_type)
- users.vehicle_size_class / vehicle_wheels / vehicle_seats   (driver's own vehicle)
- orders.vehicle_size / orders.min_seats       (optional matching requirements)

Existing rows are backfilled from wheel count or vehicle type using the same
rules as services/vehicle_class.py. Guarded so it is safe to re-run.
"""
from alembic import op
import sqlalchemy as sa

revision = 'f2a3b4c5d6e7'
down_revision = 'e1f2a3b4c5d6'
branch_labels = None
depends_on = None


NEW_COLUMNS = {
    'assets': [
        sa.Column('size_class', sa.String(20), nullable=True),
        sa.Column('seat_count', sa.Integer(), nullable=True),
    ],
    'users': [
        sa.Column('vehicle_size_class', sa.String(20), nullable=True),
        sa.Column('vehicle_wheels', sa.Integer(), nullable=True),
        sa.Column('vehicle_seats', sa.Integer(), nullable=True),
    ],
    'orders': [
        sa.Column('vehicle_size', sa.String(20), nullable=True),
        sa.Column('min_seats', sa.Integer(), nullable=True),
    ],
}

# Mirrors services/vehicle_class.TYPE_DEFAULTS
TYPE_SQL = """
    CASE {col}
        WHEN 'bicycle' THEN 'micro' WHEN 'bike' THEN 'micro'
        WHEN 'motorcycle' THEN 'micro' WHEN 'tricycle' THEN 'micro'
        WHEN 'car' THEN 'medium' WHEN 'minivan' THEN 'medium'
        WHEN 'van' THEN 'large'
        WHEN 'bus' THEN 'x_large' WHEN 'truck' THEN 'x_large' WHEN 'reefer_truck' THEN 'x_large'
        WHEN 'tanker' THEN 'xx_large'
        ELSE NULL
    END
"""

WHEELS_SQL = """
    CASE
        WHEN {w} <= 3 THEN 'micro'
        WHEN {w} = 4 THEN (CASE WHEN {t} = 'van' THEN 'large' ELSE 'medium' END)
        WHEN {w} <= 8 THEN 'x_large'
        ELSE 'xx_large'
    END
"""


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table, cols in NEW_COLUMNS.items():
        have = {c['name'] for c in insp.get_columns(table)}
        for col in cols:
            if col.name not in have:
                op.add_column(table, col)

    asset_indexes = {ix['name'] for ix in insp.get_indexes('assets')}
    if 'ix_assets_size_class' not in asset_indexes:
        op.create_index('ix_assets_size_class', 'assets', ['size_class'])

    # ── Backfill ──
    op.execute(
        "UPDATE assets SET size_class = "
        + WHEELS_SQL.format(w='wheeler_type', t='asset_type')
        + " WHERE size_class IS NULL AND wheeler_type IS NOT NULL"
    )
    op.execute(
        "UPDATE assets SET size_class = "
        + TYPE_SQL.format(col='asset_type')
        + " WHERE size_class IS NULL"
    )
    op.execute(
        "UPDATE users SET vehicle_size_class = "
        + TYPE_SQL.format(col='vehicle_type')
        + " WHERE vehicle_size_class IS NULL AND vehicle_type IS NOT NULL"
    )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    asset_indexes = {ix['name'] for ix in insp.get_indexes('assets')}
    if 'ix_assets_size_class' in asset_indexes:
        op.drop_index('ix_assets_size_class', table_name='assets')

    for table, cols in NEW_COLUMNS.items():
        have = {c['name'] for c in insp.get_columns(table)}
        for col in reversed(cols):
            if col.name in have:
                op.drop_column(table, col.name)
