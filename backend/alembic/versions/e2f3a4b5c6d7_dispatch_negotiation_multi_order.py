"""company-scoped dispatch, multi-order drivers, auto-dispatch flag

Revision ID: e2f3a4b5c6d7
Revises: d0e1f2a3b4c5
Create Date: 2026-11-01

- users.max_active_orders                      (driver's concurrent-order limit, 1-5)
- orders.auto_dispatch                         (keep re-offering until accepted)
- logistics_partners.allow_driver_negotiation / negotiation_max_markup_pct /
  max_orders_per_driver                        (company dispatch settings)

Existing open delivery orders are backfilled with auto_dispatch = true so the
re-dispatch cycle keeps behaving as before for them. Guarded so it is safe to re-run.
"""
from alembic import op
import sqlalchemy as sa

revision = 'e2f3a4b5c6d7'
down_revision = 'd0e1f2a3b4c5'
branch_labels = None
depends_on = None


NEW_COLUMNS = {
    'users': [
        sa.Column('max_active_orders', sa.Integer(), nullable=True, server_default='1'),
    ],
    'orders': [
        sa.Column('auto_dispatch', sa.Boolean(), nullable=True, server_default=sa.false()),
    ],
    'logistics_partners': [
        sa.Column('allow_driver_negotiation', sa.Boolean(), nullable=True, server_default=sa.true()),
        sa.Column('negotiation_max_markup_pct', sa.Integer(), nullable=True, server_default='30'),
        sa.Column('max_orders_per_driver', sa.Integer(), nullable=True, server_default='3'),
    ],
}


def upgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table, cols in NEW_COLUMNS.items():
        have = {c['name'] for c in insp.get_columns(table)}
        for col in cols:
            if col.name not in have:
                op.add_column(table, col)

    # Orders already waiting for a driver keep being re-dispatched
    op.execute(
        "UPDATE orders SET auto_dispatch = true "
        "WHERE order_type = 'delivery' AND status IN ('pending', 'dispatched') "
        "AND job_accepted_at IS NULL"
    )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    for table, cols in NEW_COLUMNS.items():
        have = {c['name'] for c in insp.get_columns(table)}
        for col in reversed(cols):
            if col.name in have:
                op.drop_column(table, col.name)
