# /app/backend/routers/iot.py
# Auto-extracted from server.py — IoT endpoints

from fastapi import APIRouter, HTTPException, Depends, Query, Header, Request
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from database import get_db
from models import (
    User, Asset, Order, APIKey, Payment, PushSubscription, MobileDevice,
    OrderLocation, LogisticsPartner, PartnerConnection, WalletTransaction,
    StorageBooking, AssetType, AssetStatus, OrderStatus, OrderType,
    TrustTier, PricingModel, RoutingPriority, DeliveryCostBearer,
    PriceAlert, EcommerceIntegration, EcommerceVendor, EcommerceOrder,
    ChatMessage, DeliveryConfirmToken, AssetDocument, IoTSensorReading,
    AssetStaff, PriceNegotiation,
    DeliverySchedule, ScheduleBooking
)
from dependencies import (
    get_current_user, verify_api_key, build_user_response,
    create_access_token, hash_password, verify_password,
    generate_tracking_code, generate_api_key_value, generate_slug,
    calculate_distance, calculate_storage_slots,
    get_slot_reference, notify_user,
    SLOT_MATRIX, VISUAL_PROXY_OPTIONS
)
from schemas import *
from config import (
    SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_HOURS,
    PAYSTACK_SECRET_KEY, PAYSTACK_PUBLIC_KEY,
    VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT,
    logger
)
from services.trust_tier import (
    evaluate_trust_tier, get_user_stats, compute_tier_for_role,
    TIER_ORDER, TIER_LABELS, TIER_COLOURS
)
from services.commission import (
    create_dva_for_user, check_wallet_for_job, deduct_commission
)


router = APIRouter(tags=['IoT'])

# ==================== IOT SENSOR READINGS ====================
# Production endpoint for real hardware sensor devices (cold storage).
#
# Data flow:
#   Hardware device → POST /api/iot/{asset_id}/readings (Bearer: iot_api_key)
#   Supported hardware: Dragino LHT65, RAK 7204, Efento nRF52, custom HTTP sensors
#   Each device must be registered on the asset (iot_device_id + iot_api_key).
#
# NOTE: This is a work in progress for live hardware integration.
#   The data schema and API contract are production-ready.
#   Live hardware provisioning, LoRaWAN gateway config, and TTN/Helium
#   network server webhook forwarding are pending hardware deployment.
#   When hardware is live, this endpoint receives POST from the TTN/Helium
#   HTTP integration — no code changes needed, only network config.

class IoTReadingPayload(BaseModel):
    temperature_c:   Optional[float] = None
    humidity_pct:    Optional[float] = None
    co2_ppm:         Optional[float] = None
    door_open:       Optional[bool]  = None
    power_ok:        Optional[bool]  = True
    battery_pct:     Optional[float] = None
    source:          Optional[str]   = None   # 'dragino_lht65' | 'rak_7204' | 'efento' | 'custom_http'
    device_id:       Optional[str]   = None
    recorded_at:     Optional[str]   = None   # ISO8601 — device timestamp
    raw_payload:     Optional[dict]  = None   # Full raw device payload (stored as-is)


@router.post("/api/iot/{asset_id}/readings", status_code=201)
async def ingest_iot_reading(
    asset_id: str,
    payload: IoTReadingPayload,
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Ingest a real sensor reading from a registered IoT device.
    Authenticated via Bearer token matching the asset's iot_api_key.

    Accepts readings from:
      - Dragino LHT65 (temperature + humidity), source='dragino_lht65'
      - RAK Wireless 7204 (temp + humidity + CO2), source='rak_7204'
      - Efento nRF52 series, source='efento'
      - Any HTTP-capable sensor, source='custom_http'

    # WIP: Live hardware integration pending.
    # Once LoRaWAN gateways are deployed, TTN/Helium HTTP integration
    # forwards POST payloads here automatically. No code changes required.
    """
    # Auth: Bearer = asset iot_api_key
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing IoT API key")
    provided_key = authorization.removeprefix("Bearer ").strip()

    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    if asset.asset_type != "cold_storage":
        raise HTTPException(status_code=400, detail="IoT readings only supported for cold_storage assets")
    if not asset.iot_api_key or asset.iot_api_key != provided_key:
        raise HTTPException(status_code=401, detail="Invalid IoT API key")

    # Parse device timestamp
    recorded_at = datetime.now(timezone.utc)
    if payload.recorded_at:
        try:
            recorded_at = datetime.fromisoformat(payload.recorded_at.replace("Z", "+00:00"))
        except ValueError:
            pass

    # Determine alert state
    alert_triggered = False
    alert_type      = None
    if payload.temperature_c is not None and asset.temp_max_c and payload.temperature_c > asset.temp_max_c:
        alert_triggered, alert_type = True, "temp_high"
    elif payload.temperature_c is not None and asset.temp_min_c and payload.temperature_c < asset.temp_min_c:
        alert_triggered, alert_type = True, "temp_low"
    elif payload.humidity_pct is not None and asset.humidity_max_pct and payload.humidity_pct > asset.humidity_max_pct:
        alert_triggered, alert_type = True, "humidity_high"
    elif payload.door_open:
        alert_triggered, alert_type = True, "door_open"

    reading = IoTSensorReading(
        asset_id=asset_id,
        temperature_c=payload.temperature_c,
        humidity_pct=payload.humidity_pct,
        co2_ppm=payload.co2_ppm,
        door_open=payload.door_open,
        power_ok=payload.power_ok if payload.power_ok is not None else True,
        battery_pct=payload.battery_pct,
        source=payload.source,
        device_id=payload.device_id or asset.iot_device_id,
        raw_payload=payload.raw_payload,
        alert_triggered=alert_triggered,
        alert_type=alert_type,
        recorded_at=recorded_at,
        created_at=datetime.now(timezone.utc),
    )
    db.add(reading)
    await db.commit()
    await db.refresh(reading)

    # Fire push alert to asset owner if threshold breached
    if alert_triggered:
        alert_labels = {
            "temp_high": f"🌡️ Temperature too HIGH: {payload.temperature_c}°C (max {asset.temp_max_c}°C)",
            "temp_low":  f"🥶 Temperature too LOW: {payload.temperature_c}°C (min {asset.temp_min_c}°C)",
            "humidity_high": f"💧 Humidity too HIGH: {payload.humidity_pct}% (max {asset.humidity_max_pct}%)",
            "door_open": f"🚪 Cold room door OPEN — check immediately",
        }
        await notify_user(
            asset.owner_id,
            f"⚠️ Cold Storage Alert — {asset.name}",
            alert_labels.get(alert_type, "Sensor alert triggered"),
            f"/assets/{asset_id}",
            db
        )

    return {
        "id": reading.id,
        "asset_id": asset_id,
        "temperature_c": reading.temperature_c,
        "humidity_pct": reading.humidity_pct,
        "alert_triggered": alert_triggered,
        "alert_type": alert_type,
        "recorded_at": recorded_at.isoformat(),
    }


@router.get("/api/iot/{asset_id}/readings/live")
async def get_live_reading(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get the latest sensor reading for a cold storage asset."""
    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    if not asset or (asset.owner_id != user.id and "admin" not in (user.roles or [])):
        raise HTTPException(status_code=403, detail="Not authorised")

    result = await db.execute(
        select(IoTSensorReading)
        .where(IoTSensorReading.asset_id == asset_id)
        .order_by(IoTSensorReading.recorded_at.desc())
        .limit(1)
    )
    reading = result.scalar_one_or_none()
    if not reading:
        return {"asset_id": asset_id, "status": "no_data", "message": "No sensor readings yet"}

    age_minutes = (datetime.now(timezone.utc) - reading.recorded_at).seconds // 60
    return {
        "asset_id": asset_id,
        "temperature_c": reading.temperature_c,
        "humidity_pct": reading.humidity_pct,
        "co2_ppm": reading.co2_ppm,
        "door_open": reading.door_open,
        "power_ok": reading.power_ok,
        "battery_pct": reading.battery_pct,
        "alert_triggered": reading.alert_triggered,
        "alert_type": reading.alert_type,
        "source": reading.source,
        "device_id": reading.device_id,
        "recorded_at": reading.recorded_at.isoformat(),
        "age_minutes": age_minutes,
        "status": "stale" if age_minutes > 30 else "live",
        # Thresholds for dashboard display
        "thresholds": {
            "temp_min_c": asset.temp_min_c,
            "temp_max_c": asset.temp_max_c,
            "humidity_max_pct": asset.humidity_max_pct,
        }
    }


@router.get("/api/iot/{asset_id}/readings/history")
async def get_reading_history(
    asset_id: str,
    hours: int = Query(24, ge=1, le=168, description="Hours of history (max 168 = 7 days)"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get historical sensor readings for charting (last N hours)."""
    asset_result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = asset_result.scalar_one_or_none()
    if not asset or (asset.owner_id != user.id and "admin" not in (user.roles or [])):
        raise HTTPException(status_code=403, detail="Not authorised")

    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    result = await db.execute(
        select(IoTSensorReading)
        .where(and_(IoTSensorReading.asset_id == asset_id, IoTSensorReading.recorded_at >= since))
        .order_by(IoTSensorReading.recorded_at.asc())
    )
    readings = result.scalars().all()
    return {
        "asset_id": asset_id,
        "hours": hours,
        "count": len(readings),
        "thresholds": {
            "temp_min_c": asset.temp_min_c,
            "temp_max_c": asset.temp_max_c,
            "humidity_max_pct": asset.humidity_max_pct,
        },
        "readings": [{
            "temperature_c": r.temperature_c,
            "humidity_pct": r.humidity_pct,
            "co2_ppm": r.co2_ppm,
            "door_open": r.door_open,
            "alert_triggered": r.alert_triggered,
            "alert_type": r.alert_type,
            "recorded_at": r.recorded_at.isoformat(),
        } for r in readings],
    }


