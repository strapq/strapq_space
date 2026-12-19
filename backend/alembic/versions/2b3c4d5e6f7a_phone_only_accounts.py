"""Phone-only accounts: users.email becomes optional

Revision ID: 2b3c4d5e6f7a
Revises: 1a2b3c4d5e6f
Create Date: 2026-12-19

Personal senders and unregistered businesses can sign up without an email (they log in with
their phone number). The unique index stays: several NULL emails never collide.
Guarded / re-runnable; SQLite + Postgres (Supabase).
"""
from alembic import op
import sqlalchemy as sa

revision = "2b3c4d5e6f7a"
down_revision = "1a2b3c4d5e6f"
branch_labels = None
depends_on = None


def _email_nullable(insp) -> bool:
    for col in insp.get_columns("users"):
        if col["name"] == "email":
            return bool(col.get("nullable"))
    return True


def upgrade():
    insp = sa.inspect(op.get_bind())
    if "users" in insp.get_table_names() and not _email_nullable(insp):
        with op.batch_alter_table("users") as batch:
            batch.alter_column("email", existing_type=sa.String(255), nullable=True)


def downgrade():
    # Only safe when every user has an email again
    insp = sa.inspect(op.get_bind())
    if "users" in insp.get_table_names() and _email_nullable(insp):
        with op.batch_alter_table("users") as batch:
            batch.alter_column("email", existing_type=sa.String(255), nullable=False)
