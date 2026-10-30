# /app/backend/schemas.py
# All Pydantic request/response models — shared across routers.

from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any


# ==================== AUTH ====================

class UserRegister(BaseModel):
    email: EmailStr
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

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: str
    email: str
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
    vehicle_plate: Optional[str] = None
    vehicle_make: Optional[str] = None
    vehicle_model_name: Optional[str] = None
    vehicle_year: Optional[int] = None
    vehicle_color: Optional[str] = None
    vehicle_photo_url: Optional[str] = None
    driver_onboarding_complete: Optional[bool] = False

class RoleSwitchRequest(BaseModel):
    role: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Optional[UserResponse] = None


# ==================== ASSETS ====================

class LocationModel(BaseModel):
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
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
    is_instant: Optional[bool] = True  # True = instant delivery, False = scheduled/flexible
    # Drivers the merchant removed from the recommendation list (never offered this order)
    exclude_driver_ids: Optional[List[str]] = None
    # Optional vehicle requirements: vehicle must be at least this size / have this many seats
    vehicle_size: Optional[str] = Field(None, pattern="^(micro|mini|medium|large|x_large|xx_large)$")
    min_seats: Optional[int] = Field(None, ge=1, le=120)
    # Who receives the goods (gets the delivery code). Defaults to the merchant.
    recipient_email: Optional[EmailStr] = None
    recipient_name: Optional[str] = Field(None, max_length=255)
    recipient_phone: Optional[str] = Field(None, max_length=30)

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
    name: str
    platform: str  # shopify, woocommerce, custom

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
    origin: List[str]
    destination: List[str]

class LogisticsPartnerCreate(BaseModel):
    description: Optional[str] = None
    coverage_zones: Optional[List[CoverageZone]] = []
    pricing_model: Optional[str] = "static"
    static_rates: Optional[Dict[str, float]] = {}
    base_drop_fee: Optional[float] = 0
    price_per_km: Optional[float] = 0
    price_per_slot: Optional[float] = 0
    max_concurrent_jobs: Optional[int] = 10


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
    delivery_address: str
    delivery_city: str
    items: Optional[List[dict]] = []
    recipient_name: Optional[str] = None
    recipient_phone: Optional[str] = None
    delivery_fee: Optional[float] = None
    notes: Optional[str] = None


# ==================== USER PROFILE ====================

class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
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


# ==================== NEGOTIATION ====================

class NegotiationOfferRequest(BaseModel):
    price: float


# ==================== ADMIN ====================

class AdminVerificationAction(BaseModel):
    action: str  # approve | reject
    reject_reason: Optional[str] = None

class ReconcileRequest(BaseModel):
    reconciled_amount: float
    notes: Optional[str] = None


# ==================== FLEET ====================

class InviteDriverRequest(BaseModel):
    email: str
    full_name: str
    phone: str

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
