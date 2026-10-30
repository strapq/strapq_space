"""Add fleet storage units and tracking fields

Revision ID: c4f9a3b12e78
Revises: ba1f2a8343ef
Create Date: 2026-08-13 02:00:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'c4f9a3b12e78'
down_revision: Union[str, Sequence[str], None] = 'ba1f2a8343ef'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ASSETS TABLE
    op.add_column('assets', sa.Column('total_weight_kg', sa.Float(), nullable=True, server_default='0'))
    op.add_column('assets', sa.Column('volume_cbm', sa.Float(), nullable=True))
    op.add_column('assets', sa.Column('capacity_mt', sa.Float(), nullable=True))
    op.add_column('assets', sa.Column('allowed_items', sa.JSON(), nullable=True))
    op.add_column('assets', sa.Column('registration_number', sa.String(length=50), nullable=True))
    op.add_column('assets', sa.Column('vehicle_make', sa.String(length=100), nullable=True))
    op.add_column('assets', sa.Column('vehicle_model', sa.String(length=100), nullable=True))
    op.add_column('assets', sa.Column('vehicle_year', sa.Integer(), nullable=True))
    op.add_column('assets', sa.Column('last_service_date', sa.Date(), nullable=True))
    op.add_column('assets', sa.Column('next_service_due', sa.Date(), nullable=True))
    # USERS TABLE
    op.add_column('users', sa.Column('licence_number', sa.String(length=100), nullable=True))
    op.add_column('users', sa.Column('driver_licence_verified', sa.Boolean(), nullable=True, server_default='false'))
    op.add_column('users', sa.Column('identity_verified', sa.Boolean(), nullable=True, server_default='false'))
    # ORDERS TABLE
    op.add_column('orders', sa.Column('timeline_events', sa.JSON(), nullable=True))
    # WALLET_TRANSACTIONS
    try:
        op.add_column('wallet_transactions', sa.Column('balance_before', sa.Float(), nullable=True, server_default='0'))
    except Exception:
        pass
    try:
        op.add_column('wallet_transactions', sa.Column('status', sa.String(length=20), nullable=True, server_default='completed'))
    except Exception:
        pass


def downgrade() -> None:
    try:
        op.drop_column('wallet_transactions', 'status')
        op.drop_column('wallet_transactions', 'balance_before')
    except Exception:
        pass
    op.drop_column('orders', 'timeline_events')
    op.drop_column('users', 'identity_verified')
    op.drop_column('users', 'driver_licence_verified')
    op.drop_column('users', 'licence_number')
    op.drop_column('assets', 'next_service_due')
    op.drop_column('assets', 'last_service_date')
    op.drop_column('assets', 'vehicle_year')
    op.drop_column('assets', 'vehicle_model')
    op.drop_column('assets', 'vehicle_make')
    op.drop_column('assets', 'registration_number')
    op.drop_column('assets', 'allowed_items')
    op.drop_column('assets', 'capacity_mt')
    op.drop_column('assets', 'volume_cbm')
    op.drop_column('assets', 'total_weight_kg')
