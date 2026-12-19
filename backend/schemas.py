# /app/backend/schemas.py
# All Pydantic request/response models — shared across routers.

from pydantic import BaseModel, Field, EmailStr, AliasChoices, field_validator
from typing import List, Optional, Dict, Any


# ==================== AUTH ====================

class UserRegister(BaseModel):
    # Optional only with no_email=True (personal senders / unregistered businesses): phone becomes the login
    email: Optional[EmailStr] = None
    no_email: Optional[bool] = False
    password: str
    full_name: str
    phone: str
    business_name: Optional[str] = None
    whatsapp_number: Optional[str] = None
    intended_role: Optional[str] = "merchant"
    business_type: Optional[str] = None
    business_address: Optional[str] = None
    business_city: Optional[str] = None
    business_state: Optional[str] = None
    offers_transportation: Optional[bool] = False
    offers_warehousing: Optional[bool] = False
    # Businesses only: sole_proprietor (not registered) | business_name (BN) | limited_company (RC)
    # | partnership | ngo — sets business_registered (which documents verification asks for)
    business_structure: Optional[str] = Field(None, pattern="^(sole_proprietor|business_name|limited_company|partnership|ngo)$")

class UserLogin(BaseModel):
    # Email OR phone number (phone-only accounts). Field name kept for older clients.
    email: str = Field(..., min_length=3, max_length=255)
    password: str

class UserResponse(BaseModel):
    id: str
    email: Optional[str] = None
    full_name: str
    phone: str
    business_name: Optional[str]
    roles: List[str]
    active_role: str
    trust_tier: str
    kyc_verified: bool
    rating: float
    wallet_balance: float
    dva_bank_name: Optional[str] = None
    dva_account_number: Optional[str] = None
    dva_account_name: Optional[str] = None
    wallet_type: Optional[str] = "standard"
    current_debt: Optional[float] = 0
    debt_blocked: Optional[bool] = False
    verification_status: Optional[str] = "pending"
    whatsapp_number: Optional[str] = None
    notification_preference: Optional[str] = "push_and_whatsapp"
    business_type: Optional[str] = None
    business_address: Optional[str] = None
    business_city: Optional[str] = None
    business_state: Optional[str] = None
    business_description: Optional[str] = None
    business_logo_url: Optional[str] = None
    business_website: Optional[str] = None
    business_slug: Optional[str] = None
    employee_count: Optional[str] = None
    annual_shipment_volume: Optional[str] = None
    average_order_weight_kg: Optional[float] = None
    industry_vertical: Optional[str] = None
    certifications: Optional[List[str]] = None
    operating_hours: Optional[str] = None
    service_level_expectation: Optional[str] = None
    offers_transportation: Optional[bool] = False
    offers_warehousing: Optional[bool] = False
    vehicle_type: Optional[str] = None
    vehicle_size_class: Optional[str] = None
    vehicle_wheels: Optional[int] = None
    vehicle_seats: Optional[int] = None
    vehicle_fuel_type: Optional[str] = None
    vehicle_plate: Optional[str] = None
    vehicle_make: Optional[str] = None
    vehicle_model_name: Optional[str] = None
    vehicle_year: Optional[int] = None
    vehicle_color: Optional[str] = None
    vehicle_body_type: Optional[str] = None
    vehicle_photo_url: Optional[str] = None
    driver_onboarding_complete: Optional[bool] = False

class RoleSwitchRequest(BaseModel):
    role: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Optional[UserResponse] = None
    # Registration only: the wallet virtual account couldn't be created yet (retry from Wallet)
    dva_setup_deferred: Optional[bool] = None


# ==================== ASSETS ====================

class LocationModel(BaseModel):
    address: Optional[str] = None
    landmark: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = "Nigeria"
    lat: Optional[float] = None
    lng: Optional[float] = None

class AssetCreate(BaseModel):
    name: str
    asset_type: str
    description: Optional[str] = None
    location: Optional[LocationModel] = None
    length_m: Optional[float] = None
    width_m: Optional[float] = None
    height_m: Optional[float] = None
    volume_cbm: Optional[float] = None
    total_weight_kg: Optional[float] = None
    capacity_mt: Optional[float] = None
    price_per_km: Optional[float] = None
    price_per_day: Optional[float] = None
    price_per_slot: Optional[float] = None
    features: Optional[List[str]] = []
    storage_category: Optional[str] = None
    perishable_type: Optional[str] = None
    allowed_items: Optional[List[str]] = []
    temperature: Optional[float] = None
    wheeler_type: Optional[int] = None
    size_class: Optional[str] = None      # micro|mini|medium|large|x_large|xx_large
    seat_count: Optional[int] = None      # required for buses
    fuel_type: Optional[str] = None       # petrol | diesel | cng | electric | hybrid | other
    registration_number: Optional[str] = None
    vehicle_make: Optional[str] = None
    vehicle_model: Optional[str] = None
    vehicle_year: Optional[int] = None
    last_service_date: Optional[str] = None
    next_service_due: Optional[str] = None
    rental_mode: Optional[str] = "full"
    min_booking_days: Optional[int] = 1
    photos: Optional[List[str]] = []
    video_url: Optional[str] = None
    iot_device_id: Optional[str] = None
    iot_api_key: Optional[str] = None
    temp_min_c: Optional[float] = None
    temp_max_c: Optional[float] = None
    humidity_max_pct: Optional[float] = None

class AssetResponse(BaseModel):
    id: str
    name: str
    asset_type: str
    status: str
    description: Optional[str]
    location: Optional[LocationModel]
    floor_area_sqm: Optional[float]
    total_slots: int
    available_slots: int
    booked_slots: int
    storage_category: Optional[str]
    perishable_type: Optional[str]
    allowed_items: Optional[List[str]]
    price_per_km: Optional[float]
    price_per_day: Optional[float]
    price_per_slot: Optional[float]
    features: Optional[List[str]]
    is_trusted: bool
    temperature: Optional[float]
    wheeler_type: Optional[int]
    size_class: Optional[str] = None
    seat_count: Optional[int] = None
    fuel_type: Optional[str] = None
    registration_number: Optional[str]
    vehicle_make: Optional[str]
    vehicle_model: Optional[str]
    vehicle_year: Optional[int]
    rental_mode: Optional[str]
    min_booking_days: Optional[int]
    vetting_status: Optional[str]
    vetting_score: Optional[int]
    occupancy_pct: Optional[float]
    photos: Optional[List[str]]
    video_url: Optional[str]


# ==================== ORDERS ====================

class ItemModel(BaseModel):
    name: str
    quantity: int = 1
    unit: Optional[str] = "piece"
    weight_kg: Optional[float] = None
    slots: Optional[int] = None
    # Optional product photo (public upload URL from POST /api/uploads/image, category "photos").
    image_url: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("image_url", mode="before")
    @classmethod
    def _validate_image_url(cls, v):
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("image_url must be a string")
        v = v.strip()
        if not v:
            return None
        # Public uploads are full http(s) URLs (R2 public base or /api/files/public/<key>).
        # Private refs ("private:<key>") are rejected — drivers/recipients could not view them.
        if not (v.lower().startswith(("http://", "https://")) or v.startswith("/api/files/public/")):
            raise ValueError("image_url must be a public http(s) image URL")
        return v

class OrderCreate(BaseModel):
    order_type: str  # delivery | storage | bundled
    items: Optional[List[ItemModel]] = []
    pickup_location: Optional[LocationModel] = None
    delivery_location: Optional[LocationModel] = None
    storage_duration_days: Optional[int] = None
    slots_needed: Optional[int] = None
    total_price: Optional[float] = None
    delivery_fee: Optional[float] = None
    notes: Optional[str] = None
    preferred_date: Optional[str] = None
    storage_category: Optional[str] = None
    perishable_type: Optional[str] = None
    is_instant: Optional[bool] = True  # True = "Now" (nearby drivers), False = "Later" (delivery board)
    # "Later": the request sits on the board between preferred_date and date_window_end (YYYY-MM-DD)
    date_window_end: Optional[str] = Field(None, max_length=50)
    # Who gets the request: general (all drivers) | my_drivers (only target_driver_ids) | both
    delivery_audience: Optional[str] = Field("general", pattern="^(general|my_drivers|both)$")
    target_driver_ids: Optional[List[str]] = Field(None, max_length=20)
    # Instant search: cap the first pass (e.g. 0.5 km); the sender can then widen it up to 50 km
    max_radius_km: Optional[float] = Field(None, gt=0, le=50)
    return_trip_id: Optional[str] = Field(None, max_length=36)   # set by POST /api/return-trips/{id}/book
    # Drivers the merchant removed from the recommendation list (never offered this order)
    exclude_driver_ids: Optional[List[str]] = None
    # Optional vehicle requirements: vehicle must be at least this size / have this many seats
    vehicle_size: Optional[str] = Field(None, pattern="^(micro|mini|medium|large|x_large|xx_large)$")
    min_seats: Optional[int] = Field(None, ge=1, le=120)
    # Optional exact vehicle type, e.g. "tricycle" (keke) or "van". Synonyms are matched (bike = motorcycle).
    vehicle_type: Optional[str] = Field(None, max_length=50)
    # Multi-select: riders with ANY of these vehicles can take the job, e.g. ["motorcycle", "tricycle"].
    # Empty / omitted = any vehicle. Combined with vehicle_type when both are sent.
    vehicle_types: Optional[List[str]] = Field(None, max_length=12)
    # Who receives the goods (gets the delivery code). Defaults to the merchant.
    recipient_email: Optional[EmailStr] = None
    recipient_name: Optional[str] = Field(None, max_length=255)
    recipient_phone: Optional[str] = Field(None, max_length=30)
    # True = "I'm receiving it myself" (the sender gets the delivery code; no recipient details needed)
    recipient_is_sender: Optional[bool] = None
    # Pricing & logistics partner selection
    pricing_mode: Optional[str] = "name_price"  # "name_price" | "logistics_company"
    offered_price: Optional[float] = None
    logistics_partner_id: Optional[str] = None
    payment_bearer: Optional[str] = "sender"    # "sender" | "recipient"
    payment_method: Optional[str] = "transfer"  # "transfer" | "cash" | "online"
    # Keep offering to drivers automatically until one accepts.
    # None = endpoint default (auto-dispatch endpoint: on, plain create: off)
    auto_dispatch: Optional[bool] = None

class AutoDispatchToggle(BaseModel):
    enabled: bool

class OrderResponse(BaseModel):
    id: str
    order_type: str
    status: str
    tracking_code: str
    items: Optional[List[dict]]
    pickup_location: Optional[LocationModel]
    delivery_location: Optional[LocationModel]
    total_price: float
    delivery_fee: float
    assigned_assets: Optional[List[str]]
    notes: Optional[str]
    preferred_date: Optional[str]
    created_at: Optional[str]


# ==================== SLOTS ====================

class SlotReferenceResponse(BaseModel):
    quadrant: str
    category: str
    perishable: str
    reference_text: str
    examples: List[str]


# ==================== API KEYS ====================

class APIKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    platform: str = "custom"  # shopify, woocommerce, custom, marketplace
    # Carrier routing (used once logistics providers are live)
    trusted_partners_only: bool = False
    routing_priority: str = Field("cheapest_first", pattern="^(cheapest_first|preferred_sequence)$")
    delivery_cost_bearer: str = Field("customer", pattern="^(customer|business)$")

class APIKeyResponse(BaseModel):
    id: str
    name: str
    platform: str
    key: str
    is_active: bool
    routing_priority: str
    delivery_cost_bearer: str
    preferred_partners: List[str]


# ==================== PARTNERS ====================

class CoverageZone(BaseModel):
    # Every reader (matching, rates, external, roster UI) uses *_cities keys.
    # Legacy "origin"/"destination" payloads are still accepted.
    origin_cities: List[str] = Field(default_factory=list, validation_alias=AliasChoices("origin_cities", "origin"))
    destination_cities: List[str] = Field(default_factory=list, validation_alias=AliasChoices("destination_cities", "destination"))

def _canonical_states(v):
    if v is None:
        return v
    from services.coverage import normalize_states
    return normalize_states(v)  # ValueError → 422 with the unknown names


class LogisticsPartnerUpdate(BaseModel):
    """Edit an existing carrier listing — only provided fields change."""
    business_name: Optional[str] = None
    description: Optional[str] = None
    coverage_states: Optional[List[str]] = None
    coverage_zones: Optional[List[CoverageZone]] = None
    pricing_model: Optional[str] = Field(None, pattern="^(static|dynamic)$")
    static_rates: Optional[Dict[str, float]] = None
    base_drop_fee: Optional[float] = Field(None, ge=0)
    price_per_km: Optional[float] = Field(None, ge=0)
    price_per_slot: Optional[float] = Field(None, ge=0)
    is_active: Optional[bool] = None

    @field_validator("coverage_states")
    @classmethod
    def _states(cls, v):
        return _canonical_states(v)

class LogisticsPartnerCreate(BaseModel):
    business_name: Optional[str] = None  # defaults to the user's business name
    description: Optional[str] = None
    coverage_states: Optional[List[str]] = []   # states you deliver in (primary)
    coverage_zones: Optional[List[CoverageZone]] = []  # optional specific city routes
    pricing_model: Optional[str] = "static"
    static_rates: Optional[Dict[str, float]] = {}
    base_drop_fee: Optional[float] = 0
    price_per_km: Optional[float] = 0
    price_per_slot: Optional[float] = 0
    max_concurrent_jobs: Optional[int] = 10

    @field_validator("coverage_states")
    @classmethod
    def _states(cls, v):
        return _canonical_states(v)


# ==================== WALLET ====================

class WalletTopupRequest(BaseModel):
    amount: float
    callback_url: Optional[str] = None


# ==================== PUSH NOTIFICATIONS ====================

class PushSubscribeRequest(BaseModel):
    subscription: dict

class PushUnsubscribeRequest(BaseModel):
    endpoint: str


# ==================== EXTERNAL / E-COMMERCE ====================

class ExternalOrderRequest(BaseModel):
    pickup_address: str
    pickup_city: str
    pickup_state: Optional[str] = None      # used for state-based carrier coverage
    delivery_address: str
    delivery_city: str
    delivery_state: Optional[str] = None
    items: Optional[List[dict]] = []
    slots_needed: Optional[int] = None
    recipient_name: Optional[str] = None
    recipient_phone: Optional[str] = None
    delivery_fee: Optional[float] = None
    notes: Optional[str] = None


# ==================== USER PROFILE ====================

class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    # Phone-only accounts can add an email later (an existing email can't be changed here)
    email: Optional[EmailStr] = None
    business_name: Optional[str] = None
    whatsapp_number: Optional[str] = None
    notification_preference: Optional[str] = None
    business_type: Optional[str] = None
    business_address: Optional[str] = None
    business_city: Optional[str] = None
    business_state: Optional[str] = None
    business_description: Optional[str] = None
    business_logo_url: Optional[str] = None
    business_website: Optional[str] = None
    employee_count: Optional[str] = None
    annual_shipment_volume: Optional[str] = None
    average_order_weight_kg: Optional[float] = None
    industry_vertical: Optional[str] = None
    certifications: Optional[List[str]] = None
    operating_hours: Optional[str] = None
    service_level_expectation: Optional[str] = None
    # Providers: which services they offer (users.update_user_profile reads these)
    offers_transportation: Optional[bool] = None
    offers_warehousing: Optional[bool] = None

class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str


# ==================== DRIVER ====================

class JobActionRequest(BaseModel):
    reason: Optional[str] = None

class DriverAvailabilityRequest(BaseModel):
    """
    available : start of shift - searchable from current GPS position
    new_trip  : finished a delivery - searchable again from the drop-off position
    offline   : stop receiving offers
    """
    mode: str = Field(..., pattern="^(available|new_trip|offline)$")
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lng: Optional[float] = Field(None, ge=-180, le=180)

class DriverPreferencesRequest(BaseModel):
    max_active_orders: int = Field(..., ge=1, le=5)  # concurrent orders the driver will carry

class RatingRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    review: Optional[str] = None

class DriverVehicleRequest(BaseModel):
    vehicle_type: str
    vehicle_plate: str
    vehicle_make: Optional[str] = None
    vehicle_model_name: Optional[str] = None
    vehicle_year: Optional[int] = None
    vehicle_color: Optional[str] = None
    vehicle_photo_url: Optional[str] = None
    driver_licence_url: Optional[str] = None
    vehicle_size_class: Optional[str] = None   # micro|mini|medium|large|x_large|xx_large
    vehicle_wheels: Optional[int] = None
    vehicle_seats: Optional[int] = None        # required for buses
    vehicle_fuel_type: Optional[str] = None    # petrol | diesel | cng | electric | hybrid | other (bicycles: none)
    vehicle_body_type: Optional[str] = None    # trucks: open | closed


# ==================== NEGOTIATION ====================

class NegotiationOfferRequest(BaseModel):
    price: float
    # Driver only: % of the price to be paid upfront before pickup (0 = none). Omit on a counter to
    # keep the previous value. Ignored for senders (they accept or decline the driver's condition).
    upfront_percent: Optional[int] = Field(None, ge=0, le=100)
    # Merchant counters: which driver's negotiation (several drivers may negotiate at once)
    negotiation_id: Optional[str] = None


# ==================== ADMIN ====================

class AdminVerificationAction(BaseModel):
    action: str  # approve | reject
    reject_reason: Optional[str] = None

class ReconcileRequest(BaseModel):
    # The admin UI sends `adjusted_amount`; `reconciled_amount` kept as an alias.
    adjusted_amount: Optional[float] = Field(
        None, validation_alias=AliasChoices("adjusted_amount", "reconciled_amount"))
    notes: str = Field(..., min_length=1)


# ==================== FLEET ====================

class InviteDriverRequest(BaseModel):
    email: str
    full_name: str
    phone: str

class PartnerDispatchSettings(BaseModel):
    allow_driver_negotiation: Optional[bool] = None
    negotiation_max_markup_pct: Optional[int] = Field(None, ge=0, le=100)
    max_orders_per_driver: Optional[int] = Field(None, ge=1, le=5)

class AcceptInvitationRequest(BaseModel):
    email: str
    invitation_token: str
    password: str
    full_name: Optional[str] = None
    phone: Optional[str] = None


# ==================== SCHEDULES ====================

class ScheduleCreateRequest(BaseModel):
    route_name: str
    origin_address: Optional[str] = None
    origin_city: str
    origin_state: str
    destination_address: Optional[str] = None
    destination_city: str
    destination_state: str
    schedule_type: Optional[str] = "recurring"
    departure_time: str
    estimated_arrival: Optional[str] = None
    days_of_week: Optional[List[int]] = []
    one_time_date: Optional[str] = None
    total_slots: Optional[int] = 20
    price_per_slot: Optional[float] = 0
    vehicle_type: Optional[str] = None

class ScheduleBookRequest(BaseModel):
    slots_booked: int = 1
    departure_date: str
    package_description: Optional[str] = None
    recipient_name: Optional[str] = None
    recipient_phone: Optional[str] = None
    pickup_address: Optional[str] = None


# ==================== VERIFICATION ====================

class VerificationSubmitRequest(BaseModel):
    director_name: Optional[str] = None
    nin_number: Optional[str] = None
    nin_doc_url: Optional[str] = None
    cac_number: Optional[str] = None
    selfie_photo_url: Optional[str] = None
    licence_number: Optional[str] = Field(None, max_length=100)   # drivers
    selfie_liveness_passed: Optional[bool] = None                # on-device camera capture

class DriverProofRequest(BaseModel):
    photo_url: str  # URL to uploaded proof photo


# ==================== DOCUMENTS ====================

class DocumentUploadRequest(BaseModel):
    doc_type: str
    file_url: str
    file_name: Optional[str] = None


# ==================== E-COMMERCE INTEGRATIONS ====================

class EcommerceIntegrationCreate(BaseModel):
    name: str
    platform_type: str  # single_vendor, multi_vendor, shopify, woocommerce, jumia
    webhook_url: Optional[str] = None
    auto_assign: bool = True
    default_routing_priority: Optional[str] = "cheapest_first"
    delivery_cost_bearer: Optional[str] = "customer"
    allow_split_shipments: Optional[bool] = True

class EcommerceVendorCreate(BaseModel):
    vendor_id: str
    vendor_name: str
    pickup_address: Optional[str] = None
    pickup_city: Optional[str] = None
    pickup_state: Optional[str] = None
    pickup_lat: Optional[float] = None
    pickup_lng: Optional[float] = None
    pickup_phone: Optional[str] = None
    preferred_partner_id: Optional[str] = None

class EcommerceOrderCreate(BaseModel):
    external_order_id: str
    vendor_id: Optional[str] = None
    pickup_address: Optional[str] = None
    pickup_city: Optional[str] = None
    pickup_state: Optional[str] = None
    delivery_address: str
    delivery_city: str
    delivery_state: Optional[str] = None
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    items: Optional[List[dict]] = []
    delivery_fee: Optional[float] = None
    notes: Optional[str] = None


# ==================== RECOMMENDATIONS ====================

class RecommendationRequest(BaseModel):
    storage_category: str
    perishable_type: str
    slots_needed: int = 1
    user_city: Optional[str] = None
    user_state: Optional[str] = None


# ==================== PRICE ALERTS ====================

class PriceAlertCreate(BaseModel):
    city: Optional[str] = None
    state: Optional[str] = None
    storage_category: str
    perishable_type: str
    max_price_per_slot: float
    notification_method: Optional[str] = "push"


# ==================== ASSET STAFF ====================

class AssetStaffInvite(BaseModel):
    staff_email: str
    staff_role: str  # manager | gatekeeper | staff | security | driver_lead
    permissions: Optional[List[str]] = None
    label: Optional[str] = None

class AssetStaffUpdate(BaseModel):
    staff_role: Optional[str] = None
    permissions: Optional[List[str]] = None
    label: Optional[str] = None


# ==================== IOT ====================

class IoTReadingCreate(BaseModel):
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    co2_ppm: Optional[float] = None
    door_open: Optional[bool] = None
    power_ok: Optional[bool] = True
    battery_pct: Optional[float] = None
    source: Optional[str] = None
    device_id: Optional[str] = None
    raw_payload: Optional[dict] = None
    recorded_at: Optional[str] = None


# ==================== WALLET ====================

class WithdrawRequest(BaseModel):
    amount: float
    bank_code: Optional[str] = None
    account_number: Optional[str] = None

class BankDetailsRequest(BaseModel):
    bank_code: str
    account_number: str
