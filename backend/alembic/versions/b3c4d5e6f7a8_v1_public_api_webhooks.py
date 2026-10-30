"""v1 public api - enhanced api keys and webhook models

Revision ID: b3c4d5e6f7a8
Revises: a2b3c4d5e6f7
Create Date: 2026-10-02 20:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

# revision identifiers, used by Alembic.
revision = 'b3c4d5e6f7a8'
down_revision = 'a2b3c4d5e6f7'
branch_labels = None
depends_on = None


# ── Idempotency helpers (see a2b3c4d5e6f7 for rationale) ──
def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_column(table: str, column: str) -> bool:
    return column in {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _has_index(table: str, index: str) -> bool:
    return index in {i['name'] for i in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    # ── Enhanced API Key fields for v1 ──
    for col in (
        sa.Column('key_hash', sa.String(64), nullable=True),
        sa.Column('scopes', sa.JSON(), server_default='["all"]', nullable=True),
        sa.Column('rate_limit_rpm', sa.Integer(), server_default='60', nullable=True),
        sa.Column('environment', sa.String(10), server_default='live', nullable=True),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('total_requests', sa.Integer(), server_default='0', nullable=True),
    ):
        if not _has_column('api_keys', col.name):
            op.add_column('api_keys', col)
    if not _has_index('api_keys', 'ix_api_keys_key_hash'):
        op.create_index('ix_api_keys_key_hash', 'api_keys', ['key_hash'])

    # ── Webhook Subscriptions ──
    if _has_table('webhook_subscriptions'):
        return  # tables already created by create_all()
    op.create_table(
        'webhook_subscriptions',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('api_key_id', sa.String(36), sa.ForeignKey('api_keys.id', ondelete='CASCADE'), nullable=True),
        sa.Column('url', sa.String(500), nullable=False),
        sa.Column('secret', sa.String(128), nullable=False),
        sa.Column('events', sa.JSON(), nullable=True),
        sa.Column('description', sa.String(255), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default=sa.true()),
        sa.Column('last_delivery_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_status_code', sa.Integer(), nullable=True),
        sa.Column('consecutive_failures', sa.Integer(), server_default='0'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('idx_webhook_user', 'webhook_subscriptions', ['user_id'])

    # ── Webhook Delivery Logs ──
    op.create_table(
        'webhook_delivery_logs',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('subscription_id', sa.String(36), sa.ForeignKey('webhook_subscriptions.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event_type', sa.String(50), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False),
        sa.Column('status_code', sa.Integer(), nullable=True),
        sa.Column('response_body', sa.Text(), nullable=True),
        sa.Column('attempt', sa.Integer(), server_default='1'),
        sa.Column('delivered', sa.Boolean(), server_default=sa.false()),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index('idx_webhook_log_sub', 'webhook_delivery_logs', ['subscription_id', 'created_at'])


def downgrade() -> None:
    op.drop_table('webhook_delivery_logs')
    op.drop_table('webhook_subscriptions')

    with op.batch_alter_table('api_keys', schema=None) as batch_op:
        batch_op.drop_index('ix_api_keys_key_hash')
        batch_op.drop_column('total_requests')
        batch_op.drop_column('last_used_at')
        batch_op.drop_column('environment')
        batch_op.drop_column('rate_limit_rpm')
        batch_op.drop_column('scopes')
        batch_op.drop_column('key_hash')
