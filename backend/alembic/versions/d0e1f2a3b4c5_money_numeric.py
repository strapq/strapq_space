"""money columns: Float -> exact NUMERIC

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-10-31

B: every naira amount moves from double precision to NUMERIC(14,2) so balances,
ledger rows and SUM()s are exact; commission_rate becomes NUMERIC(6,4).
Existing values are rounded half-up to 2dp (4dp for the rate) during the cast.
Downgrade casts back to double precision (lossless for 2dp values).
"""
from alembic import op
import sqlalchemy as sa

revision = 'd0e1f2a3b4c5'
down_revision = 'c9d0e1f2a3b4'
branch_labels = None
depends_on = None

MONEY_COLUMNS = {
    "users": ["wallet_balance", "min_wallet_balance", "current_debt", "max_debt_allowed"],
    "assets": ["price_per_km", "price_per_day", "price_per_slot"],
    "delivery_schedules": ["price_per_slot"],
    "logistics_partners": ["base_drop_fee", "price_per_km", "price_per_slot"],
    "payments": ["amount"],
    "price_alerts": ["max_price_per_slot"],
    "wallet_transactions": ["amount", "balance_before", "balance_after"],
    "orders": ["total_price", "delivery_fee", "commission_amount", "reconciled_amount"],
    "driver_trips": ["earnings", "commission_deducted"],
    "price_negotiations": ["merchant_price", "driver_price", "agreed_price", "latest_price"],
    "schedule_bookings": ["total_price"],
}
RATE_COLUMNS = {"orders": ["commission_rate"]}


def _existing(bind, table):
    insp = sa.inspect(bind)
    if table not in insp.get_table_names():
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def _alter(table, column, type_, using):
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.alter_column(table, column, type_=type_, postgresql_using=using, existing_nullable=True)
    else:
        with op.batch_alter_table(table) as batch:
            batch.alter_column(column, type_=type_, existing_nullable=True)


def upgrade() -> None:
    bind = op.get_bind()
    for spec, type_, places in ((MONEY_COLUMNS, sa.Numeric(14, 2), 2), (RATE_COLUMNS, sa.Numeric(6, 4), 4)):
        for table, columns in spec.items():
            present = _existing(bind, table)
            for col in columns:
                if col in present:
                    _alter(table, col, type_, f"round({col}::numeric, {places})")


def downgrade() -> None:
    bind = op.get_bind()
    for spec in (MONEY_COLUMNS, RATE_COLUMNS):
        for table, columns in spec.items():
            present = _existing(bind, table)
            for col in columns:
                if col in present:
                    _alter(table, col, sa.Float(), f"{col}::double precision")
