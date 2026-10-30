"""wallet ledger idempotency: unique (reference, transaction_type)

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-10-31

P0-3: a Paystack reference may credit/debit a wallet at most once per
transaction type. Enforced by a unique index so concurrent webhook retries and
/verify calls cannot double-credit. NULL references (internal debits) are not
constrained.

If existing data already contains duplicates (i.e. past double-credits), the
migration stops with a list of them. Ledger rows are never deleted automatically —
reconcile them manually, then re-run.
"""
from alembic import op
import sqlalchemy as sa

revision = 'b8c9d0e1f2a3'
down_revision = 'a7b8c9d0e1f2'
branch_labels = None
depends_on = None

INDEX_NAME = 'uq_wallet_tx_reference_type'


def upgrade() -> None:
    bind = op.get_bind()
    existing = {ix['name'] for ix in sa.inspect(bind).get_indexes('wallet_transactions')}
    if INDEX_NAME in existing:
        return

    dupes = bind.execute(sa.text(
        "SELECT reference, transaction_type, COUNT(*) AS n "
        "FROM wallet_transactions WHERE reference IS NOT NULL "
        "GROUP BY reference, transaction_type HAVING COUNT(*) > 1 "
        "ORDER BY n DESC LIMIT 50"
    )).fetchall()
    if dupes:
        listing = "\n".join(f"  {r[0]!r} / {r[1]!r}: {r[2]} rows" for r in dupes)
        raise RuntimeError(
            "wallet_transactions has duplicate (reference, transaction_type) rows — "
            "likely past double-credits. Reconcile these manually (do not just delete; "
            "adjust the affected wallet balances), then re-run the migration:\n" + listing
        )

    op.create_index(INDEX_NAME, 'wallet_transactions',
                    ['reference', 'transaction_type'], unique=True)


def downgrade() -> None:
    bind = op.get_bind()
    existing = {ix['name'] for ix in sa.inspect(bind).get_indexes('wallet_transactions')}
    if INDEX_NAME in existing:
        op.drop_index(INDEX_NAME, table_name='wallet_transactions')
