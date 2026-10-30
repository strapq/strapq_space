"""add_notification_fields_to_users

Revision ID: a1b2c3d4e5f6
Revises: f5a8d2e16b49
Create Date: 2026-08-19 22:00:00

Adds:
- User: whatsapp_number, notification_preference
"""
from alembic import op
import sqlalchemy as sa

revision = 'a1b2c3d4e5f6'
down_revision = 'f5a8d2e16b49'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('users', sa.Column('whatsapp_number', sa.String(50), nullable=True))
    op.add_column('users', sa.Column('notification_preference', sa.String(30), 
                                      server_default='push_and_whatsapp', nullable=True))


def downgrade() -> None:
    op.drop_column('users', 'notification_preference')
    op.drop_column('users', 'whatsapp_number')
