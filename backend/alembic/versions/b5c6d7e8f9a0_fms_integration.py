"""fleet-system (FMS) integration

Revision ID: b5c6d7e8f9a0
Revises: a4b5c6d7e8f9
Create Date: 2026-11-05

- users.external_id   the company's own driver ID (unique per company_id)
- users.fms_only      driver has no strapQ login; dispatched only through the company's FMS
- logistics_partners.dispatch_mode   strapq_app | own_system | hybrid

Guarded / re-runnable.
"""
from alembic import op
import sqlalchemy as sa

revision = 'b5c6d7e8f9a0'
down_revision = 'a4b5c6d7e8f9'
branch_labels = None
depends_on = None


def _cols(table):
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table):
    return {i["name"] for i in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade():
    users = _cols("users")
    if "external_id" not in users:
        op.add_column("users", sa.Column("external_id", sa.String(100), nullable=True))
    if "fms_only" not in users:
        op.add_column("users", sa.Column("fms_only", sa.Boolean(), nullable=True, server_default=sa.false()))
    idx = _indexes("users")
    if "ix_users_external_id" not in idx:
        op.create_index("ix_users_external_id", "users", ["external_id"])
    if "uq_users_company_external" not in idx:
        op.create_index("uq_users_company_external", "users", ["company_id", "external_id"], unique=True)

    if "dispatch_mode" not in _cols("logistics_partners"):
        op.add_column("logistics_partners", sa.Column(
            "dispatch_mode", sa.String(20), nullable=True, server_default="strapq_app"))


def downgrade():
    idx = _indexes("users")
    if "uq_users_company_external" in idx:
        op.drop_index("uq_users_company_external", table_name="users")
    if "ix_users_external_id" in idx:
        op.drop_index("ix_users_external_id", table_name="users")
    users = _cols("users")
    if "fms_only" in users:
        op.drop_column("users", "fms_only")
    if "external_id" in users:
        op.drop_column("users", "external_id")
    if "dispatch_mode" in _cols("logistics_partners"):
        op.drop_column("logistics_partners", "dispatch_mode")
