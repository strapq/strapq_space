"""Sprint 3: idempotency records and API call logs tables

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-10-02
"""
from alembic import op
import sqlalchemy as sa

revision = 'c4d5e6f7a8b9'
down_revision = 'b3c4d5e6f7a8'
branch_labels = None
depends_on = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_column(table: str, column: str) -> bool:
    return column in {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # ── Idempotency Records ──
    if not _has_table('idempotency_records'):
      op.create_table(
        'idempotency_records',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('api_key_id', sa.String(36), nullable=False, index=True),
        sa.Column('idempotency_key', sa.String(255), nullable=False),
        sa.Column('response_body', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
      )
      op.create_index(
        'ix_idempotency_api_key',
        'idempotency_records',
        ['api_key_id', 'idempotency_key'],
        unique=True,
      )

    # ── API Call Logs ──
    if not _has_table('api_call_logs'):
      op.create_table(
        'api_call_logs',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('api_key_id', sa.String(36), nullable=True, index=True),
        sa.Column('method', sa.String(10), nullable=False),
        sa.Column('path', sa.String(200), nullable=False),
        sa.Column('status_code', sa.Integer(), nullable=False),
        sa.Column('latency_ms', sa.Integer(), nullable=True),
        sa.Column('ip_address', sa.String(45), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), index=True),
      )

    # ── Add health tracking columns to webhook_subscriptions ──
    # (b3c4d5e6f7a8 already creates these on fresh DBs; only add if missing)
    for col in (
        sa.Column('last_delivery_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_status_code', sa.Integer(), nullable=True),
        sa.Column('consecutive_failures', sa.Integer(), server_default='0'),
    ):
        if not _has_column('webhook_subscriptions', col.name):
            op.add_column('webhook_subscriptions', col)


def downgrade() -> None:
    op.drop_column('webhook_subscriptions', 'consecutive_failures')
    op.drop_column('webhook_subscriptions', 'last_status_code')
    op.drop_column('webhook_subscriptions', 'last_delivery_at')
    op.drop_table('api_call_logs')
    op.drop_index('ix_idempotency_api_key', table_name='idempotency_records')
    op.drop_table('idempotency_records')
