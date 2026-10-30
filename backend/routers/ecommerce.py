# /app/backend/routers/ecommerce.py
# Auto-extracted from server.py — E-Commerce endpoints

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

import uuid

router = APIRouter(tags=['E-Commerce'])

# ==================== E-COMMERCE API ====================
# Documentation: See /app/README.md for full API documentation

import secrets

def generate_api_key():
    """Generate a secure API key"""
    return f"stpq_{''.join(secrets.token_hex(24))}"

def generate_api_secret():
    """Generate API secret for webhook signing"""
    return secrets.token_hex(32)


# --- Integration Management ---

class CreateIntegrationRequest(BaseModel):
    name: str
    platform_type: str  # single_vendor, multi_vendor, shopify, woocommerce
    webhook_url: Optional[str] = None
    auto_assign: bool = True
    default_routing_priority: str = "cheapest_first"
    delivery_cost_bearer: str = "customer"
    allow_split_shipments: bool = True


@router.get("/api/ecommerce/integrations")
async def list_integrations(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List all e-commerce integrations for the user"""
    
    result = await db.execute(
        select(EcommerceIntegration).where(EcommerceIntegration.user_id == user.id)
        .order_by(EcommerceIntegration.created_at.desc())
    )
    integrations = result.scalars().all()
    
    return [{
        "id": i.id,
        "name": i.name,
        "platform_type": i.platform_type,
        "api_key": i.api_key[:12] + "..." + i.api_key[-4:],  # Masked
        "webhook_url": i.webhook_url,
        "auto_assign": i.auto_assign,
        "default_routing_priority": i.default_routing_priority,
        "delivery_cost_bearer": i.delivery_cost_bearer,
        "allow_split_shipments": i.allow_split_shipments,
        "total_orders": i.total_orders,
        "is_active": i.is_active,
        "created_at": i.created_at.isoformat() if i.created_at else None
    } for i in integrations]


@router.post("/api/ecommerce/integrations")
async def create_integration(
    data: CreateIntegrationRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new e-commerce integration"""
    
    api_key = generate_api_key()
    api_secret = generate_api_secret()
    webhook_secret = generate_api_secret()
    
    integration = EcommerceIntegration(
        user_id=user.id,
        name=data.name,
        platform_type=data.platform_type,
        api_key=api_key,
        api_secret=api_secret,
        webhook_url=data.webhook_url,
        webhook_secret=webhook_secret,
        auto_assign=data.auto_assign,
        default_routing_priority=data.default_routing_priority,
        delivery_cost_bearer=data.delivery_cost_bearer,
        allow_split_shipments=data.allow_split_shipments
    )
    
    db.add(integration)
    await db.commit()
    await db.refresh(integration)
    
    return {
        "id": integration.id,
        "name": integration.name,
        "api_key": api_key,  # Show full key only on creation
        "api_secret": api_secret,
        "webhook_secret": webhook_secret,
        "message": "Integration created. Save these credentials - they won't be shown again."
    }


@router.delete("/api/ecommerce/integrations/{integration_id}")
async def delete_integration(
    integration_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete an e-commerce integration"""
    
    result = await db.execute(
        select(EcommerceIntegration).where(and_(
            EcommerceIntegration.id == integration_id,
            EcommerceIntegration.user_id == user.id
        ))
    )
    integration = result.scalar_one_or_none()
    if not integration:
        raise HTTPException(status_code=404, detail="Integration not found")
    
    await db.delete(integration)
    await db.commit()
    
    return {"message": "Integration deleted"}


# --- Vendor Management (Multi-vendor platforms) ---

class CreateVendorRequest(BaseModel):
    vendor_id: str
    vendor_name: str
    pickup_address: Optional[str] = None
    pickup_city: Optional[str] = None
    pickup_state: Optional[str] = None
    pickup_lat: Optional[float] = None
    pickup_lng: Optional[float] = None
    pickup_phone: Optional[str] = None


@router.get("/api/ecommerce/integrations/{integration_id}/vendors")
async def list_vendors(
    integration_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """List vendors for a multi-vendor integration"""
    
    # Verify ownership
    int_result = await db.execute(
        select(EcommerceIntegration).where(and_(
            EcommerceIntegration.id == integration_id,
            EcommerceIntegration.user_id == user.id
        ))
    )
    if not int_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Integration not found")
    
    result = await db.execute(
        select(EcommerceVendor).where(EcommerceVendor.integration_id == integration_id)
    )
    vendors = result.scalars().all()
    
    return [{
        "id": v.id,
        "vendor_id": v.vendor_id,
        "vendor_name": v.vendor_name,
        "pickup_address": v.pickup_address,
        "pickup_city": v.pickup_city,
        "pickup_state": v.pickup_state,
        "is_active": v.is_active
    } for v in vendors]


@router.post("/api/ecommerce/integrations/{integration_id}/vendors")
async def create_vendor(
    integration_id: str,
    data: CreateVendorRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Add a vendor to a multi-vendor integration"""
    
    int_result = await db.execute(
        select(EcommerceIntegration).where(and_(
            EcommerceIntegration.id == integration_id,
            EcommerceIntegration.user_id == user.id,
            EcommerceIntegration.platform_type == "multi_vendor"
        ))
    )
    integration = int_result.scalar_one_or_none()
    if not integration:
        raise HTTPException(status_code=404, detail="Multi-vendor integration not found")
    
    vendor = EcommerceVendor(
        integration_id=integration_id,
        vendor_id=data.vendor_id,
        vendor_name=data.vendor_name,
        pickup_address=data.pickup_address,
        pickup_city=data.pickup_city,
        pickup_state=data.pickup_state,
        pickup_lat=data.pickup_lat,
        pickup_lng=data.pickup_lng,
        pickup_phone=data.pickup_phone
    )
    
    db.add(vendor)
    await db.commit()
    
    return {"id": vendor.id, "message": "Vendor added"}


# --- Public E-commerce API (API Key Auth) ---

async def get_integration_by_api_key(
    api_key: str = Header(..., alias="X-API-Key"),
    db: AsyncSession = Depends(get_db)
) -> EcommerceIntegration:
    """Authenticate request using API key"""
    
    result = await db.execute(
        select(EcommerceIntegration).where(and_(
            EcommerceIntegration.api_key == api_key,
            EcommerceIntegration.is_active == True
        ))
    )
    integration = result.scalar_one_or_none()
    if not integration:
        raise HTTPException(status_code=401, detail="Invalid API key")
    return integration


class EcommerceOrderItem(BaseModel):
    name: str
    quantity: int
    unit: str = "item"
    weight_kg: Optional[float] = None
    requires_refrigeration: bool = False
    vendor_id: Optional[str] = None  # For multi-vendor


class EcommerceOrderRequest(BaseModel):
    external_order_id: str
    customer_name: str
    customer_phone: str
    customer_email: Optional[str] = None
    delivery_address: str
    delivery_city: str
    delivery_state: str
    delivery_lat: Optional[float] = None
    delivery_lng: Optional[float] = None
    items: List[EcommerceOrderItem]
    pickup_address: Optional[str] = None  # For single vendor
    pickup_city: Optional[str] = None
    pickup_state: Optional[str] = None
    notes: Optional[str] = None
    preferred_date: Optional[str] = None


@router.post("/api/ecommerce/orders")
async def create_ecommerce_order(
    order_data: EcommerceOrderRequest,
    integration: EcommerceIntegration = Depends(get_integration_by_api_key),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a delivery order from e-commerce platform.
    
    For multi-vendor orders with split shipments:
    - Items can have different vendor_ids
    - Each vendor's items become a separate delivery order
    - Returns array of created orders
    """
    
    # Get integration owner for order assignment
    owner_result = await db.execute(select(User).where(User.id == integration.user_id))
    owner = owner_result.scalar_one_or_none()
    if not owner:
        raise HTTPException(status_code=500, detail="Integration owner not found")
    
    created_orders = []
    
    # Check for multi-vendor split shipments
    if integration.platform_type == "multi_vendor" and integration.allow_split_shipments:
        # Group items by vendor
        vendor_items = {}
        for item in order_data.items:
            vid = item.vendor_id or "default"
            if vid not in vendor_items:
                vendor_items[vid] = []
            vendor_items[vid].append(item)
        
        # Create separate order for each vendor
        parent_ecom_order_id = None
        for vendor_id, items in vendor_items.items():
            # Get vendor pickup location
            pickup_address = order_data.pickup_address
            pickup_city = order_data.pickup_city
            pickup_state = order_data.pickup_state
            
            if vendor_id != "default":
                vendor_result = await db.execute(
                    select(EcommerceVendor).where(and_(
                        EcommerceVendor.integration_id == integration.id,
                        EcommerceVendor.vendor_id == vendor_id
                    ))
                )
                vendor = vendor_result.scalar_one_or_none()
                if vendor:
                    pickup_address = vendor.pickup_address or pickup_address
                    pickup_city = vendor.pickup_city or pickup_city
                    pickup_state = vendor.pickup_state or pickup_state
            
            # Create strapQ order
            tracking_code = f"STQ{uuid.uuid4().hex[:8].upper()}"
            
            order = Order(
                merchant_id=integration.user_id,
                order_type="delivery",
                tracking_code=tracking_code,
                items=[{"name": i.name, "quantity": i.quantity, "unit": i.unit, 
                       "weight_kg": i.weight_kg, "requires_refrigeration": i.requires_refrigeration}
                      for i in items],
                pickup_address=pickup_address,
                pickup_city=pickup_city,
                pickup_state=pickup_state,
                delivery_address=order_data.delivery_address,
                delivery_city=order_data.delivery_city,
                delivery_state=order_data.delivery_state,
                delivery_lat=order_data.delivery_lat,
                delivery_lng=order_data.delivery_lng,
                notes=f"E-commerce: {order_data.external_order_id} | Vendor: {vendor_id}" + (f"\n{order_data.notes}" if order_data.notes else ""),
                preferred_date=order_data.preferred_date
            )
            
            db.add(order)
            await db.flush()
            
            # Create e-commerce order tracking
            ecom_order = EcommerceOrder(
                integration_id=integration.id,
                external_order_id=order_data.external_order_id,
                strapq_order_id=order.id,
                parent_order_id=parent_ecom_order_id,
                vendor_id=vendor_id if vendor_id != "default" else None,
                customer_name=order_data.customer_name,
                customer_phone=order_data.customer_phone,
                customer_email=order_data.customer_email
            )
            db.add(ecom_order)
            
            if not parent_ecom_order_id:
                await db.flush()
                parent_ecom_order_id = ecom_order.id
            
            created_orders.append({
                "order_id": order.id,
                "tracking_code": tracking_code,
                "vendor_id": vendor_id if vendor_id != "default" else None,
                "items_count": len(items),
                "pickup_city": pickup_city,
                "delivery_city": order_data.delivery_city
            })
    else:
        # Single vendor - create one order
        tracking_code = f"STQ{uuid.uuid4().hex[:8].upper()}"
        
        order = Order(
            merchant_id=integration.user_id,
            order_type="delivery",
            tracking_code=tracking_code,
            items=[{"name": i.name, "quantity": i.quantity, "unit": i.unit,
                   "weight_kg": i.weight_kg, "requires_refrigeration": i.requires_refrigeration}
                  for i in order_data.items],
            pickup_address=order_data.pickup_address,
            pickup_city=order_data.pickup_city,
            pickup_state=order_data.pickup_state,
            delivery_address=order_data.delivery_address,
            delivery_city=order_data.delivery_city,
            delivery_state=order_data.delivery_state,
            delivery_lat=order_data.delivery_lat,
            delivery_lng=order_data.delivery_lng,
            notes=f"E-commerce: {order_data.external_order_id}" + (f"\n{order_data.notes}" if order_data.notes else ""),
            preferred_date=order_data.preferred_date
        )
        
        db.add(order)
        await db.flush()
        
        ecom_order = EcommerceOrder(
            integration_id=integration.id,
            external_order_id=order_data.external_order_id,
            strapq_order_id=order.id,
            customer_name=order_data.customer_name,
            customer_phone=order_data.customer_phone,
            customer_email=order_data.customer_email
        )
        db.add(ecom_order)
        
        created_orders.append({
            "order_id": order.id,
            "tracking_code": tracking_code,
            "items_count": len(order_data.items),
            "pickup_city": order_data.pickup_city,
            "delivery_city": order_data.delivery_city
        })
    
    # Update integration stats
    await db.execute(
        update(EcommerceIntegration).where(EcommerceIntegration.id == integration.id)
        .values(total_orders=EcommerceIntegration.total_orders + len(created_orders))
    )
    
    await db.commit()
    
    return {
        "success": True,
        "external_order_id": order_data.external_order_id,
        "orders": created_orders,
        "split_shipment": len(created_orders) > 1
    }


class DeliveryRateRequest(BaseModel):
    pickup_city: str
    pickup_state: Optional[str] = None
    delivery_city: str
    delivery_state: Optional[str] = None
    items: List[EcommerceOrderItem]


@router.post("/api/ecommerce/rates")
async def get_delivery_rates(
    rate_request: DeliveryRateRequest,
    integration: EcommerceIntegration = Depends(get_integration_by_api_key),
    db: AsyncSession = Depends(get_db)
):
    """
    Get delivery rate quotes for a potential order.
    Returns available carriers and their prices.
    """
    
    # Get connected partners for this integration's owner
    connections_result = await db.execute(
        select(PartnerConnection, LogisticsPartner)
        .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
        .where(and_(
            PartnerConnection.business_id == integration.user_id,
            PartnerConnection.status == "approved"
        ))
    )
    connections = connections_result.all()
    
    quotes = []
    total_weight = sum((item.weight_kg or 1) * item.quantity for item in rate_request.items)
    total_items = sum(item.quantity for item in rate_request.items)
    
    for conn, partner in connections:
        # Check coverage
        covers_route = False
        for zone in (partner.coverage_zones or []):
            if (rate_request.pickup_city in (zone.get("origin_cities") or []) and
                rate_request.delivery_city in (zone.get("destination_cities") or [])):
                covers_route = True
                break
        
        if not covers_route:
            continue
        
        # Calculate price
        if partner.pricing_model == "static":
            route_key = f"{rate_request.pickup_city}->{rate_request.delivery_city}"
            price = (partner.static_rates or {}).get(route_key, 2000)
        else:
            # Dynamic pricing estimate
            base_fee = partner.base_drop_fee or 1000
            per_item = (partner.price_per_slot or 50) * total_items
            price = base_fee + per_item
        
        quotes.append({
            "partner_id": partner.id,
            "partner_name": partner.business_name,
            "rating": partner.rating,
            "pricing_model": partner.pricing_model,
            "estimated_price": price,
            "currency": "NGN"
        })
    
    # Sort by price
    quotes.sort(key=lambda x: x["estimated_price"])
    
    return {
        "pickup": {"city": rate_request.pickup_city, "state": rate_request.pickup_state},
        "delivery": {"city": rate_request.delivery_city, "state": rate_request.delivery_state},
        "items_count": total_items,
        "total_weight_kg": total_weight,
        "quotes": quotes
    }


@router.get("/api/ecommerce/orders/{external_order_id}")
async def get_ecommerce_order_status(
    external_order_id: str,
    integration: EcommerceIntegration = Depends(get_integration_by_api_key),
    db: AsyncSession = Depends(get_db)
):
    """Get status of an e-commerce order"""
    
    result = await db.execute(
        select(EcommerceOrder, Order)
        .join(Order, EcommerceOrder.strapq_order_id == Order.id)
        .where(and_(
            EcommerceOrder.integration_id == integration.id,
            EcommerceOrder.external_order_id == external_order_id
        ))
    )
    rows = result.all()
    
    if not rows:
        raise HTTPException(status_code=404, detail="Order not found")
    
    orders = []
    for ecom_order, order in rows:
        orders.append({
            "order_id": order.id,
            "tracking_code": order.tracking_code,
            "status": order.status,
            "vendor_id": ecom_order.vendor_id,
            "pickup_verified": order.pickup_verified if hasattr(order, 'pickup_verified') else False,
            "delivery_verified": order.delivery_verified if hasattr(order, 'delivery_verified') else False,
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "updated_at": order.updated_at.isoformat() if order.updated_at else None
        })
    
    return {
        "external_order_id": external_order_id,
        "orders": orders,
        "split_shipment": len(orders) > 1
    }


@router.get("/api/ecommerce/track/{tracking_code}")
async def track_ecommerce_order(
    tracking_code: str,
    integration: EcommerceIntegration = Depends(get_integration_by_api_key),
    db: AsyncSession = Depends(get_db)
):
    """Get detailed tracking info for an order"""
    
    order_result = await db.execute(
        select(Order).where(Order.tracking_code == tracking_code)
    )
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Verify this order belongs to this integration
    ecom_result = await db.execute(
        select(EcommerceOrder).where(and_(
            EcommerceOrder.strapq_order_id == order.id,
            EcommerceOrder.integration_id == integration.id
        ))
    )
    if not ecom_result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Order not found")
    
    return {
        "tracking_code": order.tracking_code,
        "status": order.status,
        "pickup": {
            "address": order.pickup_address,
            "city": order.pickup_city,
            "state": order.pickup_state,
            "verified": order.pickup_verified if hasattr(order, 'pickup_verified') else False
        },
        "delivery": {
            "address": order.delivery_address,
            "city": order.delivery_city,
            "state": order.delivery_state,
            "verified": order.delivery_verified if hasattr(order, 'delivery_verified') else False
        },
        "current_location": {
            "lat": order.current_lat if hasattr(order, 'current_lat') else None,
            "lng": order.current_lng if hasattr(order, 'current_lng') else None
        } if order.status == "in_transit" else None,
        "items": order.items,
        "created_at": order.created_at.isoformat() if order.created_at else None
    }


# --- Webhook receiver for external platforms ---

@router.post("/api/ecommerce/webhook/{integration_id}")
async def receive_webhook(
    integration_id: str,
    payload: dict,
    x_webhook_signature: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Receive webhook from external e-commerce platform.
    Supports Shopify, WooCommerce, and custom platforms.
    """
    
    result = await db.execute(
        select(EcommerceIntegration).where(and_(
            EcommerceIntegration.id == integration_id,
            EcommerceIntegration.is_active == True
        ))
    )
    integration = result.scalar_one_or_none()
    if not integration:
        raise HTTPException(status_code=404, detail="Integration not found")
    
    # TODO: Validate webhook signature if api_secret is set
    # if integration.api_secret and x_webhook_signature:
    #     expected = hmac.new(integration.api_secret.encode(), ...).hexdigest()
    
    # Process based on platform type
    event_type = payload.get("event") or payload.get("type") or payload.get("topic")
    
    if event_type in ["order.created", "orders/create", "order_created"]:
        # Parse order data based on platform
        # This is a simplified example - real implementation would have platform-specific parsers
        pass
    
    return {"received": True, "event": event_type}


