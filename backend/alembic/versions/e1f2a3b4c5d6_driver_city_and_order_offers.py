"""driver current city + order_offers (top-3 rolling dispatch)

Revision ID: e1f2a3b4c5d6
Revises: d5e6f7a8b9c0
Create Date: 2026-10-27

- users.current_city / users.current_city_key: reverse-geocoded city set when a
  driver goes "available" or starts a "new trip". Matching filters on the key.
- order_offers: one row per (order, driver) offer. Replaces the JSON
  `orders.assigned_assets.contains()` lookups (invalid on Postgres JSON) and lets
  the dispatcher keep exactly 3 live offers per order, refilling on rejection.

Guarded so it is safe to re-run against databases where create_all() already
created the table.
"""
from alembic import op
import sqlalchemy as sa

revision = 'e1f2a3b4c5d6'
down_revision = 'd5e6f7a8b9c0'
branch_labels = None
depends_on = None


USER_COLUMNS = [
    sa.Column('current_city', sa.String(100), nullable=True),
    sa.Column('current_city_key', sa.String(100), nullable=True),
]


def _inspector():
    return sa.inspect(op.get_bind())


def upgrade() -> None:
    insp = _inspector()

    have = {c['name'] for c in insp.get_columns('users')}
    for col in USER_COLUMNS:
        if col.name not in have:
            op.add_column('users', col)

    user_indexes = {ix['name'] for ix in insp.get_indexes('users')}
    if 'ix_users_current_city_key' not in user_indexes:
        op.create_index('ix_users_current_city_key', 'users', ['current_city_key'])

    if 'order_offers' not in insp.get_table_names():
        op.create_table(
            'order_offers',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('order_id', sa.String(36), sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
            sa.Column('driver_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('asset_id', sa.String(36), nullable=True),
            sa.Column('status', sa.String(20), nullable=False, server_default='offered'),
            sa.Column('rank', sa.Integer(), nullable=True),
            sa.Column('score', sa.Float(), nullable=True),
            sa.Column('distance_km', sa.Float(), nullable=True),
            sa.Column('eta_minutes', sa.Integer(), nullable=True),
            sa.Column('reason', sa.String(255), nullable=True),
            sa.Column('offered_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('responded_at', sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint('order_id', 'driver_id', name='uq_offer_order_driver'),
        )
        op.create_index('ix_order_offers_order_id', 'order_offers', ['order_id'])
        op.create_index('ix_order_offers_driver_id', 'order_offers', ['driver_id'])
        op.create_index('idx_offer_order_status', 'order_offers', ['order_id', 'status'])
        op.create_index('idx_offer_driver_status', 'order_offers', ['driver_id', 'status'])


def downgrade() -> None:
    insp = _inspector()
    if 'order_offers' in insp.get_table_names():
        op.drop_table('order_offers')

    user_indexes = {ix['name'] for ix in insp.get_indexes('users')}
    if 'ix_users_current_city_key' in user_indexes:
        op.drop_index('ix_users_current_city_key', table_name='users')

    have = {c['name'] for c in insp.get_columns('users')}
    for col in reversed(USER_COLUMNS):
        if col.name in have:
            op.drop_column('users', col.name)
