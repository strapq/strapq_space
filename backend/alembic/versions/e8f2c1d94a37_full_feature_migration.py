"""full_feature_migration: chat, confirm, vetting, iot

Revision ID: e8f2c1d94a37
Revises: d7e3f8a91b25
Create Date: 2026-08-15 00:00:00

Adds:
- Asset: vetting_status/score/notes, rental_mode, photos, video_url, iot_* fields
- Order: off_platform_* fields  
- New table: chat_messages
- New table: delivery_confirm_tokens
- New table: asset_documents
- New table: iot_sensor_readings
"""
from alembic import op
import sqlalchemy as sa

revision = 'e8f2c1d94a37'
down_revision = 'd7e3f8a91b25'
branch_labels = None
depends_on = None

def upgrade() -> None:
    # ---- Asset new fields ----
    op.add_column('assets', sa.Column('vetting_status', sa.String(30), nullable=True, server_default='unvetted'))
    op.add_column('assets', sa.Column('vetting_score', sa.Integer(), nullable=True, server_default='0'))
    op.add_column('assets', sa.Column('vetting_notes', sa.Text(), nullable=True))
    op.add_column('assets', sa.Column('vetting_reviewed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('assets', sa.Column('vetting_reviewed_by', sa.String(36), nullable=True))
    op.add_column('assets', sa.Column('rental_mode', sa.String(20), nullable=True, server_default='full'))
    op.add_column('assets', sa.Column('min_booking_days', sa.Integer(), nullable=True, server_default='1'))
    op.add_column('assets', sa.Column('occupancy_pct', sa.Float(), nullable=True, server_default='0'))
    op.add_column('assets', sa.Column('photos', sa.JSON(), nullable=True))
    op.add_column('assets', sa.Column('video_url', sa.String(500), nullable=True))
    op.add_column('assets', sa.Column('iot_device_id', sa.String(100), nullable=True))
    op.add_column('assets', sa.Column('iot_api_key', sa.String(100), nullable=True))
    op.add_column('assets', sa.Column('temp_min_c', sa.Float(), nullable=True))
    op.add_column('assets', sa.Column('temp_max_c', sa.Float(), nullable=True))
    op.add_column('assets', sa.Column('humidity_max_pct', sa.Float(), nullable=True))

    # ---- Order new fields ----
    op.add_column('orders', sa.Column('off_platform_recipient_name', sa.String(255), nullable=True))
    op.add_column('orders', sa.Column('off_platform_recipient_phone', sa.String(30), nullable=True))
    op.add_column('orders', sa.Column('off_platform_confirmed', sa.Boolean(), nullable=True, server_default='false'))
    op.add_column('orders', sa.Column('off_platform_confirmed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('off_platform_photo_url', sa.String(500), nullable=True))
    # Warehouse delivery receipt
    op.add_column('orders', sa.Column('delivery_asset_id', sa.String(36), nullable=True))
    op.add_column('orders', sa.Column('storage_receipt_confirmed', sa.Boolean(), nullable=True, server_default='false'))
    op.add_column('orders', sa.Column('storage_receipt_confirmed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('orders', sa.Column('storage_receipt_confirmed_by', sa.String(36), nullable=True))
    try:
        op.create_foreign_key('fk_order_delivery_asset', 'orders', 'assets', ['delivery_asset_id'], ['id'], ondelete='SET NULL')
    except Exception:
        pass

    # ---- ChatMessage ----
    op.create_table('chat_messages',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('order_id', sa.String(36), sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('sender_id', sa.String(36), sa.ForeignKey('users.id'), nullable=True),
        sa.Column('sender_role', sa.String(30), nullable=True),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('is_system', sa.Boolean(), default=False),
        sa.Column('read_by', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('idx_chat_order_time', 'chat_messages', ['order_id', 'created_at'])

    # ---- DeliveryConfirmToken ----
    op.create_table('delivery_confirm_tokens',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('order_id', sa.String(36), sa.ForeignKey('orders.id', ondelete='CASCADE'), nullable=False),
        sa.Column('token', sa.String(64), unique=True, nullable=False),
        sa.Column('pin', sa.String(6), nullable=False),
        sa.Column('recipient_name', sa.String(255), nullable=True),
        sa.Column('recipient_phone', sa.String(30), nullable=True),
        sa.Column('used', sa.Boolean(), default=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('proof_photo_url', sa.String(500), nullable=True),
        sa.Column('photo_confirmed', sa.Boolean(), default=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('idx_confirm_token', 'delivery_confirm_tokens', ['token'])

    # ---- AssetDocument ----
    op.create_table('asset_documents',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('asset_id', sa.String(36), sa.ForeignKey('assets.id', ondelete='CASCADE'), nullable=False),
        sa.Column('uploaded_by', sa.String(36), sa.ForeignKey('users.id'), nullable=False),
        sa.Column('doc_type', sa.String(50), nullable=False),
        sa.Column('file_url', sa.String(500), nullable=False),
        sa.Column('file_name', sa.String(255), nullable=True),
        sa.Column('status', sa.String(20), default='pending'),
        sa.Column('reviewed_by', sa.String(36), nullable=True),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('reject_reason', sa.Text(), nullable=True),
        sa.Column('score_weight', sa.Integer(), default=10),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('idx_doc_asset_type', 'asset_documents', ['asset_id', 'doc_type'])

    # ---- IoTSensorReading ----
    op.create_table('iot_sensor_readings',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('asset_id', sa.String(36), sa.ForeignKey('assets.id', ondelete='CASCADE'), nullable=False),
        sa.Column('temperature_c', sa.Float(), nullable=True),
        sa.Column('humidity_pct', sa.Float(), nullable=True),
        sa.Column('co2_ppm', sa.Float(), nullable=True),
        sa.Column('door_open', sa.Boolean(), nullable=True),
        sa.Column('power_ok', sa.Boolean(), default=True),
        sa.Column('battery_pct', sa.Float(), nullable=True),
        sa.Column('source', sa.String(50), nullable=True),
        sa.Column('device_id', sa.String(100), nullable=True),
        sa.Column('raw_payload', sa.JSON(), nullable=True),
        sa.Column('alert_triggered', sa.Boolean(), default=False),
        sa.Column('alert_type', sa.String(50), nullable=True),
        sa.Column('recorded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('idx_iot_asset_time', 'iot_sensor_readings', ['asset_id', 'recorded_at'])

    # ---- AssetStaff ----
    op.create_table('asset_staff',
        sa.Column('id', sa.String(36), primary_key=True),
        sa.Column('asset_id', sa.String(36), sa.ForeignKey('assets.id', ondelete='CASCADE'), nullable=False),
        sa.Column('owner_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('staff_user_id', sa.String(36), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
        sa.Column('staff_role', sa.String(30), nullable=False),
        sa.Column('permissions', sa.JSON(), nullable=True),
        sa.Column('status', sa.String(20), nullable=True, server_default='pending'),
        sa.Column('label', sa.String(100), nullable=True),
        sa.Column('invited_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index('idx_staff_asset_user', 'asset_staff', ['asset_id', 'staff_user_id'], unique=True)


def downgrade() -> None:
    op.drop_table('asset_staff')
    op.drop_table('iot_sensor_readings')
    op.drop_table('asset_documents')
    op.drop_table('delivery_confirm_tokens')
    op.drop_table('chat_messages')
    for col in [
        'storage_receipt_confirmed_by', 'storage_receipt_confirmed_at', 'storage_receipt_confirmed',
        'delivery_asset_id', 'off_platform_photo_url', 'off_platform_confirmed_at',
        'off_platform_confirmed', 'off_platform_recipient_phone', 'off_platform_recipient_name',
    ]:
        try:
            op.drop_column('orders', col)
        except Exception:
            pass
    for col in [
        'humidity_max_pct', 'temp_max_c', 'temp_min_c', 'iot_api_key', 'iot_device_id',
        'video_url', 'photos', 'occupancy_pct', 'min_booking_days', 'rental_mode',
        'vetting_reviewed_by', 'vetting_reviewed_at', 'vetting_notes', 'vetting_score', 'vetting_status',
    ]:
        try:
            op.drop_column('assets', col)
        except Exception:
            pass
