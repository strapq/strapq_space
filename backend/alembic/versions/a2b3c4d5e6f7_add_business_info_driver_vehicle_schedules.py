"""add_business_info_driver_vehicle_schedules

Revision ID: a2b3c4d5e6f7
Revises: 0c930b953bbc
Create Date: 2026-09-22 21:00:00

Adds:
- User: business info fields (address, city, state, type, description, logo, website, slug)
- User: provider service type flags (offers_transportation, offers_warehousing)
- User: driver vehicle fields (type, plate, make, model, year, color, photo, licence, onboarding_complete)
- New table: delivery_schedules (provider scheduled deliveries)
- New table: schedule_bookings (user bookings on schedules)
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = 'a2b3c4d5e6f7'
down_revision = '0c930b953bbc'
branch_labels = None
depends_on = None


# ── Idempotency helpers ──
# server.py runs Base.metadata.create_all() on startup, which may already have
# created the new tables (but never adds columns to existing tables). These
# guards let the migration run safely on both fresh and pre-existing databases.
def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_column(table: str, column: str) -> bool:
    return column in {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}


def _has_index(table: str, index: str) -> bool:
    return index in {i['name'] for i in sa.inspect(op.get_bind()).get_indexes(table)}


def _add_column(table: str, column: sa.Column) -> None:
    if not _has_column(table, column.name):
        op.add_column(table, column)


def _create_index(name: str, table: str, cols, **kw) -> None:
    if not _has_index(table, name):
        op.create_index(name, table, cols, **kw)


def upgrade() -> None:
    # ── USER: Business info fields ──
    _add_column('users', sa.Column('business_address', sa.String(500), nullable=True))
    _add_column('users', sa.Column('business_city', sa.String(100), nullable=True))
    _add_column('users', sa.Column('business_state', sa.String(100), nullable=True))
    _add_column('users', sa.Column('business_description', sa.Text(), nullable=True))
    _add_column('users', sa.Column('business_type', sa.String(50), nullable=True))
    _add_column('users', sa.Column('business_logo_url', sa.String(500), nullable=True))
    _add_column('users', sa.Column('business_website', sa.String(300), nullable=True))
    _add_column('users', sa.Column('business_slug', sa.String(100), nullable=True))
    _create_index('ix_users_business_slug', 'users', ['business_slug'], unique=True)

    # ── USER: Provider service type flags ──
    _add_column('users', sa.Column('offers_transportation', sa.Boolean(), server_default='false', nullable=False))
    _add_column('users', sa.Column('offers_warehousing', sa.Boolean(), server_default='false', nullable=False))

    # ── USER: Driver vehicle info (inDrive-style) ──
    _add_column('users', sa.Column('vehicle_type', sa.String(50), nullable=True))
    _add_column('users', sa.Column('vehicle_plate', sa.String(50), nullable=True))
    _add_column('users', sa.Column('vehicle_make', sa.String(100), nullable=True))
    _add_column('users', sa.Column('vehicle_model_name', sa.String(100), nullable=True))
    _add_column('users', sa.Column('vehicle_year', sa.Integer(), nullable=True))
    _add_column('users', sa.Column('vehicle_color', sa.String(50), nullable=True))
    _add_column('users', sa.Column('vehicle_photo_url', sa.String(500), nullable=True))
    _add_column('users', sa.Column('driver_licence_url', sa.String(500), nullable=True))
    _add_column('users', sa.Column('driver_onboarding_complete', sa.Boolean(), server_default='false', nullable=False))

    # ── Migrate "logistics" role to "provider" (backward compat) ──
    op.execute("""
        UPDATE users
        SET roles = REPLACE(roles::text, '"logistics"', '"provider"')::jsonb,
            active_role = CASE WHEN active_role = 'logistics' THEN 'provider' ELSE active_role END,
            intended_role = CASE WHEN intended_role = 'logistics' THEN 'provider' ELSE intended_role END
        WHERE roles::text LIKE '%logistics%'
           OR active_role = 'logistics'
           OR intended_role = 'logistics'
    """)

    # ── NEW TABLE: delivery_schedules ──
    if not _has_table('delivery_schedules'):
      op.create_table(
        'delivery_schedules',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('provider_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('route_name', sa.String(255), nullable=False),
        sa.Column('origin_address', sa.String(500), nullable=True),
        sa.Column('origin_city', sa.String(100), nullable=False),
        sa.Column('origin_state', sa.String(100), nullable=False),
        sa.Column('destination_address', sa.String(500), nullable=True),
        sa.Column('destination_city', sa.String(100), nullable=False),
        sa.Column('destination_state', sa.String(100), nullable=False),
        sa.Column('schedule_type', sa.String(20), server_default='recurring'),
        sa.Column('departure_time', sa.String(10), nullable=False),
        sa.Column('estimated_arrival', sa.String(10), nullable=True),
        sa.Column('days_of_week', sa.JSON(), server_default='[]'),
        sa.Column('one_time_date', sa.Date(), nullable=True),
        sa.Column('total_slots', sa.Integer(), server_default='20'),
        sa.Column('price_per_slot', sa.Float(), server_default='0'),
        sa.Column('vehicle_type', sa.String(50), nullable=True),
        sa.Column('is_active', sa.Boolean(), server_default='true'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
      )
    _create_index('idx_schedule_provider', 'delivery_schedules', ['provider_id'])
    _create_index('idx_schedule_route', 'delivery_schedules', ['origin_city', 'destination_city'])

    # ── NEW TABLE: schedule_bookings ──
    if not _has_table('schedule_bookings'):
      op.create_table(
        'schedule_bookings',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('schedule_id', sa.String(36), sa.ForeignKey('delivery_schedules.id', ondelete='CASCADE'), nullable=False),
        sa.Column('user_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('order_id', sa.String(36), sa.ForeignKey('orders.id'), nullable=True),
        sa.Column('slots_booked', sa.Integer(), server_default='1'),
        sa.Column('departure_date', sa.Date(), nullable=False),
        sa.Column('package_description', sa.String(500), nullable=True),
        sa.Column('recipient_name', sa.String(255), nullable=True),
        sa.Column('recipient_phone', sa.String(30), nullable=True),
        sa.Column('pickup_address', sa.String(500), nullable=True),
        sa.Column('status', sa.String(20), server_default="'confirmed'"),
        sa.Column('total_price', sa.Float(), server_default='0'),
        sa.Column('paid', sa.Boolean(), server_default='false'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
      )
    _create_index('idx_booking_schedule_date', 'schedule_bookings', ['schedule_id', 'departure_date'])
    _create_index('idx_booking_user', 'schedule_bookings', ['user_id'])


def downgrade() -> None:
    op.drop_table('schedule_bookings')
    op.drop_table('delivery_schedules')

    # Remove driver vehicle fields
    op.drop_column('users', 'driver_onboarding_complete')
    op.drop_column('users', 'driver_licence_url')
    op.drop_column('users', 'vehicle_photo_url')
    op.drop_column('users', 'vehicle_color')
    op.drop_column('users', 'vehicle_year')
    op.drop_column('users', 'vehicle_model_name')
    op.drop_column('users', 'vehicle_make')
    op.drop_column('users', 'vehicle_plate')
    op.drop_column('users', 'vehicle_type')

    # Remove provider service type flags
    op.drop_column('users', 'offers_warehousing')
    op.drop_column('users', 'offers_transportation')

    # Remove business info fields
    op.drop_index('ix_users_business_slug', 'users')
    op.drop_column('users', 'business_slug')
    op.drop_column('users', 'business_website')
    op.drop_column('users', 'business_logo_url')
    op.drop_column('users', 'business_type')
    op.drop_column('users', 'business_description')
    op.drop_column('users', 'business_state')
    op.drop_column('users', 'business_city')
    op.drop_column('users', 'business_address')
