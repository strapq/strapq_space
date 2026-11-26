"""encrypt sensitive KYC / bank fields at rest

Revision ID: a1c2e3f4b5d6
Revises: f9a0b1c2d3e4
Create Date: 2026-11-12

users.nin_number, users.licence_number, users.bank_account_number become
EncryptedString columns (services/field_crypto.py, Fernet). This migration:
  1. widens them to VARCHAR(512) (ciphertext is longer than the plaintext);
  2. encrypts any existing plaintext values in place.

Requires FIELD_ENCRYPTION_KEY in the environment for production databases
(the same key the app uses). Re-runnable: already-encrypted values are skipped.
Downgrade decrypts back to plaintext (needs the key) but keeps VARCHAR(512).
"""
from alembic import op
import sqlalchemy as sa

revision = 'a1c2e3f4b5d6'
down_revision = 'f9a0b1c2d3e4'
branch_labels = None
depends_on = None

COLUMNS = ("nin_number", "licence_number", "bank_account_number")


def _existing_cols():
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns("users")}


def upgrade():
    from services.field_crypto import encrypt, is_encrypted

    bind = op.get_bind()
    present = [c for c in COLUMNS if c in _existing_cols()]
    if bind.dialect.name == "postgresql":
        for col in present:
            op.alter_column("users", col, type_=sa.String(512), existing_nullable=True)

    for col in present:
        rows = bind.execute(sa.text(f"SELECT id, {col} FROM users WHERE {col} IS NOT NULL AND {col} <> ''")).fetchall()
        for user_id, value in rows:
            if not is_encrypted(value):
                bind.execute(sa.text(f"UPDATE users SET {col} = :v WHERE id = :id"),
                             {"v": encrypt(value), "id": user_id})


def downgrade():
    from services.field_crypto import decrypt, is_encrypted

    bind = op.get_bind()
    for col in [c for c in COLUMNS if c in _existing_cols()]:
        rows = bind.execute(sa.text(f"SELECT id, {col} FROM users WHERE {col} IS NOT NULL")).fetchall()
        for user_id, value in rows:
            if is_encrypted(value):
                bind.execute(sa.text(f"UPDATE users SET {col} = :v WHERE id = :id"),
                             {"v": decrypt(value), "id": user_id})

