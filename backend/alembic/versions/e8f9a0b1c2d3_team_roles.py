"""team members & custom roles

Revision ID: e8f9a0b1c2d3
Revises: d7e8f9a0b1c2
Create Date: 2026-11-09

- business_roles:   owner-defined permission sets (models.BusinessRole)
- business_members: invited / active team members (models.BusinessMember)

Guarded / re-runnable; works on SQLite (local) and Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = 'e8f9a0b1c2d3'
down_revision = 'd7e8f9a0b1c2'
branch_labels = None
depends_on = None


def _insp():
    return sa.inspect(op.get_bind())


def _tables():
    return set(_insp().get_table_names())


def _indexes(table):
    return {i["name"] for i in _insp().get_indexes(table)}


def upgrade():
    if "business_roles" not in _tables():
        op.create_table(
            "business_roles",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(80), nullable=False),
            sa.Column("description", sa.String(255), nullable=True),
            sa.Column("permissions", sa.JSON(), nullable=True),
            sa.Column("is_system", sa.Boolean(), nullable=True, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("owner_id", "name", name="uq_business_role_owner_name"),
        )
    if "ix_business_roles_owner_id" not in _indexes("business_roles"):
        op.create_index("ix_business_roles_owner_id", "business_roles", ["owner_id"])

    if "business_members" not in _tables():
        op.create_table(
            "business_members",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("member_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("role_id", sa.String(36), sa.ForeignKey("business_roles.id"), nullable=False),
            sa.Column("invite_email", sa.String(255), nullable=True),
            sa.Column("invite_token", sa.String(64), nullable=True, unique=True),
            sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
            sa.Column("label", sa.String(120), nullable=True),
            sa.Column("invited_by", sa.String(36), nullable=True),
            sa.Column("invited_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("owner_id", "member_user_id", name="uq_business_member_owner_user"),
        )
    idx = _indexes("business_members")
    for name, cols in (
        ("ix_business_members_owner_id", ["owner_id"]),
        ("ix_business_members_member_user_id", ["member_user_id"]),
        ("ix_business_members_role_id", ["role_id"]),
        ("idx_business_member_user_status", ["member_user_id", "status"]),
    ):
        if name not in idx:
            op.create_index(name, "business_members", cols)


def downgrade():
    if "business_members" in _tables():
        op.drop_table("business_members")
    if "business_roles" in _tables():
        op.drop_table("business_roles")

