"""delivery handover: per-recipient delivery codes + pickup item count

Revision ID: a7b8c9d0e1f2
Revises: f2a3b4c5d6e7
Create Date: 2026-10-31

- delivery_codes table (hashed + encrypted 6-digit code, attempts, expiry, lock)
- orders.recipient_user_id / recipient_email   (who receives the code)
- orders.pickup_driver_item_count / pickup_item_count / pickup_confirmed_by

Guarded so it is safe to re-run.
"""
from alembic import op
import sqlalchemy as sa

revision = 'a7b8c9d0e1f2'
down_revision = 'f2a3b4c5d6e7'
branch_labels = None
depends_on = None


ORDER_COLUMNS = [
    sa.Column('pickup_driver_item_count', sa.Integer(), nullable=True),
    sa.Column('pickup_item_count', sa.Integer(), nullable=True),
    sa.Column('pickup_confirmed_by', sa.String(36), nullable=True),
    sa.Column('recipient_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
    sa.Column('recipient_email', sa.String(255), nullable=True),
]


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())

    have = {c['name'] for c in insp.get_columns('orders')}
    for col in ORDER_COLUMNS:
        if col.name not in have:
            op.add_column('orders', col)

    if 'delivery_codes' not in insp.get_table_names():
        op.create_table(
            'delivery_codes',
            sa.Column('id', sa.String(36), primary_key=True),
            sa.Column('order_id', sa.String(36), sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
            sa.Column('recipient_user_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
            sa.Column('recipient_email', sa.String(255), nullable=True),
            sa.Column('recipient_name', sa.String(255), nullable=True),
            sa.Column('code_hash', sa.String(64), nullable=False),
            sa.Column('code_encrypted', sa.Text(), nullable=False),
            sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('locked_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index('ix_delivery_codes_order_id', 'delivery_codes', ['order_id'])
        op.create_index('ix_delivery_codes_recipient_user_id', 'delivery_codes', ['recipient_user_id'])


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    if 'delivery_codes' in insp.get_table_names():
        op.drop_index('ix_delivery_codes_recipient_user_id', table_name='delivery_codes')
        op.drop_index('ix_delivery_codes_order_id', table_name='delivery_codes')
        op.drop_table('delivery_codes')

    have = {c['name'] for c in insp.get_columns('orders')}
    for col in reversed(ORDER_COLUMNS):
        if col.name in have:
            op.drop_column('orders', col.name)
