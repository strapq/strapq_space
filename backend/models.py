# /app/backend/models.py
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, 
    ForeignKey, Enum as SQLEnum, JSON, Index
)
from sqlalchemy.orm import relationship
from database import Base
import enum

def generate_uuid():
    return str(uuid.uuid4())

def utc_now():
    return datetime.now(timezone.utc)

# ==================== ENUMS ====================

class UserRole(str, enum.Enum):
    MERCHANT = "merchant"
    PROVIDER = "provider"
    LOGISTICS = "logistics"  # New: Logistics business for B2B

class AssetType(str, enum.Enum):
    WAREHOUSE = "warehouse"
    COLD_STORAGE = "cold_storage"
    DARK_STORE = "dark_store"
    TRUCK = "truck"
    MINIVAN = "minivan"
    BIKE = "bike"
    DRONE = "drone"
    TANKER = "tanker"
    BICYCLE = "bicycle"
    REEFER_TRUCK = "reefer_truck"

class AssetStatus(str, enum.Enum):
    AVAILABLE = "available"
    BUSY = "busy"
    MAINTENANCE = "maintenance"
    OFFLINE = "offline"

class OrderStatus(str, enum.Enum):
    PENDING = "pending"
    MATCHED = "matched"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

class OrderType(str, enum.Enum):
    DELIVERY = "delivery"
    STORAGE = "storage"
    BUNDLED = "bundled"

class TrustTier(str, enum.Enum):
    BRONZE = "bronze"
    SILVER = "silver"
    GOLD = "gold"

class PricingModel(str, enum.Enum):
    STATIC = "static"  # Zonal flat rate
    DYNAMIC = "dynamic"  # Distance/weight based

class RoutingPriority(str, enum.Enum):
    CHEAPEST_FIRST = "cheapest_first"
    PREFERRED_SEQUENCE = "preferred_sequence"

class DeliveryCostBearer(str, enum.Enum):
    BUSINESS = "business"  # Business bears cost (deducted from wallet)
    CUSTOMER = "customer"  # Customer pays at checkout

# Storage Quadrant Categories
class StorageCategory(str, enum.Enum):
    AGRICULTURAL = "agricultural"
    NON_AGRICULTURAL = "non_agricultural"

class PerishableType(str, enum.Enum):
    PERISHABLE = "perishable"
    NON_PERISHABLE = "non_perishable"

# ==================== MODELS ====================

class User(Base):
    __tablename__ = 'users'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    phone = Column(String(50), nullable=False)
    business_name = Column(String(255), nullable=True)
    
    # Roles and status
    roles = Column(JSON, default=["merchant"])  # Array of roles
    active_role = Column(String(50), default="merchant")
    trust_tier = Column(String(20), default="bronze")
    kyc_verified = Column(Boolean, default=False)
    insurance_verified = Column(Boolean, default=False)
    
    # Ratings
    rating = Column(Float, default=0.0)
    total_ratings = Column(Integer, default=0)
    
    # Wallet for businesses
    wallet_balance = Column(Float, default=0.0)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    
    # Relationships
    assets = relationship('Asset', back_populates='owner', cascade='all, delete-orphan')
    orders = relationship('Order', back_populates='merchant', foreign_keys='Order.merchant_id')
    api_keys = relationship('APIKey', back_populates='user', cascade='all, delete-orphan')
    push_subscriptions = relationship('PushSubscription', back_populates='user', cascade='all, delete-orphan')
    wallet_transactions = relationship('WalletTransaction', back_populates='user', cascade='all, delete-orphan')


class Asset(Base):
    __tablename__ = 'assets'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    owner_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    
    name = Column(String(255), nullable=False)
    asset_type = Column(String(50), nullable=False, index=True)
    status = Column(String(20), default="available", index=True)
    description = Column(Text, nullable=True)
    
    # Location
    address = Column(String(500), nullable=True)
    city = Column(String(100), nullable=True, index=True)
    state = Column(String(100), nullable=True, index=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    
    # Capacity (raw)
    floor_area_sqm = Column(Float, default=0)  # Square meters (Length x Width)
    total_weight = Column(Float, default=0)  # kg
    
    # For Storage: Slot System with 85% buffer (1 slot = 1 sqm)
    length_m = Column(Float, nullable=True)  # Length in meters
    width_m = Column(Float, nullable=True)   # Width in meters  
    height_m = Column(Float, nullable=True)  # Height in meters (for reference)
    total_slots = Column(Integer, default=0)  # Raw slots (floor area in sqm)
    available_slots = Column(Integer, default=0)  # After 85% buffer
    booked_slots = Column(Integer, default=0)
    
    # Storage Categories (4-Quadrant)
    storage_category = Column(String(50), nullable=True)  # agricultural/non_agricultural
    perishable_type = Column(String(50), nullable=True)   # perishable/non_perishable
    
    # Pricing
    price_per_km = Column(Float, nullable=True)  # For vehicles
    price_per_day = Column(Float, nullable=True)  # For storage
    price_per_slot = Column(Float, nullable=True)  # Per slot pricing
    
    # Features
    features = Column(JSON, default=[])  # e.g., ["refrigerated", "gps_tracking"]
    is_trusted = Column(Boolean, default=False)
    
    # For vehicles
    wheeler_type = Column(Integer, nullable=True)  # 2, 3, 4, 6, 10, 18 wheelers
    
    # For cold storage
    temperature = Column(Float, nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    
    # Relationships
    owner = relationship('User', back_populates='assets')
    
    __table_args__ = (
        Index('idx_asset_location', 'city', 'state'),
        Index('idx_asset_type_status', 'asset_type', 'status'),
    )


class Order(Base):
    __tablename__ = 'orders'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    merchant_id = Column(String(36), ForeignKey('users.id'), nullable=False, index=True)
    
    order_type = Column(String(20), nullable=False)
    status = Column(String(20), default="pending", index=True)
    tracking_code = Column(String(50), unique=True, index=True)
    
    # Items as JSON
    items = Column(JSON, default=[])
    
    # Pickup location
    pickup_address = Column(String(500), nullable=True)
    pickup_city = Column(String(100), nullable=True)
    pickup_state = Column(String(100), nullable=True)
    pickup_lat = Column(Float, nullable=True)
    pickup_lng = Column(Float, nullable=True)
    
    # Delivery location
    delivery_address = Column(String(500), nullable=True)
    delivery_city = Column(String(100), nullable=True)
    delivery_state = Column(String(100), nullable=True)
    delivery_lat = Column(Float, nullable=True)
    delivery_lng = Column(Float, nullable=True)
    
    # Storage specific
    storage_duration_days = Column(Integer, nullable=True)
    slots_booked = Column(Integer, nullable=True)  # Number of slots booked
    
    # Pricing
    total_price = Column(Float, default=0)
    delivery_fee = Column(Float, default=0)
    
    # Assignment
    assigned_assets = Column(JSON, default=[])  # Array of asset IDs
    assigned_partner_id = Column(String(36), nullable=True)  # Logistics partner
    assigned_driver_id = Column(String(36), ForeignKey('users.id'), nullable=True)  # Specific driver
    
    # Job acceptance
    job_offered_at = Column(DateTime(timezone=True), nullable=True)
    job_accepted_at = Column(DateTime(timezone=True), nullable=True)
    job_rejected_at = Column(DateTime(timezone=True), nullable=True)
    rejection_reason = Column(String(255), nullable=True)
    
    # Rating
    driver_rating = Column(Integer, nullable=True)  # 1-5 stars
    driver_review = Column(Text, nullable=True)
    rated_at = Column(DateTime(timezone=True), nullable=True)
    
    # QR Verification
    pickup_verified = Column(Boolean, default=False)
    pickup_verified_at = Column(DateTime(timezone=True), nullable=True)
    delivery_verified = Column(Boolean, default=False)
    delivery_verified_at = Column(DateTime(timezone=True), nullable=True)
    
    # Notes and dates
    notes = Column(Text, nullable=True)
    preferred_date = Column(String(50), nullable=True)
    estimated_delivery = Column(String(100), nullable=True)
    
    # Payment
    paid = Column(Boolean, default=False)
    payment_reference = Column(String(100), nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    
    # Relationships
    merchant = relationship('User', back_populates='orders', foreign_keys=[merchant_id])


class APIKey(Base):
    __tablename__ = 'api_keys'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    
    name = Column(String(255), nullable=False)
    platform = Column(String(50), nullable=False)  # shopify, woocommerce, custom
    key = Column(String(100), unique=True, nullable=False, index=True)
    is_active = Column(Boolean, default=True)
    trusted_partners_only = Column(Boolean, default=False)
    
    # E-commerce routing settings
    routing_priority = Column(String(50), default="cheapest_first")  # cheapest_first / preferred_sequence
    delivery_cost_bearer = Column(String(20), default="customer")  # business / customer
    preferred_partners = Column(JSON, default=[])  # Ordered list of partner IDs
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    
    # Relationships
    user = relationship('User', back_populates='api_keys')


class LogisticsPartner(Base):
    """Logistics businesses that provide B2B services"""
    __tablename__ = 'logistics_partners'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    
    business_name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    is_verified = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    
    # Coverage zones
    coverage_zones = Column(JSON, default=[])  # [{"origin": ["Agege", "Ikeja"], "destination": ["Lekki", "VI"]}]
    
    # Pricing model
    pricing_model = Column(String(20), default="static")  # static / dynamic
    
    # Static pricing (zonal flat rates)
    static_rates = Column(JSON, default={})  # {"Agege->Ikeja": 1500, "Agege->Lekki": 3500}
    
    # Dynamic pricing parameters
    base_drop_fee = Column(Float, default=0)  # Base fee
    price_per_km = Column(Float, default=0)   # Per kilometer
    price_per_slot = Column(Float, default=0) # Per slot of space
    
    # Capacity
    max_concurrent_jobs = Column(Integer, default=10)
    current_active_jobs = Column(Integer, default=0)
    
    # Stats
    completed_jobs = Column(Integer, default=0)
    rating = Column(Float, default=0)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class PartnerConnection(Base):
    """E-commerce business connections to logistics partners"""
    __tablename__ = 'partner_connections'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    partner_id = Column(String(36), ForeignKey('logistics_partners.id', ondelete='CASCADE'), nullable=False, index=True)
    
    status = Column(String(20), default="pending")  # pending, approved, rejected
    priority_order = Column(Integer, default=0)  # For preferred sequence routing
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    
    __table_args__ = (
        Index('idx_connection_business_partner', 'business_id', 'partner_id', unique=True),
    )


class WalletTransaction(Base):
    """Wallet transactions for businesses"""
    __tablename__ = 'wallet_transactions'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    
    transaction_type = Column(String(20), nullable=False)  # topup, debit, refund
    amount = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    
    description = Column(String(500), nullable=True)
    reference = Column(String(100), nullable=True)
    order_id = Column(String(36), nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    
    # Relationships
    user = relationship('User', back_populates='wallet_transactions')


class Payment(Base):
    __tablename__ = 'payments'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id'), nullable=False, index=True)
    order_id = Column(String(36), nullable=True)
    
    reference = Column(String(100), unique=True, nullable=False, index=True)
    amount = Column(Float, nullable=False)
    status = Column(String(20), default="pending")  # pending, success, failed
    payment_type = Column(String(50), nullable=False)  # order, wallet_topup, subscription
    
    verified_at = Column(DateTime(timezone=True), nullable=True)
    webhook_verified = Column(Boolean, default=False)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)


class PushSubscription(Base):
    __tablename__ = 'push_subscriptions'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    
    endpoint = Column(String(500), unique=True, nullable=False, index=True)
    keys = Column(JSON, nullable=True)
    subscription = Column(JSON, nullable=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    
    # Relationships
    user = relationship('User', back_populates='push_subscriptions')


class MobileDevice(Base):
    __tablename__ = 'mobile_devices'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    
    token = Column(String(500), unique=True, nullable=False, index=True)
    platform = Column(String(20), nullable=False)  # ios, android
    
    created_at = Column(DateTime(timezone=True), default=utc_now)


class OrderLocation(Base):
    __tablename__ = 'order_locations'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    order_id = Column(String(36), ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    
    lat = Column(Float, nullable=False)
    lng = Column(Float, nullable=False)
    speed = Column(Float, nullable=True)
    heading = Column(Float, nullable=True)
    
    distance_to_destination = Column(Float, nullable=True)
    phase = Column(String(20), nullable=True)
    eta_minutes = Column(Integer, nullable=True)
    
    timestamp = Column(DateTime(timezone=True), default=utc_now)


class StorageBooking(Base):
    """Individual slot bookings for storage assets"""
    __tablename__ = 'storage_bookings'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    asset_id = Column(String(36), ForeignKey('assets.id', ondelete='CASCADE'), nullable=False, index=True)
    order_id = Column(String(36), ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    merchant_id = Column(String(36), ForeignKey('users.id'), nullable=False, index=True)
    
    slots_booked = Column(Integer, nullable=False)
    start_date = Column(DateTime(timezone=True), nullable=False)
    end_date = Column(DateTime(timezone=True), nullable=False)
    
    # Category for the booking
    storage_category = Column(String(50), nullable=False)  # agricultural/non_agricultural
    perishable_type = Column(String(50), nullable=False)   # perishable/non_perishable
    
    # Calculated reference
    reference_text = Column(String(255), nullable=True)  # "50 slots = ~100 Bags of Rice"
    
    status = Column(String(20), default="active")  # active, completed, cancelled
    
    created_at = Column(DateTime(timezone=True), default=utc_now)


class PriceAlert(Base):
    """Price alerts for storage locations"""
    __tablename__ = 'price_alerts'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    
    # Location preferences
    city = Column(String(100), nullable=True)
    state = Column(String(100), nullable=True)
    
    # Category preferences
    storage_category = Column(String(50), nullable=False)  # agricultural/non_agricultural
    perishable_type = Column(String(50), nullable=False)   # perishable/non_perishable
    
    # Price threshold
    max_price_per_slot = Column(Float, nullable=False)  # Alert when price drops below this
    
    # Alert settings
    is_active = Column(Boolean, default=True)
    notification_method = Column(String(20), default="push")  # push, email, both
    
    # Stats
    last_triggered = Column(DateTime(timezone=True), nullable=True)
    trigger_count = Column(Integer, default=0)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)



# ==================== WALLET TRANSACTIONS ====================

class WalletTransaction(Base):
    __tablename__ = 'wallet_transactions'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id'), nullable=False, index=True)
    
    transaction_type = Column(String(30), nullable=False)  # topup, delivery_fee, refund, withdrawal
    amount = Column(Float, nullable=False)
    balance_before = Column(Float, nullable=False)
    balance_after = Column(Float, nullable=False)
    
    # Reference info
    reference = Column(String(100), nullable=True)  # Payment reference
    order_id = Column(String(36), nullable=True)    # Related order if applicable
    description = Column(String(255), nullable=True)
    
    # Status
    status = Column(String(20), default="completed")  # pending, completed, failed
    
    created_at = Column(DateTime(timezone=True), default=utc_now)


# ==================== E-COMMERCE INTEGRATIONS ====================

class EcommerceIntegration(Base):
    __tablename__ = 'ecommerce_integrations'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id'), nullable=False, index=True)
    
    name = Column(String(100), nullable=False)  # Store/Platform name
    platform_type = Column(String(30), nullable=False)  # single_vendor, multi_vendor, shopify, woocommerce, jumia
    
    # API Keys
    api_key = Column(String(64), unique=True, nullable=False, index=True)
    api_secret = Column(String(128), nullable=True)  # For HMAC webhook validation
    
    # Webhook settings
    webhook_url = Column(String(500), nullable=True)  # Callback URL for status updates
    webhook_secret = Column(String(128), nullable=True)  # For signing callbacks
    
    # Settings
    auto_assign = Column(Boolean, default=True)  # Auto-assign to carrier roster
    default_routing_priority = Column(String(30), default="cheapest_first")
    delivery_cost_bearer = Column(String(20), default="customer")
    
    # Multi-vendor settings
    allow_split_shipments = Column(Boolean, default=True)
    
    # Stats
    total_orders = Column(Integer, default=0)
    is_active = Column(Boolean, default=True)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class EcommerceVendor(Base):
    """Vendors within a multi-vendor marketplace"""
    __tablename__ = 'ecommerce_vendors'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    integration_id = Column(String(36), ForeignKey('ecommerce_integrations.id'), nullable=False, index=True)
    
    vendor_id = Column(String(100), nullable=False)  # External vendor ID from marketplace
    vendor_name = Column(String(200), nullable=False)
    
    # Pickup location
    pickup_address = Column(String(500), nullable=True)
    pickup_city = Column(String(100), nullable=True)
    pickup_state = Column(String(100), nullable=True)
    pickup_lat = Column(Float, nullable=True)
    pickup_lng = Column(Float, nullable=True)
    pickup_phone = Column(String(20), nullable=True)
    
    # Preferred logistics partner
    preferred_partner_id = Column(String(36), nullable=True)
    
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class EcommerceOrder(Base):
    """Track e-commerce platform orders"""
    __tablename__ = 'ecommerce_orders'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    integration_id = Column(String(36), ForeignKey('ecommerce_integrations.id'), nullable=False, index=True)
    
    external_order_id = Column(String(100), nullable=False, index=True)  # Order ID from e-commerce platform
    strapq_order_id = Column(String(36), ForeignKey('orders.id'), nullable=True)  # Our internal order
    
    # For split shipments
    parent_order_id = Column(String(36), nullable=True)  # Parent order if this is a split
    vendor_id = Column(String(100), nullable=True)  # Vendor in multi-vendor setup
    
    # Customer info from e-commerce
    customer_name = Column(String(200), nullable=True)
    customer_phone = Column(String(20), nullable=True)
    customer_email = Column(String(200), nullable=True)
    
    # Status sync
    external_status = Column(String(50), nullable=True)
    last_webhook_sent = Column(DateTime(timezone=True), nullable=True)
    webhook_attempts = Column(Integer, default=0)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
