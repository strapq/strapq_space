"""carrier coverage by state

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-11-04

- logistics_partners.coverage_states  (JSON list of Nigerian states the carrier serves)

Carriers now tick the states they deliver in; city routes (coverage_zones) are
optional extras. Existing carriers are backfilled with the states of the cities
in their routes so nobody silently drops out of matching. Guarded / re-runnable.
"""
import json

from alembic import op
import sqlalchemy as sa

revision = 'f3a4b5c6d7e8'
down_revision = 'e2f3a4b5c6d7'
branch_labels = None
depends_on = None


def _states_from_zones(zones):
    from services.coverage import resolve_state
    out = set()
    for z in zones or []:
        for key in ("origin_cities", "destination_cities", "origin", "destination"):
            for city in z.get(key) or []:
                s = resolve_state(None, city)
                if s:
                    out.add(s)
    return sorted(out)


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    have = {c['name'] for c in insp.get_columns('logistics_partners')}
    if 'coverage_states' not in have:
        op.add_column('logistics_partners', sa.Column('coverage_states', sa.JSON(), nullable=True))

    rows = bind.execute(sa.text(
        "SELECT id, coverage_zones, coverage_states FROM logistics_partners"
    )).fetchall()
    for pid, zones, states in rows:
        if isinstance(states, str):
            states = json.loads(states or "null")
        if states:
            continue
        if isinstance(zones, str):
            zones = json.loads(zones or "null")
        derived = _states_from_zones(zones)
        bind.execute(
            sa.text("UPDATE logistics_partners SET coverage_states = :s WHERE id = :id"),
            {"s": json.dumps(derived), "id": pid},
        )


def downgrade() -> None:
    insp = sa.inspect(op.get_bind())
    have = {c['name'] for c in insp.get_columns('logistics_partners')}
    if 'coverage_states' in have:
        op.drop_column('logistics_partners', 'coverage_states')
