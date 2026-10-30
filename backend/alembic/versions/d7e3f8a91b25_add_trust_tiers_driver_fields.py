"""add_trust_tiers_driver_verification_fields

Revision ID: d7e3f8a91b25
Revises: c4f9a3b12e78
Create Date: 2026-08-14 21:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = 'd7e3f8a91b25'
down_revision = 'c4f9a3b12e78'
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column('users', sa.Column('intended_role', sa.String(50), nullable=True))
    op.add_column('users', sa.Column('trust_tier_updated_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('users', sa.Column('driver_type', sa.String(20), nullable=True, server_default='independent'))
    op.add_column('users', sa.Column('company_id', sa.String(36), nullable=True))
    op.add_column('users', sa.Column('verification_status', sa.String(20), nullable=True, server_default='pending'))
    op.add_column('users', sa.Column('guarantor_verified', sa.Boolean(), nullable=True, server_default='false'))
    op.add_column('users', sa.Column('selfie_verified', sa.Boolean(), nullable=True, server_default='false'))
    op.execute("UPDATE users SET trust_tier = 'newbie' WHERE trust_tier IS NULL")
    try:
        op.create_foreign_key('fk_users_company_id','users','users',['company_id'],['id'],ondelete='SET NULL')
    except Exception:
        pass

def downgrade() -> None:
    try:
        op.drop_constraint('fk_users_company_id', 'users', type_='foreignkey')
    except Exception:
        pass
    for col in ['selfie_verified','guarantor_verified','verification_status','company_id','driver_type','trust_tier_updated_at','intended_role']:
        op.drop_column('users', col)
