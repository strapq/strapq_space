"""KYC v2 documents, admin audit log, support issue desk, storage listing details

Revision ID: d4e5f6a7b8c9
Revises: c3e4f5a6b7d8
Create Date: 2026-11-16

users:  vehicle_fuel_type, kyc_profile, business_registered, legal_first_name, legal_last_name, nin_doc_back_url,
        cac_doc_url, vehicle_reg_doc_url, bvn (Fernet-encrypted text), kyc_checklist
assets: fuel_type, photos_outside, photos_inside, storage_types, facilities, vehicle_access
new:    admin_audit_logs, support_issues, support_issue_messages
Guarded / re-runnable; SQLite + Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = 'd4e5f6a7b8c9'
down_revision = 'c3e4f5a6b7d8'
branch_labels = None
depends_on = None

USER_COLUMNS = [
    sa.Column("kyc_profile", sa.String(30), nullable=True),
    sa.Column("business_registered", sa.Boolean(), nullable=True),
    sa.Column("business_structure", sa.String(30), nullable=True),
    sa.Column("legal_first_name", sa.String(100), nullable=True),
    sa.Column("legal_last_name", sa.String(100), nullable=True),
    sa.Column("nin_doc_back_url", sa.String(500), nullable=True),
    sa.Column("cac_doc_url", sa.String(500), nullable=True),
    sa.Column("vehicle_reg_doc_url", sa.String(500), nullable=True),
    sa.Column("bvn", sa.String(512), nullable=True),
    sa.Column("kyc_checklist", sa.JSON(), nullable=True),
    sa.Column("vehicle_fuel_type", sa.String(20), nullable=True),
]
ASSET_COLUMNS = [
    sa.Column("fuel_type", sa.String(20), nullable=True),
    sa.Column("photos_outside", sa.JSON(), nullable=True),
    sa.Column("photos_inside", sa.JSON(), nullable=True),
    sa.Column("storage_types", sa.JSON(), nullable=True),
    sa.Column("facilities", sa.JSON(), nullable=True),
    sa.Column("vehicle_access", sa.JSON(), nullable=True),
]


def _add(insp, table, columns):
    have = {c["name"] for c in insp.get_columns(table)}
    for col in columns:
        if col.name not in have:
            op.add_column(table, col)


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    _add(insp, "users", USER_COLUMNS)
    _add(insp, "assets", ASSET_COLUMNS)
    tables = set(insp.get_table_names())

    if "admin_audit_logs" not in tables:
        op.create_table(
            "admin_audit_logs",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("actor_email", sa.String(255), nullable=True),
            sa.Column("action", sa.String(60), nullable=False),
            sa.Column("target_type", sa.String(30), nullable=True),
            sa.Column("target_id", sa.String(36), nullable=True),
            sa.Column("summary", sa.String(500), nullable=True),
            sa.Column("meta", sa.JSON(), nullable=True),
            sa.Column("ip", sa.String(64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        for col in ("actor_id", "action", "target_id", "created_at"):
            op.create_index(f"ix_admin_audit_logs_{col}", "admin_audit_logs", [col])

    if "support_issues" not in tables:
        op.create_table(
            "support_issues",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("reference", sa.String(20), nullable=False, unique=True),
            sa.Column("reporter_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("order_id", sa.String(36), sa.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True),
            sa.Column("category", sa.String(30), nullable=False, server_default="other"),
            sa.Column("subject", sa.String(200), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("status", sa.String(20), nullable=False, server_default="open"),
            sa.Column("priority", sa.String(10), nullable=False, server_default="normal"),
            sa.Column("assigned_to", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("resolution", sa.Text(), nullable=True),
            sa.Column("attachments", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        )
        for col in ("reporter_id", "order_id", "status", "assigned_to", "created_at"):
            op.create_index(f"ix_support_issues_{col}", "support_issues", [col])

    if "support_issue_messages" not in tables:
        op.create_table(
            "support_issue_messages",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("issue_id", sa.String(36), sa.ForeignKey("support_issues.id", ondelete="CASCADE"), nullable=False),
            sa.Column("author_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("from_admin", sa.Boolean(), nullable=True),
            sa.Column("internal", sa.Boolean(), nullable=True),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("attachments", sa.JSON(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("ix_support_issue_messages_issue_id", "support_issue_messages", ["issue_id"])


def downgrade():
    insp = sa.inspect(op.get_bind())
    tables = set(insp.get_table_names())
    for table in ("support_issue_messages", "support_issues", "admin_audit_logs"):
        if table in tables:
            op.drop_table(table)
    for table, cols in (("assets", ASSET_COLUMNS), ("users", USER_COLUMNS)):
        have = {c["name"] for c in insp.get_columns(table)}
        with op.batch_alter_table(table) as batch:
            for col in cols:
                if col.name in have:
                    batch.drop_column(col.name)

