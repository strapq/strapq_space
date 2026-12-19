# /app/backend/models.py
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, 
    ForeignKey, Enum as SQLEnum, JSON, Index, Date, UniqueConstraint, Numeric
)
from sqlalchemy.orm import relationship
from database import Base
from services.field_crypto import EncryptedString
import enum

# Money is stored exactly (NUMERIC) so balances/sums never drift. asdecimal=False keeps
# Python-side values as float for the many read-only/display paths; money mutations go
# through services.money (Decimal, 2dp ROUND_HALF_UP) before being written back.
MONEY = Numeric(14, 2, asdecimal=False)   # naira, 2dp
RATE = Numeric(6, 4, asdecimal=False)     # fractions such as 0.0200 commission

def generate_uuid():
    return str(uuid.uuid4())

def utc_now():
    return datetime.now(timezone.utc)

# ==================== ENUMS ====================

class UserRole(str, enum.Enum):
    MERCHANT = "merchant"     # Business needing logistics (registered or unregistered)
    PROVIDER = "provider"     # Logistics business — transport and/or warehousing
    DRIVER = "driver"         # Independent driver/rider (inDrive-style)
    BASIC = "basic"           # Personal use — receive deliveries, track packages

class AssetType(str, enum.Enum):
    # Storage
    WAREHOUSE = "warehouse"
    FULFILLMENT_CENTRE = "fulfillment_centre"
    COLD_STORAGE = "cold_storage"
    DARK_STORE = "dark_store"
    MINI_STORAGE = "mini_storage"
    # Vehicles
    TRUCK = "truck"
    MINIVAN = "minivan"
    VAN = "van"
    BIKE = "bike"
    DRONE = "drone"
    TANKER = "tanker"
    BICYCLE = "bicycle"
    REEFER_TRUCK = "reefer_truck"
    BUS = "bus"
    CAR = "car"
    MOTORCYCLE = "motorcycle"
    TRICYCLE = "tricycle"

class AssetStatus(str, enum.Enum):
    AVAILABLE = "available"
    BUSY = "busy"
    MAINTENANCE = "maintenance"
    OFFLINE = "offline"

class OrderStatus(str, enum.Enum):
    PENDING = "pending"
    MATCHED = "matched"
    DRIVER_ASSIGNED = "driver_assigned"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

class OrderType(str, enum.Enum):
    DELIVERY = "delivery"
    STORAGE = "storage"
    BUNDLED = "bundled"

class TrustTier(str, enum.Enum):
    NEWBIE   = "newbie"    # Starting tier — everyone on signup
    COPPER   = "copper"    # Onboarding complete, first verified presence
    BRONZE   = "bronze"    # Earned Entry — first real activity milestone
    SILVER   = "silver"    # Active Contributor — consistent, trusted
    GOLD     = "gold"      # Trusted Core — high quality, minimal issues
    PLATINUM = "platinum"  # High Velocity — scaled, proven reliability
    DIAMOND  = "diamond"   # Ecosystem Anchor — enterprise-grade, top tier

class DriverType(str, enum.Enum):
    INDEPENDENT = "independent"  # Self-onboarded, platform-verified
    MANAGED     = "managed"      # Hired by a logistics provider company

class VerificationStatus(str, enum.Enum):
    PENDING      = "pending"       # Documents not yet submitted
    UNDER_REVIEW = "under_review"  # Submitted, awaiting admin review
    VERIFIED     = "verified"      # Approved and active
    REJECTED     = "rejected"      # Rejected with reason
    SUSPENDED    = "suspended"     # Previously verified, now suspended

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
    # Optional: personal senders and unregistered businesses may sign up with a phone number only
    # (they then log in with that phone). Unique when present (NULLs don't collide).
    email = Column(String(255), unique=True, nullable=True, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=False)
    phone = Column(String(50), nullable=False)
    business_name = Column(String(255), nullable=True)
    
    # ── BUSINESS INFO (structured) ──
    business_address = Column(String(500), nullable=True)
    business_city = Column(String(100), nullable=True)
    business_state = Column(String(100), nullable=True)
    business_description = Column(Text, nullable=True)
    business_type = Column(String(50), nullable=True)        # ecommerce, manufacturing, logistics,
                                                              # agriculture, fmcg, pharmaceutical, retail, other
    business_logo_url = Column(String(500), nullable=True)
    business_website = Column(String(300), nullable=True)
    business_slug = Column(String(100), unique=True, nullable=True, index=True)  # URL-safe for public page
    # Public business page extras, editable once verified: {"instagram": url, "facebook": url, "x": url,
    # "linkedin": url, "tiktok": url, "whatsapp": "234…"} — services/business_profile.py validates them
    social_links = Column(JSON, nullable=True)

    # ── ENHANCED BUSINESS PROFILE (for AI matching + public page) ──
    employee_count = Column(String(20), nullable=True)          # "1", "2-10", "11-50", "51-100", "101-500", "500+"
    annual_shipment_volume = Column(String(30), nullable=True)  # "1-50/month", "50-200/month", "200-1000/month", "1000+/month"
    average_order_weight_kg = Column(Float, nullable=True)
    industry_vertical = Column(String(50), nullable=True)       # ecommerce, manufacturing, agriculture, pharma, fmcg, retail, tech, other
    certifications = Column(JSON, nullable=True)                # ["ISO9001", "HACCP", "NAFDAC", "SON", "FMCG"]
    operating_hours = Column(String(30), nullable=True)         # "24/7", "8am-6pm", "custom"
    service_level_expectation = Column(String(20), nullable=True)  # "same_day", "next_day", "scheduled", "flexible"

    # ── PROVIDER SERVICE TYPES (checkboxes at registration) ──
    offers_transportation = Column(Boolean, default=False)    # Provider offers fleet/delivery
    offers_warehousing = Column(Boolean, default=False)       # Provider offers storage/warehousing

    # Roles and status
    roles = Column(JSON, default=["merchant"])  # Array of roles
    active_role = Column(String(50), default="merchant")
    intended_role = Column(String(50), nullable=True)  # Role chosen at registration
    trust_tier = Column(String(20), default="newbie")  # 7-tier: newbie→diamond
    trust_tier_updated_at = Column(DateTime(timezone=True), nullable=True)
    kyc_verified = Column(Boolean, default=False)
    insurance_verified = Column(Boolean, default=False)

    # ── DRIVER FIELDS ──
    driver_type = Column(String(20), default="independent")  # independent | managed
    company_id = Column(String(36), ForeignKey('users.id'), nullable=True)  # for managed drivers
    verification_status = Column(String(20), default="pending")  # pending|under_review|verified|rejected|suspended
    licence_number = Column(EncryptedString(512), nullable=True)   # encrypted at rest (services/field_crypto.py)
    driver_licence_verified = Column(Boolean, default=False)
    identity_verified = Column(Boolean, default=False)
    guarantor_verified = Column(Boolean, default=False)  # NIN / guarantor check
    selfie_verified = Column(Boolean, default=False)     # Face-match selfie

    # ── DRIVER VEHICLE INFO (inDrive-style, submitted post-registration) ──
    vehicle_type = Column(String(50), nullable=True)          # bike, car, van, bus, truck, bicycle, minivan
    vehicle_size_class = Column(String(20), nullable=True)    # micro|mini|medium|large|x_large|xx_large (services/vehicle_class.py)
    vehicle_wheels = Column(Integer, nullable=True)           # 2, 3, 4, 6, 10, 12, 14, 18, 22
    vehicle_seats = Column(Integer, nullable=True)            # Passenger seats (required for buses)
    vehicle_fuel_type = Column(String(20), nullable=True)     # petrol | diesel | cng | electric | hybrid | other | none
    vehicle_plate = Column(String(50), nullable=True)         # License plate number
    vehicle_make = Column(String(100), nullable=True)         # e.g. Toyota, Honda, Bajaj
    vehicle_model_name = Column(String(100), nullable=True)   # e.g. Corolla, Hilux, Boxer
    vehicle_year = Column(Integer, nullable=True)             # Year of manufacture
    vehicle_color = Column(String(50), nullable=True)         # Vehicle colour
    vehicle_body_type = Column(String(20), nullable=True)     # trucks: open | closed (reefer/van/bus: closed)
    vehicle_photo_url = Column(String(500), nullable=True)    # Photo of vehicle
    driver_licence_url = Column(String(500), nullable=True)   # Driver's licence photo
    driver_onboarding_complete = Column(Boolean, default=False)  # True when vehicle info submitted

    # ── IDENTITY VERIFICATION DOCUMENTS (admin-reviewed) ──
    director_name = Column(String(255), nullable=True)       # Director/owner name (merchants & providers)
    nin_number = Column(EncryptedString(512), nullable=True)   # National Identity Number — encrypted at rest
    nin_doc_url = Column(String(500), nullable=True)         # Uploaded NIN document image
    cac_number = Column(String(50), nullable=True)           # CAC registration number
    selfie_photo_url = Column(String(500), nullable=True)    # Captured selfie image
    selfie_verified_at = Column(DateTime(timezone=True), nullable=True)
    selfie_liveness_passed = Column(Boolean, default=False)  # On-device liveness check result
    # KYC v2 (services/kyc.py): profile + extra documents; photos carry their capture source in the key
    kyc_profile = Column(String(30), nullable=True)            # business_registered | driver | provider_unregistered …
    business_registered = Column(Boolean, nullable=True)       # registered with CAC (merchants & providers)
    business_structure = Column(String(30), nullable=True)     # sole_proprietor | business_name | limited_company | partnership | ngo
    legal_first_name = Column(String(100), nullable=True)      # as on NIN (drivers — wallet account name)
    legal_last_name = Column(String(100), nullable=True)
    nin_doc_back_url = Column(String(500), nullable=True)      # NIN card back
    cac_doc_url = Column(String(500), nullable=True)           # CAC certificate / registration document
    vehicle_reg_doc_url = Column(String(500), nullable=True)   # vehicle registration / proof of ownership
    bvn = Column(EncryptedString(512), nullable=True)          # optional, drivers — Paystack identity check
    kyc_checklist = Column(JSON, nullable=True)                # what the approving admin confirmed

    # Verification review tracking (admin workflow)
    verification_submitted_at = Column(DateTime(timezone=True), nullable=True)
    verification_reviewed_at = Column(DateTime(timezone=True), nullable=True)
    verification_reviewed_by = Column(String(36), nullable=True)  # Admin user_id
    verification_reject_reason = Column(Text, nullable=True)

    # ── MANAGED DRIVER INVITATION ──
    invited_by_provider_id = Column(String(36), nullable=True)  # Provider who invited this driver
    fleet_id = Column(String(20), nullable=True)                # Display ID within fleet (e.g., "DRV-001")
    invitation_token = Column(String(64), nullable=True)        # Email invite token
    invitation_accepted = Column(Boolean, default=False)
    # Fleet-system (FMS) sync: the company's own ID for this driver (unique per company_id).
    # fms_only drivers have no strapQ app login; their company's FMS dispatches them via /v1.
    external_id = Column(String(100), nullable=True, index=True)
    fms_only = Column(Boolean, default=False)

    # ── DRIVER AVAILABILITY (real-time) ──
    driver_status = Column(String(20), default="offline")  # online | busy | away | offline
    current_lat = Column(Float, nullable=True)              # Last known latitude
    current_lng = Column(Float, nullable=True)              # Last known longitude
    last_location_at = Column(DateTime(timezone=True), nullable=True)  # When location was last reported
    current_city = Column(String(100), nullable=True)       # Reverse-geocoded city (display), set on available/new_trip
    current_city_key = Column(String(100), nullable=True, index=True)  # Normalised city used for matching
    total_trips = Column(Integer, default=0)                # Lifetime completed trip count
    total_distance_km = Column(Float, default=0.0)          # Lifetime distance driven
    # How many accepted-but-unfinished orders the driver is willing to carry at once
    # (1-5). Managed drivers are further capped by their company's max_orders_per_driver.
    max_active_orders = Column(Integer, default=1)
    
    # Ratings
    rating = Column(Float, default=0.0)
    total_ratings = Column(Integer, default=0)
    
    # ── WALLET & DVA (Dedicated Virtual Account) ──
    wallet_balance = Column(MONEY, default=0.0)
    wallet_type = Column(String(20), default="standard")
    # standard (merchant/basic) | dva_independent | dva_master (provider)

    # DVA details (Paystack-issued bank account for receiving payments)
    dva_bank_name = Column(String(100), nullable=True)
    dva_account_number = Column(String(20), nullable=True)
    dva_account_name = Column(String(255), nullable=True)
    paystack_customer_code = Column(String(50), nullable=True)
    paystack_dva_id = Column(String(50), nullable=True)

    # Wallet minimum balance & debt tracking
    min_wallet_balance = Column(MONEY, default=0)   # ₦300 independent driver, ₦1000 provider
    current_debt = Column(MONEY, default=0)          # Running debt (providers only, max ₦2,000)
    max_debt_allowed = Column(MONEY, default=0)      # 0 for drivers (no debt), 2000 for providers
    debt_blocked = Column(Boolean, default=False)    # True when debt ceiling hit
    last_debt_at = Column(DateTime(timezone=True), nullable=True)

    # Personal bank account for withdrawals (separate from DVA)
    bank_name = Column(String(100), nullable=True)
    bank_account_number = Column(EncryptedString(512), nullable=True)   # encrypted at rest
    bank_account_name = Column(String(255), nullable=True)
    bank_code = Column(String(10), nullable=True)              # Paystack bank code
    paystack_recipient_code = Column(String(50), nullable=True)  # For Transfer API

    # ── NOTIFICATION PREFERENCES ──
    whatsapp_number = Column(String(50), nullable=True)  # May differ from phone
    notification_preference = Column(String(30), default="push_and_whatsapp")
    # Options: push | email | whatsapp | push_and_email | push_and_whatsapp
    # Registered providers (with vehicles) default to push_and_email
    # Everyone else defaults to push_and_whatsapp
    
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
    
    # ── STORAGE CAPACITY (three separate measurements) ──
    # 1. Floor area / slot system (1 slot = 1 sqm)
    floor_area_sqm = Column(Float, default=0)       # Square metres (L x W)
    length_m = Column(Float, nullable=True)          # Length in metres
    width_m = Column(Float, nullable=True)           # Width in metres
    height_m = Column(Float, nullable=True)          # Height in metres
    # 2. Volumetric capacity
    volume_cbm = Column(Float, nullable=True)        # Cubic metres
    # 3. Weight capacity — two separate units
    total_weight_kg = Column(Float, default=0)       # Kilograms
    capacity_mt = Column(Float, nullable=True)       # Metric tonnes (separate field)
    
    # Slot system (85% buffer; 1 slot = 1 sqm)
    total_slots = Column(Integer, default=0)
    available_slots = Column(Integer, default=0)
    booked_slots = Column(Integer, default=0)
    
    # Storage Categories (4-Quadrant)
    storage_category = Column(String(50), nullable=True)   # agricultural/non_agricultural
    perishable_type = Column(String(50), nullable=True)    # perishable/non_perishable
    
    # Items that can be stored (JSON list of item names/categories)
    allowed_items = Column(JSON, default=[])
    
    # Pricing
    price_per_km = Column(MONEY, nullable=True)     # For vehicles
    price_per_day = Column(MONEY, nullable=True)    # For storage (daily)
    price_per_slot = Column(MONEY, nullable=True)   # Per slot pricing (storage listings: per m² per month)
    price_per_month = Column(MONEY, nullable=True)  # Storage listings: whole space per month
    
    # Features
    features = Column(JSON, default=[])  # e.g., ["refrigerated", "gps_tracking"]
    is_trusted = Column(Boolean, default=False)
    
    # ── VEHICLE / FLEET FIELDS ──
    wheeler_type = Column(Integer, nullable=True)            # 2, 3, 4, 6, 10, 12, 14, 18, 22 wheelers
    size_class = Column(String(20), nullable=True, index=True)  # micro|mini|medium|large|x_large|xx_large
    seat_count = Column(Integer, nullable=True)              # Passenger seats (required for buses)
    registration_number = Column(String(50), nullable=True)  # Reg plate
    vehicle_make = Column(String(100), nullable=True)        # e.g. Toyota, DAF
    vehicle_model = Column(String(100), nullable=True)       # e.g. Hilux, CF65
    vehicle_year = Column(Integer, nullable=True)            # Year of manufacture
    last_service_date = Column(Date, nullable=True)          # Last maintenance date
    next_service_due = Column(Date, nullable=True)           # Scheduled next service
    
    # For cold storage
    temperature = Column(Float, nullable=True)

    # ── VETTING & MARKETPLACE FIELDS ──
    vetting_status = Column(String(30), default="unvetted")
    # unvetted | virtually_vetted | inspection_requested | inspected | suspended
    vetting_score = Column(Integer, default=0)        # 0–100 composite score
    vetting_notes = Column(Text, nullable=True)        # Admin notes
    vetting_reviewed_at = Column(DateTime(timezone=True), nullable=True)
    vetting_reviewed_by = Column(String(36), nullable=True)  # Admin user_id

    # Rental mode for marketplace
    rental_mode = Column(String(20), default="full")   # full | co_host | shared_slot
    min_booking_days = Column(Integer, default=1)
    occupancy_pct = Column(Float, default=0.0)         # 0.0–100.0

    # Photos / media (list of URLs)
    photos = Column(JSON, default=[])                  # Asset photos for marketplace
    # Storage listings (camera-only photos, outside + inside), storage zones, facilities, access
    fuel_type = Column(String(20), nullable=True)      # vehicles: petrol | diesel | cng | electric | hybrid | other | none
    photos_outside = Column(JSON, nullable=True)
    photos_inside = Column(JSON, nullable=True)
    storage_types = Column(JSON, nullable=True)        # dry | cold | climate_controlled | hazmat (several)
    facilities = Column(JSON, nullable=True)           # cctv, security_24_7, perimeter_fencing, …
    vehicle_access = Column(JSON, nullable=True)       # vehicle types that can reach the site
    video_url = Column(String(500), nullable=True)     # Virtual tour / walkthrough

    # IoT device config for cold storage
    iot_device_id = Column(String(100), nullable=True)  # Hardware device identifier
    iot_api_key = Column(String(100), nullable=True)    # Auth key for sensor devices
    temp_min_c = Column(Float, nullable=True)            # Alert threshold: min °C
    temp_max_c = Column(Float, nullable=True)            # Alert threshold: max °C
    humidity_max_pct = Column(Float, nullable=True)      # Alert threshold: max humidity %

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
    
    # Items as JSON (each item: name, quantity, unit, weight_kg, slots)
    items = Column(JSON, default=[])
    
    # Pickup location
    pickup_address = Column(String(500), nullable=True)
    pickup_city = Column(String(100), nullable=True)
    pickup_state = Column(String(100), nullable=True)
    pickup_lat = Column(Float, nullable=True)
    pickup_lng = Column(Float, nullable=True)
    pickup_landmark = Column(String(255), nullable=True)   # shown to drivers before they accept (Later jobs)
    # Upfront payment the driver asked for (agreed with the price): sender pays this % of the delivery
    # fee to the driver before pickup; the driver confirms receipt (upfront_paid_at).
    upfront_percent = Column(Integer, nullable=True)
    upfront_amount = Column(MONEY, nullable=True)
    upfront_paid_at = Column(DateTime(timezone=True), nullable=True)
    
    # Delivery location
    delivery_address = Column(String(500), nullable=True)
    delivery_city = Column(String(100), nullable=True)
    delivery_state = Column(String(100), nullable=True)
    delivery_lat = Column(Float, nullable=True)
    delivery_lng = Column(Float, nullable=True)
    delivery_landmark = Column(String(255), nullable=True)
    
    # Storage specific
    storage_duration_days = Column(Integer, nullable=True)
    slots_booked = Column(Integer, nullable=True)
    
    # Pricing
    total_price = Column(MONEY, default=0)
    delivery_fee = Column(MONEY, default=0)

    # Delivery urgency
    is_instant = Column(Boolean, default=True)  # True = now, False = scheduled/flexible

    # Vehicle requirements for matching (optional): minimum size class and seats
    vehicle_size = Column(String(20), nullable=True)   # micro..xx_large — vehicle must be at least this size
    min_seats = Column(Integer, nullable=True)         # e.g. passenger/bus jobs
    vehicle_type = Column(String(50), nullable=True)   # e.g. tricycle — only this type (or its synonyms) is offered
    # Multi-select: any of these types (and synonyms) may take the job. vehicle_type = first one.
    vehicle_types = Column(JSON, nullable=True)

    # Commerce / API origin (services/shipment_service.py)
    source = Column(String(20), nullable=True, default="web")   # web | api | bulk | legacy_ecommerce | legacy_external
    store_id = Column(String(36), ForeignKey('stores.id', ondelete='SET NULL'), nullable=True, index=True)
    external_order_id = Column(String(100), nullable=True, index=True)   # merchant's own order ref (e.g. JUM-123)
    meta = Column(JSON, nullable=True)                 # free-form merchant metadata echoed in API + webhooks
    
    # Assignment
    assigned_assets = Column(JSON, default=[])            # Array of asset IDs
    assigned_partner_id = Column(String(36), nullable=True)   # Logistics partner
    assigned_driver_id = Column(String(36), ForeignKey('users.id'), nullable=True)  # Specific driver/rider
    # True = keep offering to drivers automatically (re-dispatch cycle + background
    # search) until one accepts. The merchant can switch it off per order.
    auto_dispatch = Column(Boolean, default=False)
    
    # Tracking timeline events: [{status, timestamp, actor, note}]
    timeline_events = Column(JSON, default=[])
    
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

    # Pickup handover: driver declares the item count, vendor confirms it
    pickup_driver_item_count = Column(Integer, nullable=True)
    pickup_item_count = Column(Integer, nullable=True)            # confirmed (matching) count
    pickup_confirmed_by = Column(String(36), nullable=True)       # vendor user_id

    # Recipient (who receives the delivery code). Falls back to the merchant if unset.
    recipient_user_id = Column(String(36), ForeignKey('users.id'), nullable=True)
    recipient_email = Column(String(255), nullable=True)
    
    # Notes and dates
    notes = Column(Text, nullable=True)
    preferred_date = Column(String(50), nullable=True)            # "Later": start of the date window
    date_window_end = Column(String(50), nullable=True)           # "Later": optional end of the window
    estimated_delivery = Column(String(100), nullable=True)

    # Who sees the request: general (open marketplace) | my_drivers (sender's saved drivers) | both
    delivery_audience = Column(String(20), nullable=True, default="general")
    target_driver_ids = Column(JSON, nullable=True)               # saved drivers picked by the sender
    return_trip_id = Column(String(36), nullable=True, index=True)  # booked on a driver's return trip

    # Off-platform delivery (recipient not on app)
    off_platform_recipient_name  = Column(String(255), nullable=True)
    # Who receives it: the sender themselves, or an off-platform recipient with a tracker link
    recipient_is_sender = Column(Boolean, nullable=True)
    recipient_track_token = Column(String(64), nullable=True, unique=True, index=True)  # /r/{token}
    recipient_track_attempts = Column(Integer, nullable=True, default=0)                # wrong last-4 tries
    recipient_track_locked_until = Column(DateTime(timezone=True), nullable=True)
    off_platform_recipient_phone = Column(String(30), nullable=True)
    off_platform_confirmed       = Column(Boolean, default=False)
    off_platform_confirmed_at    = Column(DateTime(timezone=True), nullable=True)
    off_platform_photo_url       = Column(String(500), nullable=True)  # Driver proof photo

    # Warehouse/storage delivery (delivery destination is a storage asset)
    delivery_asset_id            = Column(String(36), ForeignKey('assets.id'), nullable=True)
    # If set, the asset owner (or co-host) confirms receipt in-app instead of OTP
    storage_receipt_confirmed    = Column(Boolean, default=False)
    storage_receipt_confirmed_at = Column(DateTime(timezone=True), nullable=True)
    storage_receipt_confirmed_by = Column(String(36), nullable=True)  # user_id who confirmed

    # Payment
    paid = Column(Boolean, default=False)
    payment_reference = Column(String(100), nullable=True)

    # ── PAYMENT METHOD & BEARER ──
    payment_method = Column(String(20), default="online")    # online | cash | bank_transfer | wallet
    payment_bearer = Column(String(20), default="merchant")  # merchant | customer | recipient

    # ── COMMISSION TRACKING ──
    commission_amount = Column(MONEY, default=0)             # Calculated: delivery_fee × 2%
    commission_rate = Column(RATE, default=0.02)            # 2% for all
    commission_deducted = Column(Boolean, default=False)
    commission_deducted_at = Column(DateTime(timezone=True), nullable=True)
    commission_wallet_id = Column(String(36), nullable=True)  # Which wallet was charged

    # ── SETTLEMENT WINDOW ──
    settlement_deadline = Column(DateTime(timezone=True), nullable=True)  # confirmed_at + 7 days
    settlement_status = Column(String(20), default="pending")  # pending | settled | overdue | reconciled
    reconciliation_notes = Column(Text, nullable=True)
    reconciled_amount = Column(MONEY, nullable=True)         # Adjusted amount if manual reconciliation
    reconciled_by = Column(String(36), nullable=True)        # Admin user_id
    reconciled_at = Column(DateTime(timezone=True), nullable=True)

    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    
    # Relationships
    merchant = relationship('User', back_populates='orders', foreign_keys=[merchant_id])


class PriceNegotiation(Base):
    """
    Price negotiation between merchant and independent driver.

    Flow:
    1. Merchant creates order with offered price
    2. Independent driver sees job, can accept or counter-offer
    3. Back-and-forth up to 3 rounds
    4. Once agreed → order matched, delivery_fee = agreed_price

    Not used for logistics providers (they have preset static/dynamic rates).
    """
    __tablename__ = 'price_negotiations'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    order_id = Column(String(36), ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    driver_id = Column(String(36), ForeignKey('users.id'), nullable=False, index=True)

    merchant_price = Column(MONEY, nullable=False)      # Merchant's offered price
    driver_price = Column(MONEY, nullable=True)         # Driver's counter-offer
    agreed_price = Column(MONEY, nullable=True)         # Final agreed price
    latest_price = Column(MONEY, nullable=True)         # Most recent price in negotiation
    latest_by = Column(String(20), nullable=True)       # "merchant" or "driver"

    status = Column(String(20), default="pending", index=True)
    # pending | driver_countered | merchant_countered | accepted | declined | expired

    round_count = Column(Integer, default=0)            # total messages (opening price + counters)
    merchant_counters = Column(Integer, default=0)      # counter-offers by the sender (max NEGOTIATION_MAX_COUNTERS)
    driver_counters = Column(Integer, default=0)        # counter-offers by the driver after the opening price
    upfront_percent = Column(Integer, nullable=True)    # driver's upfront condition (0-100 % of the price)
    expires_at = Column(DateTime(timezone=True), nullable=True)  # Auto-expire after X minutes

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = (
        Index('idx_negotiation_order_driver', 'order_id', 'driver_id'),
    )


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
    
    # ── V1 PUBLIC API FIELDS ──
    key_hash = Column(String(64), nullable=True, index=True)          # SHA-256 hash for secure lookup
    scopes = Column(JSON, default=["all"])                             # ["shipments:write", "tracking:read", ...]
    rate_limit_rpm = Column(Integer, default=60)                       # Requests per minute
    environment = Column(String(10), default="live")                   # "live" or "test"
    last_used_at = Column(DateTime(timezone=True), nullable=True)
    total_requests = Column(Integer, default=0)                        # Lifetime counter
    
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
    coverage_states = Column(JSON, default=[])  # ["Lagos", "Ogun", "FCT"] — primary service area (see services/coverage.py)
    coverage_zones = Column(JSON, default=[])  # optional city routes: [{"origin_cities": ["Agege", "Ikeja"], "destination_cities": ["Lekki", "VI"]}]
    
    # Pricing model
    pricing_model = Column(String(20), default="static")  # static / dynamic
    
    # Static pricing (zonal flat rates)
    static_rates = Column(JSON, default={})  # {"Agege->Ikeja": 1500, "Agege->Lekki": 3500}
    
    # Dynamic pricing parameters
    base_drop_fee = Column(MONEY, default=0)  # Base fee
    price_per_km = Column(MONEY, default=0)   # Per kilometer
    price_per_slot = Column(MONEY, default=0) # Per slot of space
    
    # Capacity
    max_concurrent_jobs = Column(Integer, default=10)
    current_active_jobs = Column(Integer, default=0)

    # Dispatch settings for the company's own drivers
    allow_driver_negotiation = Column(Boolean, default=True)   # drivers may counter the rate-card price
    negotiation_max_markup_pct = Column(Integer, default=30)   # counter capped at rate card + this %
    max_orders_per_driver = Column(Integer, default=3)         # cap on concurrent orders per driver
    # strapq_app: offer jobs to drivers in the app | own_system: send jobs to the company's FMS (webhook)
    # hybrid: both at once, first claim wins. See services/fms.py.
    dispatch_mode = Column(String(20), default="strapq_app")
    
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
    
    transaction_type = Column(String(30), nullable=False)  # topup, delivery_fee, refund, withdrawal
    amount = Column(MONEY, nullable=False)
    balance_before = Column(MONEY, nullable=False, default=0)
    balance_after = Column(MONEY, nullable=False)
    
    description = Column(String(500), nullable=True)
    reference = Column(String(100), nullable=True)
    order_id = Column(String(36), nullable=True)
    status = Column(String(20), default="completed")  # pending, completed, failed
    
    created_at = Column(DateTime(timezone=True), default=utc_now)
    
    # Relationships
    user = relationship('User', back_populates='wallet_transactions')

    # P0-3: one ledger row per (Paystack reference, type) — see migration b8c9d0e1f2a3
    __table_args__ = (
        Index('uq_wallet_tx_reference_type', 'reference', 'transaction_type', unique=True),
    )


class Payment(Base):
    __tablename__ = 'payments'
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey('users.id'), nullable=False, index=True)
    order_id = Column(String(36), nullable=True)
    
    reference = Column(String(100), unique=True, nullable=False, index=True)
    amount = Column(MONEY, nullable=False)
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
    max_price_per_slot = Column(MONEY, nullable=False)  # Alert when price drops below this
    
    # Alert settings
    is_active = Column(Boolean, default=True)
    notification_method = Column(String(20), default="push")  # push, email, both
    
    # Stats
    last_triggered = Column(DateTime(timezone=True), nullable=True)
    trigger_count = Column(Integer, default=0)
    
    created_at = Column(DateTime(timezone=True), default=utc_now)



# (WalletTransaction is defined above — no duplicate needed)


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


class Store(Base):
    """
    A pickup location / sub-vendor belonging to an account.

    Single-vendor merchants may have zero or one store (or several branches).
    Multi-vendor marketplaces (Jumia / Konga style) register each vendor as a
    store, keyed by their own `external_id`, and send `store_id` (or the
    external id) on each shipment so pickup details are filled in automatically.
    """
    __tablename__ = 'stores'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    account_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    external_id = Column(String(100), nullable=True)   # marketplace's own vendor/store id

    name = Column(String(200), nullable=False)
    contact_name = Column(String(200), nullable=True)
    phone = Column(String(30), nullable=True)
    email = Column(String(255), nullable=True)

    pickup_address = Column(String(500), nullable=True)
    pickup_city = Column(String(100), nullable=True)
    pickup_state = Column(String(100), nullable=True)
    pickup_lat = Column(Float, nullable=True)
    pickup_lng = Column(Float, nullable=True)

    is_default = Column(Boolean, default=False)
    status = Column(String(20), default="active")     # active | inactive
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = (
        UniqueConstraint('account_id', 'external_id', name='uq_store_account_external'),
    )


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


# ==================== ASSET STAFF / TEAM MANAGEMENT ====================

class AssetStaff(Base):
    """
    Sub-user management for storage and vehicle assets.

    An asset owner (warehouse owner, fleet manager, or both) can invite
    platform-registered users as staff members for specific assets.
    Each staff member has a role and a permission set that controls what
    actions they can take on that asset.

    Use cases:
    - Warehouse owner adds a gate manager who can confirm delivery receipts
    - Fleet company adds an operations officer who can update vehicle status
    - Cold storage owner adds a refrigeration engineer who receives IoT alerts
    - Multi-asset operator adds a supervisor who manages both buildings AND vehicles

    Staff roles:
      manager     – Full operational control (bookings, receipts, occupancy, IoT)
      gatekeeper  – Can confirm receipts and update occupancy only
      staff       – Can view and update occupancy/status only
      security    – Read-only access + can flag incidents
      driver_lead – For fleet: can assign drivers and update vehicle status

    Permissions (checked via `has_permission(staff, permission)` helper):
      confirm_receipt  – Can confirm storage delivery on behalf of owner
      manage_bookings  – Can accept/reject/modify storage bookings
      update_occupancy – Can update occupancy_pct and slot counts
      view_iot         – Can see IoT sensor readings and alerts
      manage_iot       – Can update IoT thresholds and device config
      manage_drivers   – Can assign/reassign drivers (fleet assets)
      update_status    – Can change asset status (available/busy/maintenance)
      view_only        – Read-only access to asset details and orders
    """
    __tablename__ = 'asset_staff'

    id          = Column(String(36), primary_key=True, default=generate_uuid)
    asset_id    = Column(String(36), ForeignKey('assets.id', ondelete='CASCADE'), nullable=False, index=True)
    owner_id    = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    # owner_id = the asset owner who invited this staff
    staff_user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    # staff_user_id = the platform user being added as staff

    staff_role  = Column(String(30), nullable=False)
    # manager | gatekeeper | staff | security | driver_lead

    permissions = Column(JSON, default=[])
    # e.g. ["confirm_receipt", "update_occupancy", "view_iot"]

    # Invite state
    status      = Column(String(20), default="pending")
    # pending (invited but not yet accepted) | active | revoked

    invited_at  = Column(DateTime(timezone=True), default=utc_now)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at  = Column(DateTime(timezone=True), nullable=True)

    # Optional display label (e.g. "Night Shift Manager", "Main Gate")
    label       = Column(String(100), nullable=True)

    created_at  = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        # Prevent duplicate staff entry for same user+asset combination
        Index('idx_staff_asset_user', 'asset_id', 'staff_user_id', unique=True),
    )


# ==================== CHAT ====================

class ChatMessage(Base):
    """
    Per-order chat between merchant, driver, and logistics provider.

    Current transport: HTTP polling (client polls GET /api/orders/{id}/chat every N seconds).
    Future upgrade path: Replace polling with WebSocket or Kafka consumer.
      - Kafka topic per order: 'chat.{order_id}'
      - Producers: any party posting a message
      - Consumers: SSE broadcast or WebSocket push per connected client
    Each message written here becomes an event on that topic when Kafka is added.
    """
    __tablename__ = 'chat_messages'

    id         = Column(String(36), primary_key=True, default=generate_uuid)
    order_id   = Column(String(36), ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    sender_id  = Column(String(36), ForeignKey('users.id'), nullable=True)   # null = system message
    sender_role = Column(String(30), nullable=True)  # merchant | driver | provider | system

    message    = Column(Text, nullable=False)
    is_system  = Column(Boolean, default=False)  # True for status-change auto-messages

    # Read tracking — list of user_ids who have read this message
    read_by    = Column(JSON, default=[])

    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)

    __table_args__ = (
        Index('idx_chat_order_time', 'order_id', 'created_at'),
    )


# ==================== OFF-PLATFORM DELIVERY CONFIRMATION ====================

class DeliveryConfirmToken(Base):
    """
    Shareable one-time OTP link for delivery confirmation by non-app recipients.
    Merchant generates a link → shares with recipient via WhatsApp/SMS.
    Recipient visits /confirm/{token} → enters 6-digit PIN → confirms receipt.
    Driver can also upload a proof photo as alternative confirmation.
    """
    __tablename__ = 'delivery_confirm_tokens'

    id          = Column(String(36), primary_key=True, default=generate_uuid)
    order_id    = Column(String(36), ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    token       = Column(String(64), unique=True, nullable=False, index=True)  # URL-safe random token
    pin         = Column(String(6), nullable=False)                             # 6-digit OTP

    # Recipient info (pre-filled from order)
    recipient_name  = Column(String(255), nullable=True)
    recipient_phone = Column(String(30), nullable=True)

    # State
    used        = Column(Boolean, default=False)
    used_at     = Column(DateTime(timezone=True), nullable=True)
    expires_at  = Column(DateTime(timezone=True), nullable=False)   # 48h from creation

    # Driver photo proof (alternative to PIN confirmation)
    proof_photo_url = Column(String(500), nullable=True)
    photo_confirmed = Column(Boolean, default=False)

    created_at  = Column(DateTime(timezone=True), default=utc_now)


# ==================== DELIVERY HANDOVER CODES ====================

class DeliveryCode(Base):
    """
    One-time 6-digit code per (order, recipient), issued when a carrier is
    assigned. The recipient sees it in-app / by email / on the /confirm link
    and reads it to the driver, who enters it to complete delivery.

    code_hash      HMAC-SHA256(SECRET_KEY, id:code) — used for verification
    code_encrypted Fernet ciphertext — lets the *recipient* re-view the code;
                   never returned to the carrier
    Locks after DELIVERY_CODE_MAX_ATTEMPTS wrong entries; the merchant can reissue.
    """
    __tablename__ = 'delivery_codes'

    id                = Column(String(36), primary_key=True, default=generate_uuid)
    order_id          = Column(String(36), ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    recipient_user_id = Column(String(36), ForeignKey('users.id'), nullable=True, index=True)
    recipient_email   = Column(String(255), nullable=True)
    recipient_name    = Column(String(255), nullable=True)

    code_hash         = Column(String(64), nullable=False)
    code_encrypted    = Column(Text, nullable=False)

    attempts          = Column(Integer, default=0, nullable=False)
    expires_at        = Column(DateTime(timezone=True), nullable=False)
    locked_at         = Column(DateTime(timezone=True), nullable=True)
    used_at           = Column(DateTime(timezone=True), nullable=True)
    revoked_at        = Column(DateTime(timezone=True), nullable=True)   # superseded by a reissue
    created_at        = Column(DateTime(timezone=True), default=utc_now)


# ==================== IN-APP NOTIFICATIONS ====================

class Notification(Base):
    """In-app inbox entry. Written by `notify_user` alongside (optional) web push."""
    __tablename__ = 'notifications'

    id         = Column(String(36), primary_key=True, default=generate_uuid)
    user_id    = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    title      = Column(String(200), nullable=False)
    body       = Column(Text, nullable=True)
    link       = Column(String(500), nullable=True)
    read_at    = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)


# ==================== ASSET VETTING DOCUMENTS ====================

class AssetDocument(Base):
    """
    Documents uploaded as part of asset vetting.
    Each document has a type, file URL, and admin review status.
    Vetting score is recalculated each time a document is approved/rejected.
    """
    __tablename__ = 'asset_documents'

    id         = Column(String(36), primary_key=True, default=generate_uuid)
    asset_id   = Column(String(36), ForeignKey('assets.id', ondelete='CASCADE'), nullable=False, index=True)
    uploaded_by = Column(String(36), ForeignKey('users.id'), nullable=False)

    doc_type   = Column(String(50), nullable=False)
    # Types: proof_of_ownership | floor_plan | safety_certificate | food_safety_cert
    #        cold_chain_cert | insurance_doc | exterior_photo | interior_photo
    #        video_walkthrough | nafdac_cert | fire_safety | pest_control

    file_url   = Column(String(500), nullable=False)   # Uploaded file URL
    file_name  = Column(String(255), nullable=True)

    # Admin review
    status     = Column(String(20), default="pending")  # pending | approved | rejected
    reviewed_by = Column(String(36), nullable=True)     # Admin user_id
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    reject_reason = Column(Text, nullable=True)

    # Score contribution of this document when approved
    score_weight = Column(Integer, default=10)  # Points added to vetting_score on approval

    created_at = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        Index('idx_doc_asset_type', 'asset_id', 'doc_type'),
    )


# ==================== IOT SENSOR READINGS ====================

class IoTSensorReading(Base):
    """
    Real-time sensor readings from cold storage facilities.

    Data flow:
      Hardware sensor → POST /api/iot/{asset_id}/readings (authenticated via iot_api_key)
      → Stored here → GET /api/iot/{asset_id}/readings/live returns latest reading
      → Alert thresholds checked → push notification if breached

    This is the production table. Readings from real hardware and from
    cloud-connected data loggers (e.g., Dragino, Rak Wireless, Efento)
    both write to this same schema. The source field distinguishes them.

    Future: readings will also be published to a message broker
    (e.g., MQTT → Kafka → consumer → this table) for high-frequency sensors.
    """
    __tablename__ = 'iot_sensor_readings'

    id          = Column(String(36), primary_key=True, default=generate_uuid)
    asset_id    = Column(String(36), ForeignKey('assets.id', ondelete='CASCADE'), nullable=False, index=True)

    # Sensor data
    temperature_c   = Column(Float, nullable=True)     # °C
    humidity_pct    = Column(Float, nullable=True)     # Relative humidity %
    co2_ppm         = Column(Float, nullable=True)     # CO₂ concentration (ppm)
    door_open       = Column(Boolean, nullable=True)   # Door sensor state
    power_ok        = Column(Boolean, default=True)    # Power/generator status
    battery_pct     = Column(Float, nullable=True)     # Sensor device battery %

    # Source identification
    source          = Column(String(50), nullable=True)
    # e.g.: 'dragino_lht65' | 'rak_wireless_7204' | 'efento_nrf52' | 'custom_http'

    device_id       = Column(String(100), nullable=True)   # Hardware device serial / ID
    raw_payload     = Column(JSON, nullable=True)          # Full raw data from device

    # Alert state at time of reading
    alert_triggered = Column(Boolean, default=False)
    alert_type      = Column(String(50), nullable=True)    # 'temp_high' | 'temp_low' | 'humidity_high' | 'door_open'

    recorded_at     = Column(DateTime(timezone=True), nullable=False, index=True)
    # recorded_at = device timestamp (may differ from created_at if data arrives late)

    created_at      = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        Index('idx_iot_asset_time', 'asset_id', 'recorded_at'),
    )


# ==================== DELIVERY SCHEDULES (Business Logistics) ====================

class DeliverySchedule(Base):
    """
    Delivery schedules created by logistics provider businesses.
    Users can browse these schedules and book slots to send packages
    on specific departure dates.

    Flow:
    1. Provider creates schedule (route, timing, capacity, pricing)
    2. Users browse schedules filtered by route/date
    3. User books N slots on a specific departure date
    4. Provider fulfils the delivery on schedule day
    """
    __tablename__ = 'delivery_schedules'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    provider_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)

    # Route
    route_name = Column(String(255), nullable=False)         # e.g. "Lagos → Ibadan Express"
    origin_address = Column(String(500), nullable=True)
    origin_city = Column(String(100), nullable=False)
    origin_state = Column(String(100), nullable=False)
    destination_address = Column(String(500), nullable=True)
    destination_city = Column(String(100), nullable=False)
    destination_state = Column(String(100), nullable=False)

    # Timing
    schedule_type = Column(String(20), default="recurring")  # one_time | recurring
    departure_time = Column(String(10), nullable=False)      # "08:00" (HH:MM)
    estimated_arrival = Column(String(10), nullable=True)     # "14:00"
    days_of_week = Column(JSON, default=[])                  # [1,3,5] = Mon/Wed/Fri (for recurring)
    one_time_date = Column(Date, nullable=True)              # For one_time schedules

    # Capacity & Pricing
    total_slots = Column(Integer, default=20)
    price_per_slot = Column(MONEY, default=0)
    vehicle_type = Column(String(50), nullable=True)         # truck, van, bike, etc.

    # Status
    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = (
        Index('idx_schedule_provider', 'provider_id'),
        Index('idx_schedule_route', 'origin_city', 'destination_city'),
    )


class ScheduleBooking(Base):
    """
    User bookings on a specific departure of a delivery schedule.
    Each booking reserves N slots on a particular date.
    """
    __tablename__ = 'schedule_bookings'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    schedule_id = Column(String(36), ForeignKey('delivery_schedules.id', ondelete='CASCADE'), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    order_id = Column(String(36), ForeignKey('orders.id'), nullable=True)  # Linked strapQ order if created

    slots_booked = Column(Integer, default=1)
    departure_date = Column(Date, nullable=False)            # Which specific departure date

    # Package details
    package_description = Column(String(500), nullable=True)
    recipient_name = Column(String(255), nullable=True)
    recipient_phone = Column(String(30), nullable=True)
    pickup_address = Column(String(500), nullable=True)

    status = Column(String(20), default="confirmed")         # confirmed | cancelled | completed
    total_price = Column(MONEY, default=0)
    paid = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        Index('idx_booking_schedule_date', 'schedule_id', 'departure_date'),
        Index('idx_booking_user', 'user_id'),
    )


class DriverTrip(Base):
    """Log of every driver trip — completed, cancelled, or in-progress.
    Used for analytics, earnings tracking, and matching score (completion rate)."""
    __tablename__ = 'driver_trips'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    driver_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    order_id = Column(String(36), ForeignKey('orders.id', ondelete='SET NULL'), nullable=True, index=True)

    # Trip lifecycle
    status = Column(String(20), default="started")  # started | completed | cancelled
    started_at = Column(DateTime(timezone=True), default=utc_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    cancel_reason = Column(String(255), nullable=True)

    # Route data
    pickup_lat = Column(Float, nullable=True)
    pickup_lng = Column(Float, nullable=True)
    dropoff_lat = Column(Float, nullable=True)
    dropoff_lng = Column(Float, nullable=True)
    distance_km = Column(Float, nullable=True)          # Actual distance driven
    duration_minutes = Column(Float, nullable=True)      # Trip duration

    # Earnings
    earnings = Column(MONEY, default=0.0)                # What the driver earned
    commission_deducted = Column(MONEY, default=0.0)     # StrapQ commission taken

    created_at = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        Index('idx_trip_driver_status', 'driver_id', 'status'),
        Index('idx_trip_driver_date', 'driver_id', 'started_at'),
    )


class OrderOffer(Base):
    """
    One row per (order, driver) offer. The dispatcher keeps up to 3 rows in
    status 'offered' per order; when a driver rejects or the merchant removes
    one, the next-best driver in the pickup city is offered to refill the slot.
    A driver is never offered the same order twice (unique constraint).
    """
    __tablename__ = 'order_offers'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    order_id = Column(String(36), ForeignKey('orders.id', ondelete='CASCADE'), nullable=False, index=True)
    driver_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    asset_id = Column(String(36), nullable=True)

    # offered | accepted | rejected (by driver) | removed (by merchant) | superseded | expired
    status = Column(String(20), default="offered", nullable=False)
    rank = Column(Integer, nullable=True)            # 1 = best at time of offer
    score = Column(Float, nullable=True)
    distance_km = Column(Float, nullable=True)
    eta_minutes = Column(Integer, nullable=True)
    reason = Column(String(255), nullable=True)

    offered_at = Column(DateTime(timezone=True), default=utc_now)
    responded_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint('order_id', 'driver_id', name='uq_offer_order_driver'),
        Index('idx_offer_order_status', 'order_id', 'status'),
        Index('idx_offer_driver_status', 'driver_id', 'status'),
    )


# ==================== V1 PUBLIC API — WEBHOOK SUBSCRIPTIONS ====================

class WebhookSubscription(Base):
    """
    Outbound webhook subscriptions for the /v1/ public API.

    External integrators subscribe to events (shipment.delivered, iot.alert, etc.)
    and strapQ pushes JSON payloads to their URL with HMAC-SHA256 signatures.

    Auto-disabled after 10 consecutive delivery failures.
    """
    __tablename__ = 'webhook_subscriptions'

    id          = Column(String(36), primary_key=True, default=generate_uuid)
    user_id     = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    api_key_id  = Column(String(36), ForeignKey('api_keys.id', ondelete='CASCADE'), nullable=True)

    url         = Column(String(500), nullable=False)         # Destination URL (HTTPS required in prod)
    secret      = Column(String(128), nullable=False)         # HMAC-SHA256 signing secret
    events      = Column(JSON, default=[])                    # ["shipment.delivered", "iot.alert"]
    description = Column(String(255), nullable=True)          # Human-readable label

    is_active   = Column(Boolean, default=True)

    # Health tracking
    last_delivery_at   = Column(DateTime(timezone=True), nullable=True)
    last_status_code   = Column(Integer, nullable=True)       # Last HTTP response code
    consecutive_failures = Column(Integer, default=0)         # Auto-disable after 10

    created_at  = Column(DateTime(timezone=True), default=utc_now)
    updated_at  = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = (
        Index('idx_webhook_user', 'user_id'),
    )


class WebhookDeliveryLog(Base):
    """
    Log of every outbound webhook delivery attempt.
    Used for debugging and retry tracking.
    """
    __tablename__ = 'webhook_delivery_logs'

    id               = Column(String(36), primary_key=True, default=generate_uuid)
    subscription_id  = Column(String(36), ForeignKey('webhook_subscriptions.id', ondelete='CASCADE'), nullable=False, index=True)

    event_type       = Column(String(50), nullable=False)     # e.g. "shipment.delivered"
    payload          = Column(JSON, nullable=False)

    status_code      = Column(Integer, nullable=True)
    response_body    = Column(Text, nullable=True)            # First 1KB of response

    attempt          = Column(Integer, default=1)             # Retry attempt number
    delivered        = Column(Boolean, default=False)

    created_at       = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        Index('idx_webhook_log_sub', 'subscription_id', 'created_at'),
    )


# ==================== TEAM MEMBERS & CUSTOM ROLES ====================

class BusinessRole(Base):
    """
    A named permission set defined by a business owner (merchant or individual
    account), e.g. "Agent" = [orders:view, orders:create, drivers:view].
    Permission keys live in services.permissions.PERMISSIONS. is_system marks the
    preset roles seeded for every owner (Manager / Agent / Dispatcher / Finance).
    """
    __tablename__ = 'business_roles'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    owner_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    description = Column(String(255), nullable=True)
    permissions = Column(JSON, default=list)
    is_system = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        UniqueConstraint('owner_id', 'name', name='uq_business_role_owner_name'),
    )


class BusinessMember(Base):
    """
    A team member of a business. Created as 'pending' with an invite token;
    member_user_id is set when the invite is accepted. Members act for the owner
    via the X-Act-As header with the permissions of their role.
    """
    __tablename__ = 'business_members'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    owner_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    member_user_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=True, index=True)
    role_id = Column(String(36), ForeignKey('business_roles.id'), nullable=False, index=True)
    invite_email = Column(String(255), nullable=True)
    invite_token = Column(String(64), nullable=True, unique=True)
    status = Column(String(20), default="pending", nullable=False)   # pending | active | revoked
    label = Column(String(120), nullable=True)                       # e.g. "Ikeja front desk"
    invited_by = Column(String(36), nullable=True)
    invited_at = Column(DateTime(timezone=True), default=utc_now)
    accepted_at = Column(DateTime(timezone=True), nullable=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint('owner_id', 'member_user_id', name='uq_business_member_owner_user'),
        Index('idx_business_member_user_status', 'member_user_id', 'status'),
    )


# ==================== STORAGE LISTINGS (Phase 1: list + request) ====================

class StorageRequest(Base):
    """
    A business asking a storage owner for space in one of their listings.
    The owner accepts or declines; accepting reveals both parties' contacts and
    may require the listing's monthly subscription (see services.storage_billing).
    Payment for the space itself is agreed off-platform in Phase 1.
    """
    __tablename__ = 'storage_requests'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    asset_id = Column(String(36), ForeignKey('assets.id', ondelete='CASCADE'), nullable=False, index=True)
    owner_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    requester_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)

    space_sqm = Column(Float, nullable=True)            # floor space wanted (m²); None = whole space
    start_date = Column(Date, nullable=True)
    duration_months = Column(Integer, nullable=True)
    goods_description = Column(String(500), nullable=False)
    notes = Column(Text, nullable=True)
    contact_phone = Column(String(30), nullable=True)

    # pending → accepted (owner said yes, awaiting renter payment) → active (paid; contacts shared)
    #         → expired (paid period ended, not renewed) | declined | cancelled
    status = Column(String(20), default="pending", nullable=False, index=True)
    decline_reason = Column(String(255), nullable=True)
    charged_amount = Column(MONEY, nullable=True)       # owner subscription charged when accepting (legacy, 0 = free)

    # Rent paid through strapQ (services/storage_rent.py): renter pays rent + platform fee from wallet
    billing_period = Column(String(10), default="monthly")   # monthly | yearly
    rent_per_period = Column(MONEY, nullable=True)           # fixed when the owner accepts
    platform_fee_rate = Column(RATE, nullable=True)          # e.g. 0.0300 (3%, paid by the renter)
    paid_until = Column(DateTime(timezone=True), nullable=True)
    total_rent_paid = Column(MONEY, default=0)               # credited to the owner
    total_fees_paid = Column(MONEY, default=0)               # strapQ revenue
    last_paid_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    responded_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index('idx_storage_request_owner_status', 'owner_id', 'status'),
    )


class StorageSubscription(Base):
    """
    Billing state of one storage listing. Listing is free; the first accepted
    customer is free; afterwards accepting a customer needs an active paid month
    (₦5,000 warehouse-class / ₦2,000 smaller spaces, from the owner's wallet).
    """
    __tablename__ = 'storage_subscriptions'

    id = Column(String(36), primary_key=True, default=generate_uuid)
    asset_id = Column(String(36), ForeignKey('assets.id', ondelete='CASCADE'), nullable=False, unique=True)
    owner_id = Column(String(36), ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    first_customer_at = Column(DateTime(timezone=True), nullable=True)
    free_until = Column(DateTime(timezone=True), nullable=True)
    paid_until = Column(DateTime(timezone=True), nullable=True)
    last_fee = Column(MONEY, nullable=True)
    last_paid_at = Column(DateTime(timezone=True), nullable=True)
    total_paid = Column(MONEY, default=0)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


# Expanding-radius driver search: bounding-box pre-filter on online drivers' positions
# (services/matching.search_drivers). Created in Postgres by migration c3e4f5a6b7d8.
Index("ix_users_driver_geo", User.driver_status, User.current_lat, User.current_lng)


class AdminAuditLog(Base):
    """Every strapQ-admin action (KYC views/decisions, listing reviews, admin changes, issue handling)."""
    __tablename__ = "admin_audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    actor_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_email = Column(String(255), nullable=True)
    action = Column(String(60), nullable=False, index=True)       # kyc.approve, kyc.view, admin.add, issue.update …
    target_type = Column(String(30), nullable=True)               # user | listing | order | issue
    target_id = Column(String(36), nullable=True, index=True)
    summary = Column(String(500), nullable=True)
    meta = Column(JSON, nullable=True)
    ip = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)


class SupportIssue(Base):
    """A problem reported by a user (delivery, payment, account …), worked by strapQ admins."""
    __tablename__ = "support_issues"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    reference = Column(String(20), unique=True, nullable=False, index=True)    # ISS-7F3K2Q
    reporter_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    order_id = Column(String(36), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    category = Column(String(30), nullable=False, default="other")
    subject = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    status = Column(String(20), nullable=False, default="open", index=True)   # open|in_progress|waiting_on_user|resolved|closed
    priority = Column(String(10), nullable=False, default="normal")          # low|normal|high|urgent
    assigned_to = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    resolution = Column(Text, nullable=True)
    attachments = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    last_activity_at = Column(DateTime(timezone=True), default=utc_now)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    closed_at = Column(DateTime(timezone=True), nullable=True)


class SupportIssueMessage(Base):
    __tablename__ = "support_issue_messages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    issue_id = Column(String(36), ForeignKey("support_issues.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    from_admin = Column(Boolean, default=False)
    internal = Column(Boolean, default=False)       # admin-only note, never shown to the reporter
    body = Column(Text, nullable=False)
    attachments = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)


class SavedDriver(Base):
    """A sender's 'My Drivers' list entry (added after rating a delivered order), with a preferred name."""
    __tablename__ = "saved_drivers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    sender_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    driver_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    preferred_name = Column(String(100), nullable=False)
    last_order_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = (UniqueConstraint("sender_id", "driver_id", name="uq_saved_driver"),)


class ReturnTrip(Base):
    """Return-trip / empty-leg availability on a state corridor (any vehicle)."""
    __tablename__ = "return_trips"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    driver_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    asset_id = Column(String(36), nullable=True)
    vehicle_type = Column(String(50), nullable=False)
    vehicle_wheels = Column(Integer, nullable=True)
    origin_city = Column(String(100), nullable=True)
    origin_state = Column(String(100), nullable=False, index=True)
    destination_city = Column(String(100), nullable=True)
    destination_state = Column(String(100), nullable=False, index=True)
    cargo_types = Column(JSON, nullable=True)           # non_perishable | perishable | flammable | fragile | general
    depart_date = Column(String(20), nullable=False)    # YYYY-MM-DD
    depart_time = Column(String(20), nullable=True)     # optional, e.g. 06:00
    price = Column(MONEY, nullable=True)                # optional asking price
    capacity_note = Column(String(255), nullable=True)  # e.g. "half the van free"
    upfront_percent = Column(Integer, nullable=True)    # % of the price paid before pickup (optional)
    status = Column(String(20), default="open", nullable=False, index=True)   # open | closed
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
