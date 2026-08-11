# /app/backend/server.py
# strapQ Logistics OS - FastAPI Backend with Supabase PostgreSQL

from fastapi import FastAPI, HTTPException, Depends, Query, Header, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from passlib.context import CryptContext
import jwt
import uuid
import os
import logging
import math
import secrets
import httpx
from pathlib import Path
from dotenv import load_dotenv
from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

# Load environment variables
load_dotenv(Path(__file__).parent / '.env')

# Database imports
from database import get_db, engine, Base
from models import (
    User, Asset, Order, APIKey, Payment, PushSubscription, MobileDevice,
    OrderLocation, LogisticsPartner, PartnerConnection, WalletTransaction,
    StorageBooking, AssetType, AssetStatus, OrderStatus, OrderType,
    TrustTier, PricingModel, RoutingPriority, DeliveryCostBearer,
    PriceAlert, EcommerceIntegration, EcommerceVendor, EcommerceOrder
)

# Push notification imports
try:
    from pywebpush import webpush, WebPushException
    PUSH_AVAILABLE = True
except ImportError:
    PUSH_AVAILABLE = False

# ==================== APP SETUP ====================

app = FastAPI(title="strapQ Logistics OS", version="2.0.0")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# JWT Config
SECRET_KEY = os.environ.get('SECRET_KEY', 'strapq-secret-key-2024')
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

# Paystack
PAYSTACK_SECRET_KEY = os.environ.get('PAYSTACK_SECRET_KEY', '')
PAYSTACK_PUBLIC_KEY = os.environ.get('PAYSTACK_PUBLIC_KEY', '')

# VAPID Keys for Push Notifications
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_SUBJECT = os.environ.get('VAPID_SUBJECT', 'mailto:admin@strapq.com')


# ==================== PYDANTIC MODELS ====================

class UserRegister(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    phone: str
    business_name: Optional[str] = None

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

class RoleSwitchRequest(BaseModel):
    role: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

# Asset Models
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
    # Dimensions for storage (square meters)
    length_m: Optional[float] = None
    width_m: Optional[float] = None
    height_m: Optional[float] = None  # For reference only
    # Storage categories
    storage_category: Optional[str] = None  # agricultural/non_agricultural
    perishable_type: Optional[str] = None   # perishable/non_perishable
    # Capacity
    floor_area_sqm: Optional[float] = None  # Square meters (auto-calculated if dimensions provided)
    total_weight: Optional[float] = None
    # Pricing
    price_per_km: Optional[float] = None
    price_per_day: Optional[float] = None
    price_per_slot: Optional[float] = None
    # Features
    features: Optional[List[str]] = []
    wheeler_type: Optional[int] = None
    temperature: Optional[float] = None

class AssetResponse(BaseModel):
    id: str
    owner_id: str
    name: str
    asset_type: str
    status: str
    description: Optional[str]
    location: Optional[LocationModel]
    floor_area_sqm: float
    total_weight: float
    # Slot system (1 slot = 1 sqm)
    total_slots: int
    available_slots: int
    booked_slots: int
    storage_category: Optional[str]
    perishable_type: Optional[str]
    price_per_km: Optional[float]
    price_per_day: Optional[float]
    price_per_slot: Optional[float]
    features: List[str]
    is_trusted: bool
    created_at: str

# Order Models
class ItemModel(BaseModel):
    name: str
    quantity: int
    unit: str
    weight: Optional[float] = None
    slots: Optional[int] = None

class OrderCreate(BaseModel):
    order_type: str
    items: List[ItemModel] = []
    pickup_location: Optional[LocationModel] = None
    delivery_location: Optional[LocationModel] = None
    storage_duration_days: Optional[int] = None
    slots_needed: Optional[int] = None
    # Storage quadrant
    storage_category: Optional[str] = None
    perishable_type: Optional[str] = None
    notes: Optional[str] = None
    preferred_date: Optional[str] = None

class OrderResponse(BaseModel):
    id: str
    merchant_id: str
    order_type: str
    status: str
    tracking_code: str
    items: List[dict]
    pickup_location: Optional[dict]
    delivery_location: Optional[dict]
    storage_duration_days: Optional[int]
    slots_booked: Optional[int]
    total_price: float
    delivery_fee: float
    assigned_assets: List[str]
    notes: Optional[str]
    preferred_date: Optional[str]
    paid: bool
    created_at: str

# Slot Reference Model
class SlotReferenceResponse(BaseModel):
    quadrant: str
    category: str
    perishable: str
    reference_text: str
    examples: List[str]

# API Key Models
class APIKeyCreate(BaseModel):
    name: str
    platform: str
    trusted_partners_only: bool = False
    routing_priority: str = "cheapest_first"
    delivery_cost_bearer: str = "customer"

class APIKeyResponse(BaseModel):
    id: str
    name: str
    platform: str
    key: str
    is_active: bool
    routing_priority: str
    delivery_cost_bearer: str
    created_at: str

# Logistics Partner Models
class CoverageZone(BaseModel):
    origin_cities: List[str]
    destination_cities: List[str]

class LogisticsPartnerCreate(BaseModel):
    business_name: str
    description: Optional[str] = None
    coverage_zones: List[CoverageZone] = []
    pricing_model: str = "static"
    static_rates: Optional[Dict[str, float]] = {}
    base_drop_fee: Optional[float] = 0
    price_per_km: Optional[float] = 0
    price_per_slot: Optional[float] = 0

# Wallet Models
class WalletTopupRequest(BaseModel):
    amount: float

# Push Models
class PushSubscribeRequest(BaseModel):
    subscription: dict

class PushUnsubscribeRequest(BaseModel):
    endpoint: str

# External Order Model (for E-commerce API)
class ExternalOrderRequest(BaseModel):
    origin_address: str
    origin_city: str
    origin_state: str
    destination_address: str
    destination_city: str
    destination_state: str
    items: List[ItemModel]
    slots_needed: Optional[int] = None
    customer_email: Optional[str] = None


# ==================== HELPER FUNCTIONS ====================

def create_access_token(data: dict, expires_delta: timedelta = None) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def generate_tracking_code() -> str:
    return f"STQ-{uuid.uuid4().hex[:8].upper()}"

def generate_api_key() -> str:
    return f"stq_{''.join(secrets.token_hex(16))}"

async def get_current_user(
    authorization: str = Header(None),
    db: AsyncSession = Depends(get_db)
) -> User:
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    token = authorization.replace('Bearer ', '')
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get('sub')
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    
    return user

async def verify_api_key(
    x_api_key: str = Header(None),
    db: AsyncSession = Depends(get_db)
) -> APIKey:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API key required")
    
    result = await db.execute(
        select(APIKey).where(and_(APIKey.key == x_api_key, APIKey.is_active == True))
    )
    api_key = result.scalar_one_or_none()
    if not api_key:
        raise HTTPException(status_code=401, detail="Invalid API key")
    
    return api_key

def calculate_storage_slots(length_m: float, width_m: float, height_m: float = None) -> dict:
    """Calculate storage slots with 85% buffer rule using square meters (floor area)
    
    1 strapQ Slot = 1 square meter (1m²) of floor space
    """
    floor_area = length_m * width_m  # Square meters
    raw_slots = int(floor_area)  # 1 slot = 1 square meter
    available_slots = int(raw_slots * 0.85)  # 85% buffer
    return {
        "floor_area_sqm": floor_area,
        "raw_slots": raw_slots,
        "available_slots": available_slots,
        "height_m": height_m  # Keep for reference but not used in slot calculation
    }

# ==================== COMPREHENSIVE SLOT MATRIX ====================
# 1 strapQ Slot = 1 square meter (1m²) of floor space
# Benchmark: 1 Slot (1m²) safely holds 2 standard 50kg bags of rice tightly stacked

SLOT_MATRIX = {
    # Quadrant 1: Agricultural + Non-Perishable
    "agricultural_non_perishable": {
        "quadrant": "Q1",
        "items": [
            {"name": "50kg Bag of Rice", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Bags of Rice"},
            {"name": "25L Jerrycan (Palm Oil)", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Jerrycans"},
            {"name": "Large Sack of Watermelons/Oranges", "slot_value": 2.5, "reference": "2.5 Slots (2.5m²) holds 1 Large Sack"},
        ],
        "examples": ["Grains", "Nuts", "Tubers", "Hard Fruits", "Rice", "Beans", "Palm Oil"]
    },
    
    # Quadrant 2: Agricultural + Perishable
    "agricultural_perishable": {
        "quadrant": "Q2",
        "items": [
            {"name": "Standard Plastic Crate (Tomatoes)", "slot_value": 0.33, "reference": "1 Slot (1m²) holds 3 Plastic Crates"},
        ],
        "examples": ["Fresh Produce", "Soft Fruits", "Vegetables", "Tomatoes", "Peppers"]
    },
    
    # Quadrant 3: Non-Agricultural + Non-Perishable
    "non_agricultural_non_perishable": {
        "quadrant": "Q3",
        "items": [
            {"name": "Solar Panel (400W/500W)", "slot_value": 0.2, "reference": "1 Slot (1m²) holds 5 Solar Panels (Stacked)"},
            {"name": "Small Inverter & Battery", "slot_value": 0.3, "reference": "1 Slot (1m²) holds 3 Small Inverters/Batteries"},
            {"name": "Small Carton (Laptop, Blender)", "slot_value": 0.3, "reference": "1 Slot (1m²) holds 3 Small Cartons"},
            {"name": "Medium Carton", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Medium Cartons"},
            {"name": "Large Inverter & Large Battery", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Large Inverters/Batteries"},
            {"name": "Large Carton (Small Tiger Gen, Computer)", "slot_value": 1.0, "reference": "1 Slot (1m²) holds 1 Large Carton"},
        ],
        "examples": ["Tech", "Electronics", "Hardware", "Appliances", "Solar", "Inverters"]
    },
    
    # Quadrant 4: Non-Agricultural + Perishable
    "non_agricultural_perishable": {
        "quadrant": "Q4",
        "items": [
            {"name": "Medium Skincare/Pharma Carton", "slot_value": 0.5, "reference": "1 Slot (1m²) holds 2 Medium Cartons"},
        ],
        "examples": ["Skincare", "Pharmaceuticals", "Cosmetics", "Temperature-Sensitive Goods"]
    }
}

# Visual Proxy Fallback for unlisted items
VISUAL_PROXY_OPTIONS = [
    {"label": "Half the size of a rice bag", "slot_value": 0.25, "items_per_slot": 4},
    {"label": "Exactly the same size as a rice bag", "slot_value": 0.5, "items_per_slot": 2},
    {"label": "Twice as big as a rice bag", "slot_value": 1.0, "items_per_slot": 1},
    {"label": "Five times as big as a rice bag", "slot_value": 2.5, "items_per_slot": 0.4},
]


def get_slot_reference(storage_category: str, perishable_type: str) -> SlotReferenceResponse:
    """Get visual reference for slot capacity based on 4-quadrant system"""
    matrix_key = f"{storage_category}_{perishable_type}"
    matrix_data = SLOT_MATRIX.get(matrix_key, SLOT_MATRIX["non_agricultural_non_perishable"])
    
    # Get primary reference (first item in the list)
    primary_item = matrix_data["items"][0] if matrix_data["items"] else None
    reference_text = primary_item["reference"] if primary_item else "1 Slot holds standard items"
    
    return SlotReferenceResponse(
        quadrant=matrix_data["quadrant"],
        category=storage_category,
        perishable=perishable_type,
        reference_text=reference_text,
        examples=matrix_data["examples"]
    )

def calculate_distance(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate distance between two coordinates in kilometers (Haversine)"""
    R = 6371  # Earth's radius in km
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lng = math.radians(lng2 - lng1)
    
    a = math.sin(delta_lat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lng/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    
    return R * c

async def notify_user(user_id: str, title: str, body: str, url: str, db: AsyncSession):
    """Send push notification to user"""
    if not PUSH_AVAILABLE or not VAPID_PRIVATE_KEY:
        return False
    
    result = await db.execute(
        select(PushSubscription).where(PushSubscription.user_id == user_id)
    )
    subscriptions = result.scalars().all()
    
    for sub in subscriptions:
        try:
            webpush(
                subscription_info=sub.subscription,
                data=f'{{"title": "{title}", "body": "{body}", "url": "{url}"}}',
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims={"sub": VAPID_SUBJECT}
            )
        except WebPushException as e:
            logger.error(f"Push notification failed: {e}")
    
    return True


# ==================== DATABASE INIT ====================

@app.on_event("startup")
async def startup():
    logger.info("strapQ Backend starting up...")
    # Tables are created via Alembic migrations

@app.on_event("shutdown")
async def shutdown():
    logger.info("strapQ Backend shutting down...")


# ==================== AUTH ENDPOINTS ====================

@app.post("/api/auth/register", response_model=TokenResponse)
async def register(user_data: UserRegister, db: AsyncSession = Depends(get_db)):
    # Check if email exists
    result = await db.execute(select(User).where(User.email == user_data.email))
    if result.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user
    user = User(
        email=user_data.email,
        password_hash=hash_password(user_data.password),
        full_name=user_data.full_name,
        phone=user_data.phone,
        business_name=user_data.business_name,
        roles=["merchant"],
        active_role="merchant"
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    
    token = create_access_token({"sub": user.id})
    
    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            business_name=user.business_name,
            roles=user.roles,
            active_role=user.active_role,
            trust_tier=user.trust_tier,
            kyc_verified=user.kyc_verified,
            rating=user.rating,
            wallet_balance=user.wallet_balance
        )
    )

@app.post("/api/auth/login", response_model=TokenResponse)
async def login(credentials: UserLogin, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == credentials.email))
    user = result.scalar_one_or_none()
    
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    token = create_access_token({"sub": user.id})
    
    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            phone=user.phone,
            business_name=user.business_name,
            roles=user.roles,
            active_role=user.active_role,
            trust_tier=user.trust_tier,
            kyc_verified=user.kyc_verified,
            rating=user.rating,
            wallet_balance=user.wallet_balance
        )
    )

@app.get("/api/auth/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_user)):
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        business_name=user.business_name,
        roles=user.roles,
        active_role=user.active_role,
        trust_tier=user.trust_tier,
        kyc_verified=user.kyc_verified,
        rating=user.rating,
        wallet_balance=user.wallet_balance
    )

@app.post("/api/auth/switch-role", response_model=UserResponse)
async def switch_role(
    request: RoleSwitchRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if request.role not in user.roles:
        # Add new role
        new_roles = user.roles + [request.role]
        await db.execute(
            update(User).where(User.id == user.id).values(roles=new_roles, active_role=request.role)
        )
    else:
        await db.execute(
            update(User).where(User.id == user.id).values(active_role=request.role)
        )
    
    await db.commit()
    await db.refresh(user)
    
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        business_name=user.business_name,
        roles=user.roles,
        active_role=user.active_role,
        trust_tier=user.trust_tier,
        kyc_verified=user.kyc_verified,
        rating=user.rating,
        wallet_balance=user.wallet_balance
    )


# ==================== ASSET ENDPOINTS ====================

@app.get("/api/assets")
async def get_assets(
    asset_type: Optional[str] = None,
    status: Optional[str] = None,
    city: Optional[str] = None,
    storage_category: Optional[str] = None,
    perishable_type: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    query = select(Asset)
    
    if asset_type:
        query = query.where(Asset.asset_type == asset_type)
    if status:
        query = query.where(Asset.status == status)
    if city:
        query = query.where(Asset.city == city)
    if storage_category:
        query = query.where(Asset.storage_category == storage_category)
    if perishable_type:
        query = query.where(Asset.perishable_type == perishable_type)
    
    result = await db.execute(query)
    assets = result.scalars().all()
    
    return [{
        "id": a.id,
        "owner_id": a.owner_id,
        "name": a.name,
        "asset_type": a.asset_type,
        "status": a.status,
        "description": a.description,
        "location": {
            "address": a.address,
            "city": a.city,
            "state": a.state,
            "lat": a.lat,
            "lng": a.lng
        } if a.city else None,
        "floor_area_sqm": a.floor_area_sqm or 0,
        "total_weight": a.total_weight or 0,
        "total_slots": a.total_slots,
        "available_slots": a.available_slots,
        "booked_slots": a.booked_slots,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "price_per_km": a.price_per_km,
        "price_per_day": a.price_per_day,
        "price_per_slot": a.price_per_slot,
        "features": a.features or [],
        "is_trusted": a.is_trusted,
        "created_at": a.created_at.isoformat() if a.created_at else None
    } for a in assets]

@app.post("/api/assets")
async def create_asset(
    asset_data: AssetCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Ensure user has provider role
    if "provider" not in user.roles:
        new_roles = user.roles + ["provider"]
        await db.execute(
            update(User).where(User.id == user.id).values(roles=new_roles)
        )
    
    # Calculate slots for storage assets (1 slot = 1 sqm)
    total_slots = 0
    available_slots = 0
    floor_area_sqm = 0
    if asset_data.asset_type in ["warehouse", "dark_store", "cold_storage"]:
        if asset_data.length_m and asset_data.width_m:
            slot_data = calculate_storage_slots(
                asset_data.length_m,
                asset_data.width_m,
                asset_data.height_m
            )
            floor_area_sqm = slot_data["floor_area_sqm"]
            total_slots = slot_data["raw_slots"]
            available_slots = slot_data["available_slots"]
    
    asset = Asset(
        owner_id=user.id,
        name=asset_data.name,
        asset_type=asset_data.asset_type,
        description=asset_data.description,
        address=asset_data.location.address if asset_data.location else None,
        city=asset_data.location.city if asset_data.location else None,
        state=asset_data.location.state if asset_data.location else None,
        lat=asset_data.location.lat if asset_data.location else None,
        lng=asset_data.location.lng if asset_data.location else None,
        length_m=asset_data.length_m,
        width_m=asset_data.width_m,
        height_m=asset_data.height_m,
        floor_area_sqm=floor_area_sqm,
        total_slots=total_slots,
        available_slots=available_slots,
        storage_category=asset_data.storage_category,
        perishable_type=asset_data.perishable_type,
        total_weight=asset_data.total_weight or 0,
        price_per_km=asset_data.price_per_km,
        price_per_day=asset_data.price_per_day,
        price_per_slot=asset_data.price_per_slot,
        features=asset_data.features or [],
        wheeler_type=asset_data.wheeler_type,
        temperature=asset_data.temperature
    )
    
    db.add(asset)
    await db.commit()
    await db.refresh(asset)
    
    return {
        "id": asset.id,
        "owner_id": asset.owner_id,
        "name": asset.name,
        "asset_type": asset.asset_type,
        "status": asset.status,
        "total_slots": asset.total_slots,
        "available_slots": asset.available_slots,
        "storage_category": asset.storage_category,
        "perishable_type": asset.perishable_type,
        "message": "Asset created successfully"
    }

@app.get("/api/assets/{asset_id}")
async def get_asset(asset_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Asset).where(Asset.id == asset_id))
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    return {
        "id": asset.id,
        "owner_id": asset.owner_id,
        "name": asset.name,
        "asset_type": asset.asset_type,
        "status": asset.status,
        "description": asset.description,
        "location": {
            "address": asset.address,
            "city": asset.city,
            "state": asset.state,
            "lat": asset.lat,
            "lng": asset.lng
        } if asset.city else None,
        "floor_area_sqm": asset.floor_area_sqm or 0,
        "total_slots": asset.total_slots,
        "available_slots": asset.available_slots,
        "booked_slots": asset.booked_slots,
        "storage_category": asset.storage_category,
        "perishable_type": asset.perishable_type,
        "price_per_km": asset.price_per_km,
        "price_per_day": asset.price_per_day,
        "price_per_slot": asset.price_per_slot,
        "features": asset.features or [],
        "is_trusted": asset.is_trusted
    }

@app.put("/api/assets/{asset_id}")
async def update_asset(
    asset_id: str,
    asset_data: AssetCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Asset).where(and_(Asset.id == asset_id, Asset.owner_id == user.id))
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found or not authorized")
    
    # Update fields
    update_data = {
        "name": asset_data.name,
        "description": asset_data.description,
        "features": asset_data.features or []
    }
    
    if asset_data.location:
        update_data.update({
            "address": asset_data.location.address,
            "city": asset_data.location.city,
            "state": asset_data.location.state,
            "lat": asset_data.location.lat,
            "lng": asset_data.location.lng
        })
    
    if asset_data.price_per_km:
        update_data["price_per_km"] = asset_data.price_per_km
    if asset_data.price_per_day:
        update_data["price_per_day"] = asset_data.price_per_day
    if asset_data.price_per_slot:
        update_data["price_per_slot"] = asset_data.price_per_slot
    
    await db.execute(update(Asset).where(Asset.id == asset_id).values(**update_data))
    await db.commit()
    
    return {"message": "Asset updated", "id": asset_id}

@app.delete("/api/assets/{asset_id}")
async def delete_asset(
    asset_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Asset).where(and_(Asset.id == asset_id, Asset.owner_id == user.id))
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found or not authorized")
    
    await db.execute(delete(Asset).where(Asset.id == asset_id))
    await db.commit()
    
    return {"message": "Asset deleted", "id": asset_id}

@app.put("/api/assets/{asset_id}/status")
async def update_asset_status(
    asset_id: str,
    new_status: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Asset).where(and_(Asset.id == asset_id, Asset.owner_id == user.id))
    )
    asset = result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    
    await db.execute(update(Asset).where(Asset.id == asset_id).values(status=new_status))
    await db.commit()
    
    return {"message": "Status updated", "status": new_status}


# ==================== SLOT REFERENCE ENDPOINT ====================

@app.get("/api/slots/reference")
async def get_slot_reference_endpoint(
    storage_category: str = Query(..., description="agricultural or non_agricultural"),
    perishable_type: str = Query(..., description="perishable or non_perishable")
):
    """Get visual reference for slot capacity based on 4-quadrant categorization"""
    return get_slot_reference(storage_category, perishable_type)


@app.get("/api/slots/matrix")
async def get_full_slot_matrix(
    storage_category: Optional[str] = None,
    perishable_type: Optional[str] = None
):
    """Get the complete slot matrix with all items and their slot values"""
    
    if storage_category and perishable_type:
        # Return specific quadrant
        matrix_key = f"{storage_category}_{perishable_type}"
        matrix_data = SLOT_MATRIX.get(matrix_key)
        if not matrix_data:
            raise HTTPException(status_code=404, detail="Invalid category combination")
        
        return {
            "quadrant": matrix_data["quadrant"],
            "category": storage_category,
            "perishable_type": perishable_type,
            "items": matrix_data["items"],
            "examples": matrix_data["examples"],
            "visual_proxy_options": VISUAL_PROXY_OPTIONS
        }
    
    # Return full matrix
    full_matrix = {}
    for key, data in SLOT_MATRIX.items():
        parts = key.split("_", 1)  # Split at first underscore
        category = parts[0]
        perishable = parts[1] if len(parts) > 1 else "non_perishable"
        
        full_matrix[key] = {
            "quadrant": data["quadrant"],
            "category": category,
            "perishable_type": perishable,
            "items": data["items"],
            "examples": data["examples"]
        }
    
    return {
        "matrix": full_matrix,
        "visual_proxy_options": VISUAL_PROXY_OPTIONS,
        "baseline": {
            "slot_area_sqm": 1,
            "benchmark": "1 Slot (1m²) safely holds 2 standard 50kg bags of rice tightly stacked"
        }
    }


@app.post("/api/slots/calculate")
async def calculate_slots_needed(
    item_name: str,
    quantity: int,
    storage_category: str,
    perishable_type: str,
    visual_proxy: Optional[str] = None  # For unlisted items
):
    """Calculate the number of slots needed for a given quantity of items"""
    
    matrix_key = f"{storage_category}_{perishable_type}"
    matrix_data = SLOT_MATRIX.get(matrix_key)
    
    if not matrix_data:
        raise HTTPException(status_code=400, detail="Invalid category combination")
    
    # Try to find the item in the matrix
    item_slot_value = None
    matched_item = None
    
    for item in matrix_data["items"]:
        if item_name.lower() in item["name"].lower() or item["name"].lower() in item_name.lower():
            item_slot_value = item["slot_value"]
            matched_item = item
            break
    
    # If not found, use visual proxy
    if item_slot_value is None:
        if visual_proxy:
            for proxy in VISUAL_PROXY_OPTIONS:
                if proxy["label"] == visual_proxy:
                    item_slot_value = proxy["slot_value"]
                    break
        
        if item_slot_value is None:
            # Default to medium size
            item_slot_value = 0.5
    
    # Calculate total slots needed
    total_slots = math.ceil(quantity * item_slot_value)
    items_per_slot = 1 / item_slot_value if item_slot_value < 1 else 1
    
    return {
        "item_name": item_name,
        "quantity": quantity,
        "item_slot_value": item_slot_value,
        "total_slots_needed": total_slots,
        "items_per_slot": round(items_per_slot, 2),
        "matched_item": matched_item["name"] if matched_item else None,
        "used_visual_proxy": visual_proxy if not matched_item else None,
        "reference": matched_item["reference"] if matched_item else f"1 Slot holds {round(items_per_slot)} items of this size"
    }


# ==================== ORDER ENDPOINTS ====================

@app.get("/api/orders")
async def get_orders(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(Order).where(Order.merchant_id == user.id).order_by(Order.created_at.desc())
    )
    orders = result.scalars().all()
    
    return [{
        "id": o.id,
        "merchant_id": o.merchant_id,
        "order_type": o.order_type,
        "status": o.status,
        "tracking_code": o.tracking_code,
        "items": o.items or [],
        "pickup_location": {
            "address": o.pickup_address,
            "city": o.pickup_city,
            "state": o.pickup_state,
            "lat": o.pickup_lat,
            "lng": o.pickup_lng
        } if o.pickup_city else None,
        "delivery_location": {
            "address": o.delivery_address,
            "city": o.delivery_city,
            "state": o.delivery_state,
            "lat": o.delivery_lat,
            "lng": o.delivery_lng
        } if o.delivery_city else None,
        "storage_duration_days": o.storage_duration_days,
        "slots_booked": o.slots_booked,
        "total_price": o.total_price,
        "delivery_fee": o.delivery_fee,
        "assigned_assets": o.assigned_assets or [],
        "driver_rating": o.driver_rating,
        "driver_review": o.driver_review,
        "notes": o.notes,
        "preferred_date": o.preferred_date,
        "paid": o.paid,
        "created_at": o.created_at.isoformat() if o.created_at else None
    } for o in orders]

@app.post("/api/orders")
async def create_order(
    order_data: OrderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    tracking_code = generate_tracking_code()
    
    # Calculate price
    total_price = 0
    if order_data.order_type == "storage" and order_data.slots_needed:
        # Default rate: 500 per slot per day
        total_price = order_data.slots_needed * 500 * (order_data.storage_duration_days or 1)
    
    order = Order(
        merchant_id=user.id,
        order_type=order_data.order_type,
        tracking_code=tracking_code,
        items=[item.dict() for item in order_data.items],
        pickup_address=order_data.pickup_location.address if order_data.pickup_location else None,
        pickup_city=order_data.pickup_location.city if order_data.pickup_location else None,
        pickup_state=order_data.pickup_location.state if order_data.pickup_location else None,
        pickup_lat=order_data.pickup_location.lat if order_data.pickup_location else None,
        pickup_lng=order_data.pickup_location.lng if order_data.pickup_location else None,
        delivery_address=order_data.delivery_location.address if order_data.delivery_location else None,
        delivery_city=order_data.delivery_location.city if order_data.delivery_location else None,
        delivery_state=order_data.delivery_location.state if order_data.delivery_location else None,
        delivery_lat=order_data.delivery_location.lat if order_data.delivery_location else None,
        delivery_lng=order_data.delivery_location.lng if order_data.delivery_location else None,
        storage_duration_days=order_data.storage_duration_days,
        slots_booked=order_data.slots_needed,
        total_price=total_price,
        notes=order_data.notes,
        preferred_date=order_data.preferred_date
    )
    
    db.add(order)
    await db.commit()
    await db.refresh(order)
    
    return {
        "id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "total_price": order.total_price,
        "message": "Order created successfully"
    }

@app.post("/api/orders/match")
async def match_order(
    order_data: OrderCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Find matching assets for an order with quadrant filtering"""
    
    # Build query based on order type and categories
    query = select(Asset).where(Asset.status == "available")
    
    if order_data.order_type == "storage":
        query = query.where(Asset.asset_type.in_(["warehouse", "dark_store", "cold_storage"]))
        
        # Apply 4-quadrant filter
        if order_data.storage_category:
            query = query.where(Asset.storage_category == order_data.storage_category)
        if order_data.perishable_type:
            query = query.where(Asset.perishable_type == order_data.perishable_type)
        
        # Filter by available slots
        if order_data.slots_needed:
            query = query.where(Asset.available_slots >= order_data.slots_needed)
    else:
        # Delivery order
        query = query.where(Asset.asset_type.in_(["truck", "minivan", "bike", "drone", "tanker"]))
    
    # Location filter
    if order_data.pickup_location and order_data.pickup_location.city:
        query = query.where(Asset.city == order_data.pickup_location.city)
    
    result = await db.execute(query.limit(10))
    assets = result.scalars().all()
    
    matches = []
    for asset in assets:
        match_data = {
            "asset_id": asset.id,
            "name": asset.name,
            "asset_type": asset.asset_type,
            "location": {
                "city": asset.city,
                "state": asset.state,
                "lat": asset.lat,
                "lng": asset.lng
            },
            "is_trusted": asset.is_trusted,
            "available_slots": asset.available_slots,
            "price_per_slot": asset.price_per_slot,
            "price_per_day": asset.price_per_day
        }
        
        # Calculate estimated price
        if order_data.order_type == "storage" and order_data.slots_needed:
            price = (asset.price_per_slot or 500) * order_data.slots_needed * (order_data.storage_duration_days or 1)
            match_data["estimated_price"] = price
            
            # Get slot reference
            if asset.storage_category and asset.perishable_type:
                ref = get_slot_reference(asset.storage_category, asset.perishable_type)
                match_data["slot_reference"] = ref.reference_text
        
        matches.append(match_data)
    
    # Sort by trusted status and price
    matches.sort(key=lambda x: (-x.get("is_trusted", False), x.get("estimated_price", 0)))
    
    return {"matches": matches, "count": len(matches)}

@app.put("/api/orders/{order_id}/status")
async def update_order_status(
    order_id: str,
    new_status: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check authorization
    is_merchant = order.merchant_id == user.id
    is_provider = False
    
    if order.assigned_assets:
        provider_check = await db.execute(
            select(Asset).where(and_(
                Asset.id.in_(order.assigned_assets),
                Asset.owner_id == user.id
            ))
        )
        is_provider = provider_check.scalar_one_or_none() is not None
    
    if not is_merchant and not is_provider:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    await db.execute(update(Order).where(Order.id == order_id).values(status=new_status))
    await db.commit()
    
    # Send notification
    if new_status == "in_transit":
        await notify_user(order.merchant_id, "Delivery Started",
            f"Your order {order.tracking_code} is now in transit!", f"/track/{order.tracking_code}", db)
    elif new_status == "delivered":
        await notify_user(order.merchant_id, "Delivery Complete",
            f"Your order {order.tracking_code} has been delivered!", "/orders", db)
    
    return {"message": "Status updated", "status": new_status}

@app.put("/api/orders/{order_id}/assign")
async def assign_order(
    order_id: str,
    asset_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.merchant_id != user.id:
        raise HTTPException(status_code=403, detail="Only merchant can assign")
    
    asset_result = await db.execute(
        select(Asset).where(and_(Asset.id == asset_id, Asset.status == "available"))
    )
    asset = asset_result.scalar_one_or_none()
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found or not available")
    
    # Assign
    await db.execute(update(Order).where(Order.id == order_id).values(
        assigned_assets=[asset_id], status="matched"
    ))
    await db.execute(update(Asset).where(Asset.id == asset_id).values(status="busy"))
    await db.commit()
    
    # Notify provider
    await notify_user(asset.owner_id, "New Job Assigned!",
        f"You have a new {order.order_type} job: {order.tracking_code}", "/driver", db)
    
    return {"message": "Order assigned", "asset_id": asset_id, "status": "matched"}

@app.get("/api/track/{tracking_code}")
async def track_order(tracking_code: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Order).where(Order.tracking_code == tracking_code))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Get latest location
    loc_result = await db.execute(
        select(OrderLocation).where(OrderLocation.order_id == order.id)
        .order_by(OrderLocation.timestamp.desc()).limit(1)
    )
    location = loc_result.scalar_one_or_none()
    
    return {
        "tracking_code": order.tracking_code,
        "status": order.status,
        "order_type": order.order_type,
        "pickup_location": {"city": order.pickup_city, "state": order.pickup_state},
        "delivery_location": {"city": order.delivery_city, "state": order.delivery_state},
        "current_location": {
            "lat": location.lat,
            "lng": location.lng,
            "speed": location.speed,
            "heading": location.heading,
            "distance_km": location.distance_to_destination,
            "eta_minutes": location.eta_minutes
        } if location else None,
        "created_at": order.created_at.isoformat() if order.created_at else None
    }


# ==================== DRIVER ENDPOINTS ====================

@app.get("/api/driver/jobs")
async def get_driver_jobs(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Get user's assets
    assets_result = await db.execute(select(Asset).where(Asset.owner_id == user.id))
    assets = assets_result.scalars().all()
    asset_ids = [a.id for a in assets]
    
    if not asset_ids:
        return {"jobs": [], "stats": {"total": 0}}
    
    # Get orders assigned to user's assets (accepted jobs)
    orders_result = await db.execute(
        select(Order).where(and_(
            or_(*[Order.assigned_assets.contains([aid]) for aid in asset_ids]),
            Order.job_accepted_at != None
        )).order_by(Order.created_at.desc())
    )
    orders = orders_result.scalars().all()
    
    jobs = [{
        "id": o.id,
        "tracking_code": o.tracking_code,
        "order_type": o.order_type,
        "status": o.status,
        "pickup_location": {"city": o.pickup_city, "state": o.pickup_state, "address": o.pickup_address},
        "delivery_location": {"city": o.delivery_city, "state": o.delivery_state, "address": o.delivery_address},
        "items": o.items or [],
        "total_price": o.total_price,
        "delivery_fee": o.delivery_fee,
        "notes": o.notes,
        "accepted_at": o.job_accepted_at.isoformat() if o.job_accepted_at else None,
        "driver_rating": o.driver_rating,
        "created_at": o.created_at.isoformat() if o.created_at else None
    } for o in orders]
    
    stats = {
        "total": len(jobs),
        "in_transit": len([j for j in jobs if j["status"] == "in_transit"]),
        "completed": len([j for j in jobs if j["status"] == "delivered"])
    }
    
    return {"jobs": jobs, "stats": stats}

@app.get("/api/driver/stats")
async def get_driver_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Get assets count
    assets_result = await db.execute(
        select(func.count()).select_from(Asset).where(Asset.owner_id == user.id)
    )
    total_assets = assets_result.scalar()
    
    active_result = await db.execute(
        select(func.count()).select_from(Asset).where(
            and_(Asset.owner_id == user.id, Asset.status == "available")
        )
    )
    active_assets = active_result.scalar()
    
    return {
        "total_assets": total_assets,
        "active_assets": active_assets,
        "completed_jobs": 0,  # Calculate from orders
        "total_earnings": 0,
        "rating": user.rating,
        "trust_tier": user.trust_tier
    }


# ==================== JOB ACCEPTANCE FLOW ====================

class JobActionRequest(BaseModel):
    reason: Optional[str] = None

@app.get("/api/driver/pending-jobs")
async def get_pending_jobs(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get jobs offered to driver that need acceptance"""
    
    # Get user's assets
    assets_result = await db.execute(select(Asset).where(Asset.owner_id == user.id))
    assets = assets_result.scalars().all()
    asset_ids = [a.id for a in assets]
    
    if not asset_ids:
        return {"pending_jobs": []}
    
    # Get pending orders assigned to user's assets (matched but not accepted)
    orders_result = await db.execute(
        select(Order).where(and_(
            or_(*[Order.assigned_assets.contains([aid]) for aid in asset_ids]),
            Order.status == "matched",
            Order.job_accepted_at == None,
            Order.job_rejected_at == None
        )).order_by(Order.created_at.desc())
    )
    orders = orders_result.scalars().all()
    
    return {"pending_jobs": [{
        "id": o.id,
        "tracking_code": o.tracking_code,
        "order_type": o.order_type,
        "pickup_location": {"city": o.pickup_city, "state": o.pickup_state, "address": o.pickup_address},
        "delivery_location": {"city": o.delivery_city, "state": o.delivery_state, "address": o.delivery_address},
        "items": o.items or [],
        "total_price": o.total_price,
        "delivery_fee": o.delivery_fee,
        "notes": o.notes,
        "offered_at": o.job_offered_at.isoformat() if o.job_offered_at else o.created_at.isoformat() if o.created_at else None
    } for o in orders]}


@app.post("/api/driver/jobs/{order_id}/accept")
async def accept_job(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Driver accepts a job"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Verify driver has access to this order
    assets_result = await db.execute(select(Asset).where(Asset.owner_id == user.id))
    assets = assets_result.scalars().all()
    asset_ids = [a.id for a in assets]
    
    has_access = any(aid in (order.assigned_assets or []) for aid in asset_ids)
    if not has_access:
        raise HTTPException(status_code=403, detail="Not authorized for this order")
    
    if order.job_accepted_at:
        raise HTTPException(status_code=400, detail="Job already accepted")
    
    if order.job_rejected_at:
        raise HTTPException(status_code=400, detail="Job was already rejected")
    
    # Accept the job
    await db.execute(
        update(Order).where(Order.id == order_id).values(
            job_accepted_at=datetime.now(timezone.utc),
            assigned_driver_id=user.id,
            status="in_transit"
        )
    )
    await db.commit()
    
    # Notify merchant
    await notify_user(order.merchant_id, "Job Accepted!",
        f"Your delivery {order.tracking_code} has been accepted by a driver.",
        f"/track/{order.tracking_code}", db)
    
    return {"message": "Job accepted", "tracking_code": order.tracking_code}


@app.post("/api/driver/jobs/{order_id}/reject")
async def reject_job(
    order_id: str,
    action: JobActionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Driver rejects a job"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Verify driver has access
    assets_result = await db.execute(select(Asset).where(Asset.owner_id == user.id))
    assets = assets_result.scalars().all()
    asset_ids = [a.id for a in assets]
    
    has_access = any(aid in (order.assigned_assets or []) for aid in asset_ids)
    if not has_access:
        raise HTTPException(status_code=403, detail="Not authorized for this order")
    
    if order.job_accepted_at:
        raise HTTPException(status_code=400, detail="Job already accepted")
    
    # Reject the job
    await db.execute(
        update(Order).where(Order.id == order_id).values(
            job_rejected_at=datetime.now(timezone.utc),
            rejection_reason=action.reason,
            status="pending"  # Back to pending for reassignment
        )
    )
    await db.commit()
    
    # TODO: Auto-reassign to next available driver/partner
    
    return {"message": "Job rejected"}


# ==================== DRIVER RATING SYSTEM ====================

class RatingRequest(BaseModel):
    rating: int = Field(..., ge=1, le=5)
    review: Optional[str] = None

@app.post("/api/orders/{order_id}/rate")
async def rate_driver(
    order_id: str,
    rating_data: RatingRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Customer rates driver after delivery completion"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Verify the user is the merchant who placed this order
    if order.merchant_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to rate this order")
    
    # Check if order is delivered
    if order.status != "delivered":
        raise HTTPException(status_code=400, detail="Can only rate completed deliveries")
    
    # Check if already rated
    if order.driver_rating:
        raise HTTPException(status_code=400, detail="Order already rated")
    
    # Save rating on order
    await db.execute(
        update(Order).where(Order.id == order_id).values(
            driver_rating=rating_data.rating,
            driver_review=rating_data.review,
            rated_at=datetime.now(timezone.utc)
        )
    )
    
    # Update driver's overall rating
    driver_id = order.assigned_driver_id
    if driver_id:
        # Get all ratings for this driver
        ratings_result = await db.execute(
            select(Order.driver_rating).where(and_(
                Order.assigned_driver_id == driver_id,
                Order.driver_rating != None
            ))
        )
        all_ratings = [r[0] for r in ratings_result.fetchall()]
        all_ratings.append(rating_data.rating)
        
        avg_rating = sum(all_ratings) / len(all_ratings)
        
        await db.execute(
            update(User).where(User.id == driver_id).values(
                rating=round(avg_rating, 2),
                total_ratings=len(all_ratings)
            )
        )
    
    # Also update logistics partner rating if applicable
    if order.assigned_partner_id:
        partner_ratings_result = await db.execute(
            select(Order.driver_rating).where(and_(
                Order.assigned_partner_id == order.assigned_partner_id,
                Order.driver_rating != None
            ))
        )
        partner_ratings = [r[0] for r in partner_ratings_result.fetchall()]
        partner_ratings.append(rating_data.rating)
        
        partner_avg = sum(partner_ratings) / len(partner_ratings)
        
        await db.execute(
            update(LogisticsPartner).where(LogisticsPartner.id == order.assigned_partner_id).values(
                rating=round(partner_avg, 2),
                completed_jobs=LogisticsPartner.completed_jobs + 1
            )
        )
    
    await db.commit()
    
    # Notify driver of rating
    if driver_id:
        await notify_user(driver_id, "New Rating Received!",
            f"You received a {rating_data.rating}-star rating for order {order.tracking_code}",
            "/driver", db)
    
    return {"message": "Rating submitted", "rating": rating_data.rating}


@app.get("/api/orders/{order_id}/rating")
async def get_order_rating(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get rating for an order"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    return {
        "order_id": order_id,
        "rating": order.driver_rating,
        "review": order.driver_review,
        "rated_at": order.rated_at.isoformat() if order.rated_at else None,
        "can_rate": order.status == "delivered" and order.driver_rating is None and order.merchant_id == user.id
    }


# ==================== LOCATION TRACKING ====================

@app.post("/api/track/{order_id}/location")
async def update_location(
    order_id: str,
    lat: float,
    lng: float,
    speed: Optional[float] = None,
    heading: Optional[float] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Calculate distance to destination
    distance_km = None
    if order.delivery_lat and order.delivery_lng:
        distance_km = calculate_distance(lat, lng, order.delivery_lat, order.delivery_lng)
    
    # Determine phase based on distance
    phase = "unknown"
    if distance_km is not None:
        if distance_km < 1:
            phase = "nearby"
        elif distance_km <= 10:
            phase = "approaching"
        elif distance_km <= 100:
            phase = "en_route"
        elif distance_km <= 500:
            phase = "far"
        else:
            phase = "very_far"
    
    # Calculate ETA (rough estimate: 30 km/h average)
    eta_minutes = int(distance_km / 0.5) if distance_km else None
    
    location = OrderLocation(
        order_id=order_id,
        lat=lat,
        lng=lng,
        speed=speed,
        heading=heading,
        distance_to_destination=distance_km,
        phase=phase,
        eta_minutes=eta_minutes
    )
    
    db.add(location)
    await db.commit()
    
    return {
        "success": True,
        "distance_km": round(distance_km, 2) if distance_km else None,
        "phase": phase,
        "eta_minutes": eta_minutes
    }

@app.get("/api/track/{order_id}/location")
async def get_location(order_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(OrderLocation).where(OrderLocation.order_id == order_id)
        .order_by(OrderLocation.timestamp.desc()).limit(1)
    )
    location = result.scalar_one_or_none()
    
    if not location:
        return {"location": None, "message": "No location data"}
    
    # Get poll interval based on phase
    poll_intervals = {
        "nearby": 90,
        "approaching": 900,
        "en_route": 9000,
        "far": 120000,
        "very_far": 1200000
    }
    
    return {
        "location": {
            "lat": location.lat,
            "lng": location.lng,
            "speed": location.speed,
            "heading": location.heading
        },
        "distance_km": location.distance_to_destination,
        "phase": location.phase,
        "eta_minutes": location.eta_minutes,
        "poll_interval": poll_intervals.get(location.phase, 90),
        "timestamp": location.timestamp.isoformat() if location.timestamp else None
    }


# ==================== API KEY MANAGEMENT ====================

@app.get("/api/api-keys")
async def get_api_keys(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(select(APIKey).where(APIKey.user_id == user.id))
    keys = result.scalars().all()
    
    return [{
        "id": k.id,
        "name": k.name,
        "platform": k.platform,
        "key": k.key,
        "is_active": k.is_active,
        "trusted_partners_only": k.trusted_partners_only,
        "routing_priority": k.routing_priority,
        "delivery_cost_bearer": k.delivery_cost_bearer,
        "created_at": k.created_at.isoformat() if k.created_at else None
    } for k in keys]

@app.post("/api/api-keys")
async def create_api_key(
    key_data: APIKeyCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    api_key = APIKey(
        user_id=user.id,
        name=key_data.name,
        platform=key_data.platform,
        key=generate_api_key(),
        trusted_partners_only=key_data.trusted_partners_only,
        routing_priority=key_data.routing_priority,
        delivery_cost_bearer=key_data.delivery_cost_bearer
    )
    
    db.add(api_key)
    await db.commit()
    await db.refresh(api_key)
    
    return {"id": api_key.id, "key": api_key.key, "message": "API key created"}

@app.delete("/api/api-keys/{key_id}")
async def delete_api_key(
    key_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    result = await db.execute(
        select(APIKey).where(and_(APIKey.id == key_id, APIKey.user_id == user.id))
    )
    key = result.scalar_one_or_none()
    if not key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    await db.execute(delete(APIKey).where(APIKey.id == key_id))
    await db.commit()
    
    return {"message": "API key deleted"}


# ==================== E-COMMERCE ROUTING API ====================

@app.post("/api/external/quote")
async def get_delivery_quote(
    order_data: ExternalOrderRequest,
    api_key: APIKey = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db)
):
    """Get delivery quote for e-commerce checkout - The Automated Routing Logic"""
    
    # Get business user
    user_result = await db.execute(select(User).where(User.id == api_key.user_id))
    business = user_result.scalar_one_or_none()
    
    # Get connected partners
    connections_result = await db.execute(
        select(PartnerConnection, LogisticsPartner)
        .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
        .where(and_(
            PartnerConnection.business_id == api_key.user_id,
            PartnerConnection.status == "approved",
            LogisticsPartner.is_active == True
        ))
        .order_by(PartnerConnection.priority_order)
    )
    connections = connections_result.all()
    
    if not connections:
        raise HTTPException(status_code=400, detail="No logistics partners connected")
    
    # Filter partners by coverage
    qualified_partners = []
    for conn, partner in connections:
        for zone in (partner.coverage_zones or []):
            origin_match = order_data.origin_city in zone.get("origin_cities", [])
            dest_match = order_data.destination_city in zone.get("destination_cities", [])
            if origin_match and dest_match:
                qualified_partners.append((conn, partner))
                break
    
    if not qualified_partners:
        raise HTTPException(status_code=400, detail="No partners cover this route")
    
    # Calculate prices for qualified partners
    quotes = []
    for conn, partner in qualified_partners:
        price = 0
        route_key = f"{order_data.origin_city}->{order_data.destination_city}"
        
        if partner.pricing_model == "static":
            # Static zonal flat rate
            price = partner.static_rates.get(route_key, 2000)  # Default 2000
        else:
            # Dynamic pricing
            price = partner.base_drop_fee or 1000
            # Estimate distance (rough calculation)
            price += (partner.price_per_km or 100) * 10  # Assume 10km
            if order_data.slots_needed:
                price += (partner.price_per_slot or 50) * order_data.slots_needed
        
        quotes.append({
            "partner_id": partner.id,
            "partner_name": partner.business_name,
            "price": price,
            "priority_order": conn.priority_order
        })
    
    # Apply routing priority
    if api_key.routing_priority == "cheapest_first":
        quotes.sort(key=lambda x: x["price"])
    else:  # preferred_sequence
        quotes.sort(key=lambda x: x["priority_order"])
    
    best_quote = quotes[0]
    
    # Determine delivery fee based on cost bearer
    if api_key.delivery_cost_bearer == "business":
        # Business pays - check wallet
        if business.wallet_balance < best_quote["price"]:
            return {
                "delivery_fee": best_quote["price"],
                "error": "Insufficient wallet balance",
                "wallet_balance": business.wallet_balance
            }
        delivery_fee = 0  # Free for customer
    else:
        delivery_fee = best_quote["price"]
    
    return {
        "delivery_fee": delivery_fee,
        "selected_partner": best_quote["partner_name"],
        "partner_id": best_quote["partner_id"],
        "all_quotes": quotes if len(quotes) > 1 else None,
        "cost_bearer": api_key.delivery_cost_bearer
    }

@app.post("/api/external/order")
async def create_external_order(
    order_data: ExternalOrderRequest,
    partner_id: str = Query(...),
    api_key: APIKey = Depends(verify_api_key),
    db: AsyncSession = Depends(get_db)
):
    """Create order from e-commerce platform - The Dispatch"""
    
    # Get quote first
    quote_response = await get_delivery_quote(order_data, api_key, db)
    delivery_fee = quote_response["delivery_fee"]
    
    # Create order
    tracking_code = generate_tracking_code()
    order = Order(
        merchant_id=api_key.user_id,
        order_type="delivery",
        tracking_code=tracking_code,
        items=[item.dict() for item in order_data.items],
        pickup_address=order_data.origin_address,
        pickup_city=order_data.origin_city,
        pickup_state=order_data.origin_state,
        delivery_address=order_data.destination_address,
        delivery_city=order_data.destination_city,
        delivery_state=order_data.destination_state,
        delivery_fee=delivery_fee,
        total_price=delivery_fee,
        assigned_partner_id=partner_id,
        status="matched"
    )
    
    db.add(order)
    
    # Deduct from wallet if business bears cost
    if api_key.delivery_cost_bearer == "business" and delivery_fee > 0:
        user_result = await db.execute(select(User).where(User.id == api_key.user_id))
        business = user_result.scalar_one_or_none()
        
        new_balance = business.wallet_balance - quote_response.get("delivery_fee", 0)
        await db.execute(
            update(User).where(User.id == api_key.user_id).values(wallet_balance=new_balance)
        )
        
        # Log transaction
        transaction = WalletTransaction(
            user_id=api_key.user_id,
            transaction_type="debit",
            amount=quote_response.get("delivery_fee", 0),
            balance_after=new_balance,
            description=f"Delivery fee for order {tracking_code}",
            order_id=order.id
        )
        db.add(transaction)
    
    await db.commit()
    await db.refresh(order)
    
    # Notify partner
    partner_result = await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.id == partner_id)
    )
    partner = partner_result.scalar_one_or_none()
    if partner:
        await notify_user(partner.user_id, "New Order Received!",
            f"New delivery job from {order_data.origin_city} to {order_data.destination_city}",
            "/driver", db)
    
    return {
        "tracking_code": tracking_code,
        "order_id": order.id,
        "status": "matched",
        "delivery_fee": delivery_fee,
        "partner": partner.business_name if partner else None
    }


# ==================== LOGISTICS PARTNER ENDPOINTS ====================

@app.post("/api/logistics-partners")
async def register_logistics_partner(
    partner_data: LogisticsPartnerCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Register as a logistics partner for B2B services"""
    
    # Add logistics role
    if "logistics" not in user.roles:
        new_roles = user.roles + ["logistics"]
        await db.execute(
            update(User).where(User.id == user.id).values(roles=new_roles)
        )
    
    partner = LogisticsPartner(
        user_id=user.id,
        business_name=partner_data.business_name,
        description=partner_data.description,
        coverage_zones=[z.dict() for z in partner_data.coverage_zones],
        pricing_model=partner_data.pricing_model,
        static_rates=partner_data.static_rates or {},
        base_drop_fee=partner_data.base_drop_fee,
        price_per_km=partner_data.price_per_km,
        price_per_slot=partner_data.price_per_slot
    )
    
    db.add(partner)
    await db.commit()
    await db.refresh(partner)
    
    return {"id": partner.id, "message": "Logistics partner registered"}

@app.get("/api/logistics-partners")
async def list_logistics_partners(
    city: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    """List available logistics partners"""
    result = await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.is_active == True)
    )
    partners = result.scalars().all()
    
    # Filter by city if provided
    if city:
        filtered = []
        for p in partners:
            for zone in (p.coverage_zones or []):
                if city in zone.get("origin_cities", []) or city in zone.get("destination_cities", []):
                    filtered.append(p)
                    break
        partners = filtered
    
    return [{
        "id": p.id,
        "business_name": p.business_name,
        "description": p.description,
        "is_verified": p.is_verified,
        "rating": p.rating,
        "completed_jobs": p.completed_jobs,
        "pricing_model": p.pricing_model,
        "coverage_zones": p.coverage_zones
    } for p in partners]

@app.post("/api/logistics-partners/{partner_id}/connect")
async def connect_to_partner(
    partner_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Connect to a logistics partner (business sends request)"""
    
    # Check partner exists
    partner_result = await db.execute(
        select(LogisticsPartner).where(LogisticsPartner.id == partner_id)
    )
    partner = partner_result.scalar_one_or_none()
    if not partner:
        raise HTTPException(status_code=404, detail="Partner not found")
    
    # Check existing connection
    existing = await db.execute(
        select(PartnerConnection).where(and_(
            PartnerConnection.business_id == user.id,
            PartnerConnection.partner_id == partner_id
        ))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Already connected")
    
    connection = PartnerConnection(
        business_id=user.id,
        partner_id=partner_id,
        status="pending"
    )
    
    db.add(connection)
    await db.commit()
    
    # Notify partner
    await notify_user(partner.user_id, "New Connection Request",
        f"{user.business_name or user.full_name} wants to connect with your logistics service",
        "/dashboard", db)
    
    return {"message": "Connection request sent"}

@app.put("/api/logistics-partners/connections/{connection_id}")
async def update_connection(
    connection_id: str,
    status: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Approve or reject a connection request"""
    
    # Get connection
    conn_result = await db.execute(
        select(PartnerConnection, LogisticsPartner)
        .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
        .where(PartnerConnection.id == connection_id)
    )
    row = conn_result.first()
    if not row:
        raise HTTPException(status_code=404, detail="Connection not found")
    
    connection, partner = row
    
    # Check authorization
    if partner.user_id != user.id:
        raise HTTPException(status_code=403, detail="Not authorized")
    
    await db.execute(
        update(PartnerConnection).where(PartnerConnection.id == connection_id)
        .values(status=status)
    )
    await db.commit()
    
    return {"message": f"Connection {status}"}


# ==================== CARRIER ROSTER ENDPOINTS ====================

@app.get("/api/carrier-roster")
async def get_carrier_roster(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get business's carrier roster (connected partners)"""
    
    result = await db.execute(
        select(PartnerConnection, LogisticsPartner)
        .join(LogisticsPartner, PartnerConnection.partner_id == LogisticsPartner.id)
        .where(PartnerConnection.business_id == user.id)
        .order_by(PartnerConnection.priority_order)
    )
    rows = result.all()
    
    return [{
        "id": conn.id,
        "partner_id": partner.id,
        "partner_name": partner.business_name,
        "partner_description": partner.description,
        "partner_is_verified": partner.is_verified,
        "partner_rating": partner.rating,
        "partner_completed_jobs": partner.completed_jobs,
        "partner_pricing_model": partner.pricing_model,
        "status": conn.status,
        "priority_order": conn.priority_order,
        "coverage_zones": partner.coverage_zones,
        "created_at": conn.created_at.isoformat() if conn.created_at else None
    } for conn, partner in rows]


@app.delete("/api/carrier-roster/{connection_id}")
async def remove_from_roster(
    connection_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Remove a partner from carrier roster"""
    
    result = await db.execute(
        select(PartnerConnection).where(and_(
            PartnerConnection.id == connection_id,
            PartnerConnection.business_id == user.id
        ))
    )
    connection = result.scalar_one_or_none()
    if not connection:
        raise HTTPException(status_code=404, detail="Connection not found")
    
    await db.delete(connection)
    await db.commit()
    
    return {"message": "Partner removed from roster"}


@app.put("/api/carrier-roster/{connection_id}/priority")
async def update_roster_priority(
    connection_id: str,
    direction: str = Query(..., regex="^(up|down)$"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update partner priority in roster (move up or down)"""
    
    # Get current connection
    result = await db.execute(
        select(PartnerConnection).where(and_(
            PartnerConnection.id == connection_id,
            PartnerConnection.business_id == user.id
        ))
    )
    connection = result.scalar_one_or_none()
    if not connection:
        raise HTTPException(status_code=404, detail="Connection not found")
    
    current_priority = connection.priority_order
    
    # Get all connections for this business ordered by priority
    all_conns = await db.execute(
        select(PartnerConnection).where(PartnerConnection.business_id == user.id)
        .order_by(PartnerConnection.priority_order)
    )
    connections_list = list(all_conns.scalars().all())
    
    # Find current index
    current_index = next((i for i, c in enumerate(connections_list) if c.id == connection_id), None)
    if current_index is None:
        raise HTTPException(status_code=404, detail="Connection not found")
    
    # Swap with adjacent
    if direction == "up" and current_index > 0:
        swap_index = current_index - 1
    elif direction == "down" and current_index < len(connections_list) - 1:
        swap_index = current_index + 1
    else:
        return {"message": "Already at boundary"}
    
    # Swap priorities
    swap_conn = connections_list[swap_index]
    await db.execute(
        update(PartnerConnection).where(PartnerConnection.id == connection.id)
        .values(priority_order=swap_conn.priority_order)
    )
    await db.execute(
        update(PartnerConnection).where(PartnerConnection.id == swap_conn.id)
        .values(priority_order=current_priority)
    )
    await db.commit()
    
    return {"message": f"Priority moved {direction}"}


@app.put("/api/api-keys/{key_id}/settings")
async def update_api_key_settings(
    key_id: str,
    settings: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update routing settings for an API key"""
    
    result = await db.execute(
        select(APIKey).where(and_(APIKey.id == key_id, APIKey.user_id == user.id))
    )
    api_key = result.scalar_one_or_none()
    if not api_key:
        raise HTTPException(status_code=404, detail="API key not found")
    
    # Validate settings
    routing_priority = settings.get("routing_priority", api_key.routing_priority)
    delivery_cost_bearer = settings.get("delivery_cost_bearer", api_key.delivery_cost_bearer)
    
    if routing_priority not in ["cheapest_first", "preferred_sequence"]:
        raise HTTPException(status_code=400, detail="Invalid routing priority")
    if delivery_cost_bearer not in ["business", "customer"]:
        raise HTTPException(status_code=400, detail="Invalid delivery cost bearer")
    
    await db.execute(
        update(APIKey).where(APIKey.id == key_id)
        .values(
            routing_priority=routing_priority,
            delivery_cost_bearer=delivery_cost_bearer
        )
    )
    await db.commit()
    
    return {
        "message": "Settings updated",
        "routing_priority": routing_priority,
        "delivery_cost_bearer": delivery_cost_bearer
    }


# ==================== ANALYTICS ENDPOINTS ====================

@app.get("/api/analytics/overview")
async def get_analytics_overview(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get analytics overview for dashboard"""
    
    # Get date ranges
    now = datetime.now(timezone.utc)
    thirty_days_ago = now - timedelta(days=30)
    seven_days_ago = now - timedelta(days=7)
    
    # Base query for user's orders
    if "merchant" in (user.roles or []):
        base_filter = Order.merchant_id == user.id
    else:
        # For providers, get orders assigned to their assets
        assets_result = await db.execute(select(Asset.id).where(Asset.owner_id == user.id))
        asset_ids = [a[0] for a in assets_result.fetchall()]
        if asset_ids:
            base_filter = or_(*[Order.assigned_assets.contains([aid]) for aid in asset_ids])
        else:
            base_filter = Order.assigned_driver_id == user.id
    
    # Total orders
    total_result = await db.execute(select(func.count()).select_from(Order).where(base_filter))
    total_orders = total_result.scalar() or 0
    
    # Orders this month
    month_result = await db.execute(
        select(func.count()).select_from(Order).where(and_(
            base_filter,
            Order.created_at >= thirty_days_ago
        ))
    )
    orders_this_month = month_result.scalar() or 0
    
    # Completed orders
    completed_result = await db.execute(
        select(func.count()).select_from(Order).where(and_(
            base_filter,
            Order.status == "delivered"
        ))
    )
    completed_orders = completed_result.scalar() or 0
    
    # Total revenue/spending
    revenue_result = await db.execute(
        select(func.sum(Order.total_price)).where(and_(
            base_filter,
            Order.status == "delivered"
        ))
    )
    total_revenue = revenue_result.scalar() or 0
    
    # Revenue this month
    month_revenue_result = await db.execute(
        select(func.sum(Order.total_price)).where(and_(
            base_filter,
            Order.status == "delivered",
            Order.created_at >= thirty_days_ago
        ))
    )
    revenue_this_month = month_revenue_result.scalar() or 0
    
    # Average rating
    rating_result = await db.execute(
        select(func.avg(Order.driver_rating)).where(and_(
            base_filter,
            Order.driver_rating != None
        ))
    )
    avg_rating = rating_result.scalar()
    
    # Orders by status
    status_counts = {}
    for status in ["pending", "matched", "in_transit", "delivered", "cancelled"]:
        count_result = await db.execute(
            select(func.count()).select_from(Order).where(and_(
                base_filter,
                Order.status == status
            ))
        )
        status_counts[status] = count_result.scalar() or 0
    
    # Success rate
    success_rate = (completed_orders / total_orders * 100) if total_orders > 0 else 0
    
    return {
        "total_orders": total_orders,
        "orders_this_month": orders_this_month,
        "completed_orders": completed_orders,
        "total_revenue": float(total_revenue),
        "revenue_this_month": float(revenue_this_month),
        "average_rating": round(avg_rating, 2) if avg_rating else None,
        "success_rate": round(success_rate, 1),
        "status_breakdown": status_counts
    }


@app.get("/api/analytics/trends")
async def get_analytics_trends(
    days: int = Query(default=30, le=90),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get order and revenue trends over time"""
    
    now = datetime.now(timezone.utc)
    start_date = now - timedelta(days=days)
    
    # Base filter
    if "merchant" in (user.roles or []):
        base_filter = Order.merchant_id == user.id
    else:
        assets_result = await db.execute(select(Asset.id).where(Asset.owner_id == user.id))
        asset_ids = [a[0] for a in assets_result.fetchall()]
        if asset_ids:
            base_filter = or_(*[Order.assigned_assets.contains([aid]) for aid in asset_ids])
        else:
            base_filter = Order.assigned_driver_id == user.id
    
    # Get orders in date range
    orders_result = await db.execute(
        select(Order).where(and_(
            base_filter,
            Order.created_at >= start_date
        )).order_by(Order.created_at)
    )
    orders = orders_result.scalars().all()
    
    # Group by date
    trends = {}
    for order in orders:
        date_key = order.created_at.strftime("%Y-%m-%d") if order.created_at else "unknown"
        if date_key not in trends:
            trends[date_key] = {"date": date_key, "orders": 0, "revenue": 0, "completed": 0}
        trends[date_key]["orders"] += 1
        if order.status == "delivered":
            trends[date_key]["revenue"] += float(order.total_price or 0)
            trends[date_key]["completed"] += 1
    
    # Fill in missing dates
    result = []
    current = start_date
    while current <= now:
        date_key = current.strftime("%Y-%m-%d")
        if date_key in trends:
            result.append(trends[date_key])
        else:
            result.append({"date": date_key, "orders": 0, "revenue": 0, "completed": 0})
        current += timedelta(days=1)
    
    return {"trends": result}


@app.get("/api/analytics/top-routes")
async def get_top_routes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get top performing routes"""
    
    if "merchant" in (user.roles or []):
        base_filter = Order.merchant_id == user.id
    else:
        assets_result = await db.execute(select(Asset.id).where(Asset.owner_id == user.id))
        asset_ids = [a[0] for a in assets_result.fetchall()]
        if asset_ids:
            base_filter = or_(*[Order.assigned_assets.contains([aid]) for aid in asset_ids])
        else:
            base_filter = Order.assigned_driver_id == user.id
    
    # Get completed orders
    orders_result = await db.execute(
        select(Order).where(and_(
            base_filter,
            Order.status == "delivered",
            Order.pickup_city != None,
            Order.delivery_city != None
        ))
    )
    orders = orders_result.scalars().all()
    
    # Count routes
    routes = {}
    for order in orders:
        route_key = f"{order.pickup_city} → {order.delivery_city}"
        if route_key not in routes:
            routes[route_key] = {"route": route_key, "count": 0, "revenue": 0}
        routes[route_key]["count"] += 1
        routes[route_key]["revenue"] += float(order.total_price or 0)
    
    # Sort by count
    sorted_routes = sorted(routes.values(), key=lambda x: x["count"], reverse=True)[:10]
    
    return {"top_routes": sorted_routes}


# ==================== QR HANDSHAKE ENDPOINTS ====================

import hashlib

def generate_qr_code(order_id: str, code_type: str) -> str:
    """Generate a unique QR verification code"""
    # Create a unique hash based on order_id, type, and a secret
    secret = "strapq_qr_secret_2024"
    raw = f"{order_id}:{code_type}:{secret}"
    hash_obj = hashlib.sha256(raw.encode())
    return hash_obj.hexdigest()[:8].upper()  # 8 character code


@app.get("/api/orders/{order_id}/qr-codes")
async def get_qr_codes(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get QR codes for pickup and delivery verification"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Verify user has access
    is_merchant = order.merchant_id == user.id
    is_driver = order.assigned_driver_id == user.id
    
    # Check if user's assets are assigned
    assets_result = await db.execute(select(Asset.id).where(Asset.owner_id == user.id))
    user_asset_ids = [a[0] for a in assets_result.fetchall()]
    is_asset_owner = any(aid in (order.assigned_assets or []) for aid in user_asset_ids)
    
    if not (is_merchant or is_driver or is_asset_owner):
        raise HTTPException(status_code=403, detail="Not authorized")
    
    pickup_code = generate_qr_code(order_id, "pickup")
    delivery_code = generate_qr_code(order_id, "delivery")
    
    return {
        "order_id": order_id,
        "tracking_code": order.tracking_code,
        "pickup": {
            "code": pickup_code,
            "verified": order.pickup_verified if hasattr(order, 'pickup_verified') else False,
            "verified_at": order.pickup_verified_at.isoformat() if hasattr(order, 'pickup_verified_at') and order.pickup_verified_at else None
        },
        "delivery": {
            "code": delivery_code,
            "verified": order.delivery_verified if hasattr(order, 'delivery_verified') else False,
            "verified_at": order.delivery_verified_at.isoformat() if hasattr(order, 'delivery_verified_at') and order.delivery_verified_at else None
        }
    }


class QRVerifyRequest(BaseModel):
    code: str
    code_type: str  # "pickup" or "delivery"

@app.post("/api/orders/{order_id}/verify-qr")
async def verify_qr_code(
    order_id: str,
    verify_data: QRVerifyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Verify QR code for pickup or delivery"""
    
    result = await db.execute(select(Order).where(Order.id == order_id))
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Generate expected code
    expected_code = generate_qr_code(order_id, verify_data.code_type)
    
    if verify_data.code.upper() != expected_code:
        raise HTTPException(status_code=400, detail="Invalid verification code")
    
    now = datetime.now(timezone.utc)
    
    if verify_data.code_type == "pickup":
        # Update pickup verification
        await db.execute(
            update(Order).where(Order.id == order_id).values(
                pickup_verified=True,
                pickup_verified_at=now,
                status="in_transit" if order.status == "matched" else order.status
            )
        )
        message = "Pickup verified successfully"
        
        # Notify merchant
        await notify_user(order.merchant_id, "Pickup Confirmed!",
            f"Your package {order.tracking_code} has been picked up.",
            f"/track/{order.tracking_code}", db)
        
    elif verify_data.code_type == "delivery":
        # Update delivery verification
        await db.execute(
            update(Order).where(Order.id == order_id).values(
                delivery_verified=True,
                delivery_verified_at=now,
                status="delivered"
            )
        )
        message = "Delivery verified successfully"
        
        # Notify merchant
        await notify_user(order.merchant_id, "Delivery Confirmed!",
            f"Your package {order.tracking_code} has been delivered.",
            f"/track/{order.tracking_code}", db)
    else:
        raise HTTPException(status_code=400, detail="Invalid code type")
    
    await db.commit()
    
    return {
        "success": True,
        "message": message,
        "code_type": verify_data.code_type,
        "verified_at": now.isoformat()
    }


# ==================== WALLET ENDPOINTS ====================

@app.get("/api/wallet")
async def get_wallet(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get wallet balance and transactions"""
    
    result = await db.execute(
        select(WalletTransaction).where(WalletTransaction.user_id == user.id)
        .order_by(WalletTransaction.created_at.desc()).limit(20)
    )
    transactions = result.scalars().all()
    
    return {
        "balance": user.wallet_balance,
        "transactions": [{
            "id": t.id,
            "type": t.transaction_type,
            "amount": t.amount,
            "balance_after": t.balance_after,
            "description": t.description,
            "created_at": t.created_at.isoformat() if t.created_at else None
        } for t in transactions]
    }

@app.post("/api/wallet/topup")
async def initiate_wallet_topup(
    topup: WalletTopupRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Initiate wallet top-up via Paystack"""
    
    if topup.amount < 100:
        raise HTTPException(status_code=400, detail="Minimum top-up is 100")
    
    reference = f"wal_{uuid.uuid4().hex[:12]}"
    
    # Create payment record
    payment = Payment(
        user_id=user.id,
        reference=reference,
        amount=topup.amount,
        payment_type="wallet_topup"
    )
    db.add(payment)
    await db.commit()
    
    # Initialize Paystack transaction
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.paystack.co/transaction/initialize",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"},
            json={
                "email": user.email,
                "amount": int(topup.amount * 100),
                "reference": reference,
                "callback_url": f"{os.environ.get('FRONTEND_URL', '')}/wallet/callback"
            }
        )
        data = response.json()
    
    if not data.get("status"):
        raise HTTPException(status_code=400, detail="Payment initialization failed")
    
    return {
        "authorization_url": data["data"]["authorization_url"],
        "reference": reference,
        "amount": topup.amount
    }

@app.get("/api/wallet/verify/{reference}")
async def verify_wallet_topup(
    reference: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Verify wallet top-up payment"""
    
    payment_result = await db.execute(
        select(Payment).where(and_(
            Payment.reference == reference,
            Payment.user_id == user.id
        ))
    )
    payment = payment_result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    
    if payment.status == "success":
        return {"status": "success", "message": "Already verified"}
    
    # Verify with Paystack
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
        )
        data = response.json()
    
    if data.get("data", {}).get("status") == "success":
        # Update payment status
        await db.execute(
            update(Payment).where(Payment.id == payment.id)
            .values(status="success", verified_at=datetime.now(timezone.utc))
        )
        
        # Credit wallet
        new_balance = user.wallet_balance + payment.amount
        await db.execute(
            update(User).where(User.id == user.id).values(wallet_balance=new_balance)
        )
        
        # Log transaction
        transaction = WalletTransaction(
            user_id=user.id,
            transaction_type="topup",
            amount=payment.amount,
            balance_after=new_balance,
            description=f"Wallet top-up via Paystack",
            reference=reference
        )
        db.add(transaction)
        await db.commit()
        
        return {"status": "success", "balance": new_balance}
    
    return {"status": "pending", "message": "Payment not yet confirmed"}


# ==================== PUSH NOTIFICATION ENDPOINTS ====================

@app.get("/api/push/config")
async def get_push_config():
    return {
        "vapid_public_key": VAPID_PUBLIC_KEY,
        "enabled": bool(VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY)
    }

@app.post("/api/push/subscribe")
async def subscribe_push(
    data: PushSubscribeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    subscription = PushSubscription(
        user_id=user.id,
        endpoint=data.subscription.get("endpoint"),
        keys=data.subscription.get("keys"),
        subscription=data.subscription
    )
    
    # Upsert
    existing = await db.execute(
        select(PushSubscription).where(
            PushSubscription.endpoint == data.subscription.get("endpoint")
        )
    )
    if existing.scalar_one_or_none():
        await db.execute(
            update(PushSubscription)
            .where(PushSubscription.endpoint == data.subscription.get("endpoint"))
            .values(user_id=user.id, subscription=data.subscription)
        )
    else:
        db.add(subscription)
    
    await db.commit()
    
    return {"success": True, "message": "Subscribed to push notifications"}

@app.post("/api/push/unsubscribe")
async def unsubscribe_push(
    data: PushUnsubscribeRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    await db.execute(
        delete(PushSubscription).where(and_(
            PushSubscription.endpoint == data.endpoint,
            PushSubscription.user_id == user.id
        ))
    )
    await db.commit()
    
    return {"success": True, "message": "Unsubscribed from push notifications"}

@app.post("/api/push/register-device")
async def register_mobile_device(
    token: str,
    platform: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Register mobile device for push notifications"""
    
    device = MobileDevice(
        user_id=user.id,
        token=token,
        platform=platform
    )
    
    # Upsert
    existing = await db.execute(
        select(MobileDevice).where(MobileDevice.token == token)
    )
    if existing.scalar_one_or_none():
        await db.execute(
            update(MobileDevice).where(MobileDevice.token == token)
            .values(user_id=user.id, platform=platform)
        )
    else:
        db.add(device)
    
    await db.commit()
    
    return {"success": True, "message": "Device registered"}


# ==================== PAYMENT ENDPOINTS ====================

@app.post("/api/payments/initiate")
async def initiate_payment(
    order_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    order_result = await db.execute(
        select(Order).where(and_(Order.id == order_id, Order.merchant_id == user.id))
    )
    order = order_result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    if order.paid:
        raise HTTPException(status_code=400, detail="Order already paid")
    
    reference = f"ord_{uuid.uuid4().hex[:12]}"
    
    payment = Payment(
        user_id=user.id,
        order_id=order_id,
        reference=reference,
        amount=order.total_price,
        payment_type="order"
    )
    db.add(payment)
    await db.commit()
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.paystack.co/transaction/initialize",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"},
            json={
                "email": user.email,
                "amount": int(order.total_price * 100),
                "reference": reference,
                "metadata": {"order_id": order_id}
            }
        )
        data = response.json()
    
    if not data.get("status"):
        raise HTTPException(status_code=400, detail="Payment initialization failed")
    
    return {
        "authorization_url": data["data"]["authorization_url"],
        "reference": reference,
        "amount": order.total_price
    }

@app.get("/api/payments/verify/{reference}")
async def verify_payment(
    reference: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    payment_result = await db.execute(
        select(Payment).where(and_(
            Payment.reference == reference,
            Payment.user_id == user.id
        ))
    )
    payment = payment_result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    
    if payment.status == "success":
        return {"status": "success", "message": "Already verified"}
    
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
        )
        data = response.json()
    
    if data.get("data", {}).get("status") == "success":
        await db.execute(
            update(Payment).where(Payment.id == payment.id)
            .values(status="success", verified_at=datetime.now(timezone.utc))
        )
        
        if payment.order_id:
            await db.execute(
                update(Order).where(Order.id == payment.order_id)
                .values(paid=True, payment_reference=reference)
            )
        
        await db.commit()
        
        return {"status": "success", "message": "Payment verified"}
    
    return {"status": "pending", "message": "Payment not yet confirmed"}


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


@app.get("/api/ecommerce/integrations")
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


@app.post("/api/ecommerce/integrations")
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


@app.delete("/api/ecommerce/integrations/{integration_id}")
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


@app.get("/api/ecommerce/integrations/{integration_id}/vendors")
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


@app.post("/api/ecommerce/integrations/{integration_id}/vendors")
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


@app.post("/api/ecommerce/orders")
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


@app.post("/api/ecommerce/rates")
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


@app.get("/api/ecommerce/orders/{external_order_id}")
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


@app.get("/api/ecommerce/track/{tracking_code}")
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

@app.post("/api/ecommerce/webhook/{integration_id}")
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


# ==================== DASHBOARD STATS ====================

@app.get("/api/dashboard/stats")
async def get_dashboard_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if user.active_role == "merchant":
        # Merchant stats
        orders_result = await db.execute(
            select(func.count()).select_from(Order).where(Order.merchant_id == user.id)
        )
        total_orders = orders_result.scalar()
        
        active_result = await db.execute(
            select(func.count()).select_from(Order).where(and_(
                Order.merchant_id == user.id,
                Order.status.in_(["pending", "matched", "in_transit"])
            ))
        )
        active_orders = active_result.scalar()
        
        return {
            "total_orders": total_orders,
            "active_orders": active_orders,
            "wallet_balance": user.wallet_balance,
            "api_keys_count": 0  # Calculate if needed
        }
    else:
        # Provider stats
        assets_result = await db.execute(
            select(func.count()).select_from(Asset).where(Asset.owner_id == user.id)
        )
        total_assets = assets_result.scalar()
        
        active_result = await db.execute(
            select(func.count()).select_from(Asset).where(and_(
                Asset.owner_id == user.id,
                Asset.status == "available"
            ))
        )
        active_assets = active_result.scalar()
        
        return {
            "total_assets": total_assets,
            "active_assets": active_assets,
            "completed_jobs": 0,
            "total_earnings": 0,
            "rating": user.rating,
            "trust_tier": user.trust_tier
        }


@app.get("/api/prompts")
async def get_prompts(user: User = Depends(get_current_user)):
    """Get smart prompts for the user based on their role and data"""
    prompts = []
    
    if user.active_role == "merchant":
        prompts = [
            {
                "id": "1",
                "text": "Book storage for your inventory",
                "action": "/orders/new",
                "icon": "warehouse"
            },
            {
                "id": "2", 
                "text": "Find transport for your goods",
                "action": "/orders/new",
                "icon": "truck"
            },
            {
                "id": "3",
                "text": "Generate API keys for e-commerce integration",
                "action": "/api-keys",
                "icon": "key"
            }
        ]
    else:
        prompts = [
            {
                "id": "1",
                "text": "Add a new asset to your fleet",
                "action": "/assets",
                "icon": "plus"
            },
            {
                "id": "2",
                "text": "View your assigned jobs",
                "action": "/driver",
                "icon": "truck"
            },
            {
                "id": "3",
                "text": "Check your earnings",
                "action": "/driver",
                "icon": "dollar"
            }
        ]
    
    return {"prompts": prompts}


# ==================== SMART RECOMMENDATIONS ====================

class RecommendationRequest(BaseModel):
    storage_category: str  # agricultural / non_agricultural
    perishable_type: str   # perishable / non_perishable
    slots_needed: int = 1
    user_city: Optional[str] = None
    user_state: Optional[str] = None

@app.post("/api/recommendations/storage")
async def get_storage_recommendations(
    request: RecommendationRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get smart storage recommendations based on category, type, and proximity"""
    
    # Build base query for matching storage assets
    query = select(Asset).where(
        and_(
            Asset.asset_type.in_(["warehouse", "dark_store", "cold_storage"]),
            Asset.status == "available",
            Asset.storage_category == request.storage_category,
            Asset.perishable_type == request.perishable_type,
            Asset.available_slots >= request.slots_needed
        )
    )
    
    result = await db.execute(query)
    assets = result.scalars().all()
    
    # Score and rank recommendations
    recommendations = []
    slot_ref = get_slot_reference(request.storage_category, request.perishable_type)
    
    for asset in assets:
        score = 0
        match_reasons = []
        
        # Base score for matching quadrant
        score += 50
        match_reasons.append(f"Matches {slot_ref.quadrant} requirements")
        
        # Proximity scoring
        proximity_label = "Other Region"
        if request.user_city and asset.city:
            if asset.city.lower() == request.user_city.lower():
                score += 30
                proximity_label = "Same City"
                match_reasons.append("Located in your city")
            elif request.user_state and asset.state:
                if asset.state.lower() == request.user_state.lower():
                    score += 15
                    proximity_label = "Same State"
                    match_reasons.append("Located in your state")
        
        # Capacity scoring - prefer assets with good availability
        availability_ratio = asset.available_slots / max(asset.total_slots, 1)
        if availability_ratio > 0.7:
            score += 10
            match_reasons.append("High availability")
        elif availability_ratio > 0.4:
            score += 5
        
        # Trusted partner bonus
        if asset.is_trusted:
            score += 15
            match_reasons.append("Trusted Partner")
        
        # Price competitiveness (lower is better)
        if asset.price_per_slot:
            if asset.price_per_slot < 500:
                score += 10
                match_reasons.append("Competitive pricing")
            elif asset.price_per_slot < 800:
                score += 5
        
        # Get owner info
        owner_result = await db.execute(select(User).where(User.id == asset.owner_id))
        owner = owner_result.scalar_one_or_none()
        
        # Calculate estimated price
        estimated_price = (asset.price_per_slot or 500) * request.slots_needed
        
        recommendations.append({
            "id": asset.id,
            "name": asset.name,
            "asset_type": asset.asset_type,
            "location": {
                "city": asset.city,
                "state": asset.state,
                "address": asset.address
            },
            "proximity": proximity_label,
            "available_slots": asset.available_slots,
            "total_slots": asset.total_slots,
            "price_per_slot": asset.price_per_slot or 500,
            "estimated_price": estimated_price,
            "is_trusted": asset.is_trusted,
            "owner_name": owner.business_name or owner.full_name if owner else "Unknown",
            "owner_rating": owner.rating if owner else 0,
            "match_score": min(score, 100),  # Cap at 100
            "match_reasons": match_reasons[:3],  # Top 3 reasons
            "quadrant": slot_ref.quadrant,
            "slot_reference": slot_ref.reference_text,
            "features": asset.features or []
        })
    
    # Sort by score (highest first)
    recommendations.sort(key=lambda x: -x["match_score"])
    
    # Return top 5 recommendations
    return {
        "recommendations": recommendations[:5],
        "total_found": len(recommendations),
        "quadrant": slot_ref.quadrant,
        "category": request.storage_category,
        "perishable_type": request.perishable_type,
        "reference_text": slot_ref.reference_text
    }


@app.get("/api/recommendations/transport")
async def get_transport_recommendations(
    pickup_city: str,
    pickup_state: Optional[str] = None,
    delivery_city: Optional[str] = None,
    vehicle_type: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get smart transport recommendations based on route and vehicle needs"""
    
    # Build query
    query = select(Asset).where(
        and_(
            Asset.asset_type.in_(["truck", "minivan", "bike", "drone", "tanker", "reefer_truck"]),
            Asset.status == "available"
        )
    )
    
    if vehicle_type:
        query = query.where(Asset.asset_type == vehicle_type)
    
    # Prefer assets in pickup city
    result = await db.execute(query)
    assets = result.scalars().all()
    
    recommendations = []
    
    for asset in assets:
        score = 50  # Base score
        match_reasons = []
        
        # Proximity to pickup
        if asset.city and asset.city.lower() == pickup_city.lower():
            score += 30
            match_reasons.append("Located at pickup city")
        elif asset.state and pickup_state and asset.state.lower() == pickup_state.lower():
            score += 15
            match_reasons.append("Located in pickup state")
        
        # Trusted bonus
        if asset.is_trusted:
            score += 15
            match_reasons.append("Trusted Partner")
        
        # Get owner
        owner_result = await db.execute(select(User).where(User.id == asset.owner_id))
        owner = owner_result.scalar_one_or_none()
        
        recommendations.append({
            "id": asset.id,
            "name": asset.name,
            "asset_type": asset.asset_type,
            "location": {
                "city": asset.city,
                "state": asset.state
            },
            "price_per_km": asset.price_per_km,
            "is_trusted": asset.is_trusted,
            "owner_name": owner.business_name or owner.full_name if owner else "Unknown",
            "owner_rating": owner.rating if owner else 0,
            "match_score": min(score, 100),
            "match_reasons": match_reasons[:3],
            "features": asset.features or [],
            "wheeler_type": asset.wheeler_type
        })
    
    recommendations.sort(key=lambda x: -x["match_score"])
    
    return {
        "recommendations": recommendations[:5],
        "total_found": len(recommendations),
        "pickup_city": pickup_city
    }


# ==================== PRICE ALERTS ====================

class PriceAlertCreate(BaseModel):
    city: Optional[str] = None
    state: Optional[str] = None
    storage_category: str
    perishable_type: str
    max_price_per_slot: float
    notification_method: str = "push"

class PriceAlertResponse(BaseModel):
    id: str
    city: Optional[str]
    state: Optional[str]
    storage_category: str
    perishable_type: str
    max_price_per_slot: float
    is_active: bool
    notification_method: str
    trigger_count: int
    created_at: str

# Import PriceAlert model
from models import PriceAlert

@app.get("/api/price-alerts")
async def get_price_alerts(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get all price alerts for the current user"""
    result = await db.execute(
        select(PriceAlert).where(PriceAlert.user_id == user.id).order_by(PriceAlert.created_at.desc())
    )
    alerts = result.scalars().all()
    
    return [{
        "id": a.id,
        "city": a.city,
        "state": a.state,
        "storage_category": a.storage_category,
        "perishable_type": a.perishable_type,
        "max_price_per_slot": a.max_price_per_slot,
        "is_active": a.is_active,
        "notification_method": a.notification_method,
        "trigger_count": a.trigger_count,
        "last_triggered": a.last_triggered.isoformat() if a.last_triggered else None,
        "created_at": a.created_at.isoformat() if a.created_at else None
    } for a in alerts]

@app.post("/api/price-alerts")
async def create_price_alert(
    alert_data: PriceAlertCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new price alert"""
    
    # Check for duplicate alerts
    existing = await db.execute(
        select(PriceAlert).where(and_(
            PriceAlert.user_id == user.id,
            PriceAlert.city == alert_data.city,
            PriceAlert.storage_category == alert_data.storage_category,
            PriceAlert.perishable_type == alert_data.perishable_type,
            PriceAlert.is_active == True
        ))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Similar alert already exists")
    
    alert = PriceAlert(
        user_id=user.id,
        city=alert_data.city,
        state=alert_data.state,
        storage_category=alert_data.storage_category,
        perishable_type=alert_data.perishable_type,
        max_price_per_slot=alert_data.max_price_per_slot,
        notification_method=alert_data.notification_method
    )
    
    db.add(alert)
    await db.commit()
    await db.refresh(alert)
    
    return {
        "id": alert.id,
        "message": "Price alert created successfully",
        "alert": {
            "city": alert.city,
            "storage_category": alert.storage_category,
            "max_price_per_slot": alert.max_price_per_slot
        }
    }

@app.delete("/api/price-alerts/{alert_id}")
async def delete_price_alert(
    alert_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a price alert"""
    result = await db.execute(
        select(PriceAlert).where(and_(PriceAlert.id == alert_id, PriceAlert.user_id == user.id))
    )
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    await db.execute(delete(PriceAlert).where(PriceAlert.id == alert_id))
    await db.commit()
    
    return {"message": "Alert deleted"}

@app.put("/api/price-alerts/{alert_id}/toggle")
async def toggle_price_alert(
    alert_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Toggle a price alert on/off"""
    result = await db.execute(
        select(PriceAlert).where(and_(PriceAlert.id == alert_id, PriceAlert.user_id == user.id))
    )
    alert = result.scalar_one_or_none()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    
    new_status = not alert.is_active
    await db.execute(
        update(PriceAlert).where(PriceAlert.id == alert_id).values(is_active=new_status)
    )
    await db.commit()
    
    return {"message": f"Alert {'activated' if new_status else 'deactivated'}", "is_active": new_status}

@app.post("/api/price-alerts/check")
async def check_price_alerts(db: AsyncSession = Depends(get_db)):
    """Check all active alerts and notify users of matching storage deals"""
    
    # Get all active alerts
    alerts_result = await db.execute(
        select(PriceAlert).where(PriceAlert.is_active == True)
    )
    alerts = alerts_result.scalars().all()
    
    triggered_count = 0
    
    for alert in alerts:
        # Find matching storage assets below the price threshold
        query = select(Asset).where(
            and_(
                Asset.asset_type.in_(["warehouse", "dark_store", "cold_storage"]),
                Asset.status == "available",
                Asset.storage_category == alert.storage_category,
                Asset.perishable_type == alert.perishable_type,
                Asset.price_per_slot <= alert.max_price_per_slot,
                Asset.available_slots > 0
            )
        )
        
        if alert.city:
            query = query.where(Asset.city == alert.city)
        if alert.state:
            query = query.where(Asset.state == alert.state)
        
        result = await db.execute(query.limit(3))
        matching_assets = result.scalars().all()
        
        if matching_assets:
            # Notify the user
            best_deal = matching_assets[0]
            await notify_user(
                alert.user_id,
                "Price Alert: Storage Deal Found!",
                f"{best_deal.name} in {best_deal.city} is now ₦{best_deal.price_per_slot}/slot (your target: ₦{alert.max_price_per_slot})",
                "/orders/new",
                db
            )
            
            # Update alert stats
            await db.execute(
                update(PriceAlert).where(PriceAlert.id == alert.id)
                .values(
                    last_triggered=datetime.now(timezone.utc),
                    trigger_count=alert.trigger_count + 1
                )
            )
            triggered_count += 1
    
    await db.commit()
    
    return {"checked": len(alerts), "triggered": triggered_count}


# ==================== HEALTH CHECK ====================

@app.get("/api/health")
async def health_check():
    return {"status": "healthy", "version": "2.0.0", "database": "postgresql"}
