"""dva_wallet_commission_verification_negotiation

Revision ID: f5a8d2e16b49
Revises: e8f2c1d94a37
Create Date: 2026-08-19 08:00:00

Adds:
- User: DVA fields, debt tracking, personal bank, verification docs,
         managed driver invitation, selfie/liveness, wallet type
- Order: payment_method, payment_bearer, commission tracking, settlement window
- New table: price_negotiations
"""
from alembic import op
import sqlalchemy as sa

revision = 'f5a8d2e16b49'
down_revision = 'e8f2c1d94a37'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── USER: Identity verification documents (admin-reviewed) ──
    op.add_column('users', sa.Column('director_name', sa.String(255), nullable=True))
    op.add_column('users', sa.Column('nin_number', sa.String(20), nullable=True))
    op.add_column('users', sa.Column('nin_doc_url', sa.String(500), nullable=True))
    op.add_column('users', sa.Column('cac_number', sa.String(50), nullable=True))
    op.add_column('users', sa.Column('selfie_photo_url', sa.String(500), nullable=True))
    op.add_column('users', sa.Column('selfie_verified_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('selfie_liveness_passed', sa.Boolean(), server_default='false', nullable=False))

    # Verification review tracking
    op.add_column('users', sa.Column('verification_submitted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('verification_reviewed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('verification_reviewed_by', sa.String(36), nullable=True))
    op.add_column('users', sa.Column('verification_reject_reason', sa.Text(), nullable=True))

    # ── USER: Managed driver invitation ──
    op.add_column('users', sa.Column('invited_by_provider_id', sa.String(36), nullable=True))
    op.add_column('users', sa.Column('fleet_id', sa.String(20), nullable=True))
    op.add_column('users', sa.Column('invitation_token', sa.String(64), nullable=True))
    op.add_column('users', sa.Column('invitation_accepted', sa.Boolean(), server_default='false', nullable=False))

    # ── USER: DVA (Dedicated Virtual Account) ──
    op.add_column('users', sa.Column('wallet_type', sa.String(20), server_default='standard', nullable=False))
    op.add_column('users', sa.Column('dva_bank_name', sa.String(100), nullable=True))
    op.add_column('users', sa.Column('dva_account_number', sa.String(20), nullable=True))
    op.add_column('users', sa.Column('dva_account_name', sa.String(255), nullable=True))
    op.add_column('users', sa.Column('paystack_customer_code', sa.String(50), nullable=True))
    op.add_column('users', sa.Column('paystack_dva_id', sa.String(50), nullable=True))

    # ── USER: Wallet minimum balance & debt tracking ──
    op.add_column('users', sa.Column('min_wallet_balance', sa.Float(), server_default='0', nullable=False))
    op.add_column('users', sa.Column('current_debt', sa.Float(), server_default='0', nullable=False))
    op.add_column('users', sa.Column('max_debt_allowed', sa.Float(), server_default='0', nullable=False))
    op.add_column('users', sa.Column('debt_blocked', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('users', sa.Column('last_debt_at', sa.DateTime(timezone=True), nullable=True))

    # ── USER: Personal bank account for withdrawals ──
    op.add_column('users', sa.Column('bank_name', sa.String(100), nullable=True))
    op.add_column('users', sa.Column('bank_account_number', sa.String(20), nullable=True))
    op.add_column('users', sa.Column('bank_account_name', sa.String(255), nullable=True))
    op.add_column('users', sa.Column('bank_code', sa.String(10), nullable=True))
    op.add_column('users', sa.Column('paystack_recipient_code', sa.String(50), nullable=True))

    # ── ORDER: Payment method & bearer ──
    op.add_column('orders', sa.Column('payment_method', sa.String(20), server_default='online', nullable=False))
    op.add_column('orders', sa.Column('payment_bearer', sa.String(20), server_default='merchant', nullable=False))

    # ── ORDER: Commission tracking ──
    op.add_column('orders', sa.Column('commission_amount', sa.Float(), server_default='0', nullable=False))
    op.add_column('orders', sa.Column('commission_rate', sa.Float(), server_default='0.02', nullable=False))
    op.add_column('orders', sa.Column('commission_deducted', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('orders', sa.Column('commission_deducted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('commission_wallet_id', sa.String(36), nullable=True))

    # ── ORDER: Settlement window ──
    op.add_column('orders', sa.Column('settlement_deadline', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('settlement_status', sa.String(20), server_default='pending', nullable=False))
    op.add_column('orders', sa.Column('reconciliation_notes', sa.Text(), nullable=True))
    op.add_column('orders', sa.Column('reconciled_amount', sa.Float(), nullable=True))
    op.add_column('orders', sa.Column('reconciled_by', sa.String(36), nullable=True))
    op.add_column('orders', sa.Column('reconciled_at', sa.DateTime(timezone=True), nullable=True))

    # ── NEW TABLE: price_negotiations ──
    op.create_table(
        'price_negotiations',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('order_id', sa.String(36), sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('driver_id', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('merchant_price', sa.Float(), nullable=False),
        sa.Column('driver_price', sa.Float(), nullable=True),
        sa.Column('agreed_price', sa.Float(), nullable=True),
        sa.Column('latest_price', sa.Float(), nullable=True),
        sa.Column('latest_by', sa.String(20), nullable=True),
        sa.Column('status', sa.String(20), server_default='pending', nullable=False),
        sa.Column('round_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('idx_negotiation_order_id', 'price_negotiations', ['order_id'])
    op.create_index('idx_negotiation_driver_id', 'price_negotiations', ['driver_id'])
    op.create_index('idx_negotiation_status', 'price_negotiations', ['status'])
    op.create_index('idx_negotiation_order_driver', 'price_negotiations', ['order_id', 'driver_id'])


def downgrade() -> None:
    # Drop price_negotiations table
    op.drop_index('idx_negotiation_order_driver', 'price_negotiations')
    op.drop_index('idx_negotiation_status', 'price_negotiations')
    op.drop_index('idx_negotiation_driver_id', 'price_negotiations')
    op.drop_index('idx_negotiation_order_id', 'price_negotiations')
    op.drop_table('price_negotiations')

    # Drop settlement window columns from orders
    op.drop_column('orders', 'reconciled_at')
    op.drop_column('orders', 'reconciled_by')
    op.drop_column('orders', 'reconciled_amount')
    op.drop_column('orders', 'reconciliation_notes')
    op.drop_column('orders', 'settlement_status')
    op.drop_column('orders', 'settlement_deadline')

    # Drop commission columns from orders
    op.drop_column('orders', 'commission_wallet_id')
    op.drop_column('orders', 'commission_deducted_at')
    op.drop_column('orders', 'commission_deducted')
    op.drop_column('orders', 'commission_rate')
    op.drop_column('orders', 'commission_amount')

    # Drop payment method columns from orders
    op.drop_column('orders', 'payment_bearer')
    op.drop_column('orders', 'payment_method')

    # Drop bank columns from users
    op.drop_column('users', 'paystack_recipient_code')
    op.drop_column('users', 'bank_code')
    op.drop_column('users', 'bank_account_name')
    op.drop_column('users', 'bank_account_number')
    op.drop_column('users', 'bank_name')

    # Drop debt columns from users
    op.drop_column('users', 'last_debt_at')
    op.drop_column('users', 'debt_blocked')
    op.drop_column('users', 'max_debt_allowed')
    op.drop_column('users', 'current_debt')
    op.drop_column('users', 'min_wallet_balance')

    # Drop DVA columns from users
    op.drop_column('users', 'paystack_dva_id')
    op.drop_column('users', 'paystack_customer_code')
    op.drop_column('users', 'dva_account_name')
    op.drop_column('users', 'dva_account_number')
    op.drop_column('users', 'dva_bank_name')
    op.drop_column('users', 'wallet_type')

    # Drop invitation columns from users
    op.drop_column('users', 'invitation_accepted')
    op.drop_column('users', 'invitation_token')
    op.drop_column('users', 'fleet_id')
    op.drop_column('users', 'invited_by_provider_id')

    # Drop verification columns from users
    op.drop_column('users', 'verification_reject_reason')
    op.drop_column('users', 'verification_reviewed_by')
    op.drop_column('users', 'verification_reviewed_at')
    op.drop_column('users', 'verification_submitted_at')
    op.drop_column('users', 'selfie_liveness_passed')
    op.drop_column('users', 'selfie_verified_at')
    op.drop_column('users', 'selfie_photo_url')
    op.drop_column('users', 'cac_number')
    op.drop_column('users', 'nin_doc_url')
    op.drop_column('users', 'nin_number')
    op.drop_column('users', 'director_name')
