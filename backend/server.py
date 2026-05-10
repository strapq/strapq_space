from fastapi import FastAPI, APIRouter, Depends, HTTPException, status, Header, Query, Request
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional, Literal
import uuid
from datetime import datetime, timezone, timedelta
import bcrypt
import jwt
import secrets
import httpx
import hmac
import hashlib
import json

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# JWT Settings
JWT_SECRET = os.environ.get('JWT_SECRET', 'strapq-secret-key-change-in-production')
JWT_ALGORITHM = "HS256"
JWT_EXPIRATION_HOURS = 24

# Paystack Settings
PAYSTACK_SECRET_KEY = os.environ.get('PAYSTACK_SECRET_KEY', '')
PAYSTACK_PUBLIC_KEY = os.environ.get('PAYSTACK_PUBLIC_KEY', '')

# VAPID Keys for Web Push (generate with: npx web-push generate-vapid-keys)
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_SUBJECT = os.environ.get('VAPID_SUBJECT', 'mailto:admin@strapq.com')

# Create the main app
app = FastAPI(title="strapQ Logistics OS", version="1.0.0")

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# ==================== MODELS ====================

# User Models
class UserBase(BaseModel):
    email: EmailStr
    full_name: str
    phone: str
    business_name: Optional[str] = None

class UserCreate(UserBase):
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(UserBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    roles: List[str] = Field(default_factory=lambda: ["merchant"])  # merchant, provider
    active_role: str = "merchant"
    trust_tier: str = "bronze"  # bronze, silver, gold
    kyc_verified: bool = False
    insurance_verified: bool = False
    rating: float = 0.0
    total_ratings: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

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
    insurance_verified: bool
    rating: float

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

# Asset Models
AssetType = Literal["warehouse", "cold_storage", "dark_store", "truck", "minivan", "bike", "drone", "tanker", "bicycle", "reefer_truck"]
AssetStatus = Literal["available", "busy", "maintenance", "offline"]

class AssetLocation(BaseModel):
    address: str
    city: str
    state: str
    lat: float
    lng: float

class AssetCapacity(BaseModel):
    total_volume: float  # cubic meters
    available_volume: float
    total_weight: float  # kg
    available_weight: float

class AssetBase(BaseModel):
    name: str
    asset_type: AssetType
    location: AssetLocation
    capacity: AssetCapacity
    description: Optional[str] = None
    price_per_km: Optional[float] = None  # For vehicles
    price_per_day: Optional[float] = None  # For storage
    features: List[str] = Field(default_factory=list)  # e.g., ["refrigerated", "gps_tracking"]

class AssetCreate(AssetBase):
    pass

class Asset(AssetBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    owner_id: str
    status: AssetStatus = "available"
    current_capacity_percent: float = 100.0
    is_trusted: bool = False
    temperature: Optional[float] = None  # For cold storage
    wheeler_type: Optional[int] = None  # 2, 3, 4, 6, 10, 18 wheelers
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class AssetResponse(BaseModel):
    id: str
    name: str
    asset_type: str
    location: AssetLocation
    capacity: AssetCapacity
    status: str
    owner_id: str
    current_capacity_percent: float
    is_trusted: bool
    price_per_km: Optional[float]
    price_per_day: Optional[float]
    features: List[str]
    temperature: Optional[float]
    wheeler_type: Optional[int]
    description: Optional[str]

# Order/Booking Models
OrderStatus = Literal["pending", "matched", "in_transit", "delivered", "cancelled"]
OrderType = Literal["delivery", "storage", "bundled"]

class OrderItem(BaseModel):
    name: str
    quantity: int
    unit: str  # kg, crates, bags, tonnes
    dimensions: Optional[dict] = None  # {length, width, height}
    requires_refrigeration: bool = False

class OrderBase(BaseModel):
    order_type: OrderType
    items: List[OrderItem]
    pickup_location: AssetLocation
    delivery_location: Optional[AssetLocation] = None
    storage_duration_days: Optional[int] = None
    notes: Optional[str] = None
    preferred_date: Optional[str] = None

class OrderCreate(OrderBase):
    pass

class Order(OrderBase):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    merchant_id: str
    status: OrderStatus = "pending"
    assigned_assets: List[str] = Field(default_factory=list)
    total_price: float = 0.0
    estimated_delivery: Optional[str] = None
    tracking_code: str = Field(default_factory=lambda: f"STQ-{secrets.token_hex(4).upper()}")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class OrderResponse(BaseModel):
    id: str
    order_type: str
    items: List[OrderItem]
    pickup_location: AssetLocation
    delivery_location: Optional[AssetLocation]
    storage_duration_days: Optional[int]
    status: str
    merchant_id: str
    assigned_assets: List[str]
    total_price: float
    tracking_code: str
    estimated_delivery: Optional[str]
    notes: Optional[str]
    created_at: str

# API Key Models
class APIKeyCreate(BaseModel):
    name: str
    platform: str  # shopify, woocommerce, custom

class APIKey(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    name: str
    platform: str
    key: str = Field(default_factory=lambda: f"stq_live_{secrets.token_hex(24)}")
    is_active: bool = True
    trusted_partners_only: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class APIKeyResponse(BaseModel):
    id: str
    name: str
    platform: str
    key: str
    is_active: bool
    trusted_partners_only: bool
    created_at: str

# Smart Prompt Models
class SmartPrompt(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    role: str  # merchant or provider
    message: str
    action_type: str  # book_now, list_asset, optimize
    action_data: dict
    priority: int = 1
    is_read: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# ==================== AUTH HELPERS ====================

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())

def create_token(user_id: str) -> str:
    payload = {
        "sub": user_id,
        "exp": datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

async def get_current_user(authorization: str = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    token = authorization.split(" ")[1]
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        user = await db.users.find_one({"id": user_id}, {"_id": 0, "password": 0})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

# ==================== AUTH ENDPOINTS ====================

@api_router.post("/auth/register", response_model=TokenResponse)
async def register(user_data: UserCreate):
    existing = await db.users.find_one({"email": user_data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    user = User(**user_data.model_dump(exclude={"password"}))
    user_dict = user.model_dump()
    user_dict["password"] = hash_password(user_data.password)
    user_dict["created_at"] = user_dict["created_at"].isoformat()
    
    await db.users.insert_one(user_dict)
    
    token = create_token(user.id)
    return TokenResponse(
        access_token=token,
        user=UserResponse(**{k: v for k, v in user_dict.items() if k != "password" and k != "created_at"})
    )

@api_router.post("/auth/login", response_model=TokenResponse)
async def login(credentials: UserLogin):
    user = await db.users.find_one({"email": credentials.email}, {"_id": 0})
    if not user or not verify_password(credentials.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    token = create_token(user["id"])
    user_response = {k: v for k, v in user.items() if k != "password" and k != "created_at"}
    return TokenResponse(access_token=token, user=UserResponse(**user_response))

@api_router.get("/auth/me", response_model=UserResponse)
async def get_me(user: dict = Depends(get_current_user)):
    return UserResponse(**user)

@api_router.put("/auth/switch-role")
async def switch_role(user: dict = Depends(get_current_user)):
    new_role = "provider" if user["active_role"] == "merchant" else "merchant"
    
    # Add role if not exists
    roles = user["roles"]
    if new_role not in roles:
        roles.append(new_role)
    
    await db.users.update_one(
        {"id": user["id"]},
        {"$set": {"active_role": new_role, "roles": roles}}
    )
    
    return {"message": f"Switched to {new_role} mode", "active_role": new_role}

# ==================== ASSET ENDPOINTS ====================

@api_router.post("/assets", response_model=AssetResponse)
async def create_asset(asset_data: AssetCreate, user: dict = Depends(get_current_user)):
    asset = Asset(**asset_data.model_dump(), owner_id=user["id"])
    
    # Set trusted status based on user trust tier
    asset.is_trusted = user["trust_tier"] in ["silver", "gold"] and user["kyc_verified"]
    
    asset_dict = asset.model_dump()
    asset_dict["created_at"] = asset_dict["created_at"].isoformat()
    
    await db.assets.insert_one(asset_dict)
    return AssetResponse(**{k: v for k, v in asset_dict.items() if k != "created_at"})

@api_router.get("/assets", response_model=List[AssetResponse])
async def get_assets(
    asset_type: Optional[str] = None,
    status: Optional[str] = None,
    city: Optional[str] = None,
    trusted_only: bool = False,
    user: dict = Depends(get_current_user)
):
    query = {}
    if asset_type:
        query["asset_type"] = asset_type
    if status:
        query["status"] = status
    if city:
        query["location.city"] = {"$regex": city, "$options": "i"}
    if trusted_only:
        query["is_trusted"] = True
    
    assets = await db.assets.find(query, {"_id": 0}).to_list(100)
    return [AssetResponse(**{k: v for k, v in a.items() if k != "created_at"}) for a in assets]

@api_router.get("/assets/my", response_model=List[AssetResponse])
async def get_my_assets(user: dict = Depends(get_current_user)):
    assets = await db.assets.find({"owner_id": user["id"]}, {"_id": 0}).to_list(100)
    return [AssetResponse(**{k: v for k, v in a.items() if k != "created_at"}) for a in assets]

@api_router.get("/assets/{asset_id}", response_model=AssetResponse)
async def get_asset(asset_id: str, user: dict = Depends(get_current_user)):
    asset = await db.assets.find_one({"id": asset_id}, {"_id": 0})
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found")
    return AssetResponse(**{k: v for k, v in asset.items() if k != "created_at"})

@api_router.put("/assets/{asset_id}/status")
async def update_asset_status(asset_id: str, status: AssetStatus, user: dict = Depends(get_current_user)):
    asset = await db.assets.find_one({"id": asset_id, "owner_id": user["id"]})
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found or unauthorized")
    
    await db.assets.update_one({"id": asset_id}, {"$set": {"status": status}})
    return {"message": "Status updated", "status": status}

@api_router.delete("/assets/{asset_id}")
async def delete_asset(asset_id: str, user: dict = Depends(get_current_user)):
    result = await db.assets.delete_one({"id": asset_id, "owner_id": user["id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Asset not found or unauthorized")
    return {"message": "Asset deleted"}

# ==================== ORDER ENDPOINTS ====================

@api_router.post("/orders", response_model=OrderResponse)
async def create_order(order_data: OrderCreate, user: dict = Depends(get_current_user)):
    order = Order(**order_data.model_dump(), merchant_id=user["id"])
    
    # Calculate estimated price (simplified heuristic)
    total_weight = sum(item.quantity for item in order_data.items)
    if order_data.order_type == "delivery":
        order.total_price = total_weight * 500  # ₦500 per unit
    elif order_data.order_type == "storage":
        order.total_price = total_weight * 200 * (order_data.storage_duration_days or 1)
    else:  # bundled
        order.total_price = total_weight * 600
    
    order_dict = order.model_dump()
    order_dict["created_at"] = order_dict["created_at"].isoformat()
    
    await db.orders.insert_one(order_dict)
    
    response_dict = {k: v for k, v in order_dict.items()}
    response_dict["created_at"] = order_dict["created_at"]
    return OrderResponse(**response_dict)

@api_router.get("/orders", response_model=List[OrderResponse])
async def get_orders(
    status: Optional[str] = None,
    order_type: Optional[str] = None,
    user: dict = Depends(get_current_user)
):
    query = {"merchant_id": user["id"]}
    if status:
        query["status"] = status
    if order_type:
        query["order_type"] = order_type
    
    orders = await db.orders.find(query, {"_id": 0}).to_list(100)
    return [OrderResponse(**o) for o in orders]

@api_router.get("/orders/{order_id}", response_model=OrderResponse)
async def get_order(order_id: str, user: dict = Depends(get_current_user)):
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return OrderResponse(**order)

@api_router.put("/orders/{order_id}/status")
async def update_order_status(order_id: str, new_status: OrderStatus, user: dict = Depends(get_current_user)):
    """Update order status (for providers with assigned assets)"""
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check if user is merchant or provider with assigned asset
    is_merchant = order["merchant_id"] == user["id"]
    is_provider = False
    if order.get("assigned_assets"):
        asset = await db.assets.find_one(
            {"id": {"$in": order["assigned_assets"]}, "owner_id": user["id"]},
            {"_id": 0}
        )
        is_provider = asset is not None
    
    if not is_merchant and not is_provider:
        raise HTTPException(status_code=403, detail="Not authorized to update this order")
    
    await db.orders.update_one({"id": order_id}, {"$set": {"status": new_status}})
    
    # Send push notification based on status change
    try:
        if new_status == "in_transit":
            # Notify merchant that delivery started
            await notify_user(
                order["merchant_id"],
                "Delivery Started",
                f"Your order {order['tracking_code']} is now in transit!",
                f"/track/{order['tracking_code']}"
            )
        elif new_status == "delivered":
            # Notify merchant that delivery is complete
            await notify_user(
                order["merchant_id"],
                "Delivery Complete",
                f"Your order {order['tracking_code']} has been delivered!",
                "/orders"
            )
    except Exception as e:
        logger.error(f"Failed to send notification: {e}")
    
    return {"message": "Status updated", "status": new_status}

@api_router.put("/orders/{order_id}/assign")
async def assign_order_to_asset(order_id: str, asset_id: str, user: dict = Depends(get_current_user)):
    """Assign an order to an asset (merchant can assign to any available asset)"""
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Check if user is the merchant who created the order
    if order["merchant_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Only the merchant can assign this order")
    
    # Find the asset
    asset = await db.assets.find_one({"id": asset_id, "status": "available"}, {"_id": 0})
    if not asset:
        raise HTTPException(status_code=404, detail="Asset not found or not available")
    
    # Assign the asset to the order
    await db.orders.update_one(
        {"id": order_id},
        {"$set": {"assigned_assets": [asset_id], "status": "matched"}}
    )
    
    # Update asset status
    await db.assets.update_one({"id": asset_id}, {"$set": {"status": "busy"}})
    
    # Notify the asset owner about the new job
    try:
        await notify_user(
            asset["owner_id"],
            "New Job Assigned!",
            f"You have a new {order['order_type']} job: {order['tracking_code']}",
            "/driver"
        )
    except Exception as e:
        logger.error(f"Failed to send job assignment notification: {e}")
    
    return {
        "message": "Order assigned successfully",
        "order_id": order_id,
        "asset_id": asset_id,
        "status": "matched"
    }

@api_router.get("/driver/jobs")
async def get_driver_jobs(user: dict = Depends(get_current_user)):
    """Get all jobs assigned to the driver's assets"""
    # Get user's asset IDs
    assets = await db.assets.find({"owner_id": user["id"]}, {"_id": 0, "id": 1}).to_list(100)
    asset_ids = [a["id"] for a in assets]
    
    if not asset_ids:
        return {"jobs": [], "stats": {"total": 0, "in_transit": 0, "completed": 0, "earnings": 0}}
    
    # Get orders where user's assets are assigned
    orders = await db.orders.find(
        {"assigned_assets": {"$in": asset_ids}},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    # Calculate stats
    total = len(orders)
    in_transit = len([o for o in orders if o["status"] == "in_transit"])
    completed = len([o for o in orders if o["status"] == "delivered"])
    earnings = sum(o.get("total_price", 0) * 0.85 for o in orders if o["status"] == "delivered")
    
    return {
        "jobs": orders,
        "stats": {
            "total": total,
            "in_transit": in_transit,
            "completed": completed,
            "earnings": earnings
        }
    }

@api_router.get("/orders/track/{tracking_code}")
async def track_order(tracking_code: str):
    order = await db.orders.find_one({"tracking_code": tracking_code}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return {
        "tracking_code": order["tracking_code"],
        "status": order["status"],
        "order_type": order["order_type"],
        "estimated_delivery": order.get("estimated_delivery")
    }

# ==================== HEURISTIC MATCHER ====================

@api_router.post("/match")
async def find_matches(order_data: OrderCreate, user: dict = Depends(get_current_user)):
    """
    The Heuristic Matcher - finds optimal assets for an order
    Prioritizes bundled logistics and top-up jobs
    """
    matches = []
    
    # Calculate total volume/weight needed
    total_weight = sum(item.quantity for item in order_data.items)
    requires_cold = any(item.requires_refrigeration for item in order_data.items)
    
    # Build query for assets
    pickup_city = order_data.pickup_location.city
    
    if order_data.order_type == "delivery":
        # Find vehicles
        vehicle_query = {
            "asset_type": {"$in": ["truck", "minivan", "bike", "drone"]},
            "status": "available",
            "location.city": {"$regex": pickup_city, "$options": "i"}
        }
        if requires_cold:
            vehicle_query["features"] = "refrigerated"
        
        vehicles = await db.assets.find(vehicle_query, {"_id": 0}).to_list(10)
        
        for v in vehicles:
            if v["capacity"]["available_weight"] >= total_weight:
                price = (v.get("price_per_km") or 100) * 50  # Estimated 50km
                matches.append({
                    "asset": AssetResponse(**{k: val for k, val in v.items() if k != "created_at"}),
                    "type": "vehicle",
                    "estimated_price": price,
                    "capacity_match": min(100, (v["capacity"]["available_weight"] / total_weight) * 100),
                    "is_trusted": v.get("is_trusted", False)
                })
    
    elif order_data.order_type == "storage":
        # Find storage facilities
        storage_query = {
            "asset_type": {"$in": ["warehouse", "cold_storage", "dark_store"]},
            "status": "available",
            "location.city": {"$regex": pickup_city, "$options": "i"}
        }
        if requires_cold:
            storage_query["asset_type"] = "cold_storage"
        
        storages = await db.assets.find(storage_query, {"_id": 0}).to_list(10)
        
        for s in storages:
            if s["capacity"]["available_weight"] >= total_weight:
                price = (s.get("price_per_day") or 5000) * (order_data.storage_duration_days or 1)
                matches.append({
                    "asset": AssetResponse(**{k: val for k, val in s.items() if k != "created_at"}),
                    "type": "storage",
                    "estimated_price": price,
                    "capacity_match": min(100, (s["capacity"]["available_weight"] / total_weight) * 100),
                    "is_trusted": s.get("is_trusted", False)
                })
    
    else:  # bundled
        # Find both storage and vehicle
        delivery_city = order_data.delivery_location.city if order_data.delivery_location else pickup_city
        
        storage_query = {
            "asset_type": {"$in": ["warehouse", "cold_storage", "dark_store"]},
            "status": "available",
            "location.city": {"$regex": delivery_city, "$options": "i"}
        }
        if requires_cold:
            storage_query["asset_type"] = "cold_storage"
        
        storages = await db.assets.find(storage_query, {"_id": 0}).to_list(5)
        
        vehicle_query = {
            "asset_type": {"$in": ["truck", "minivan"]},
            "status": "available",
            "location.city": {"$regex": pickup_city, "$options": "i"}
        }
        if requires_cold:
            vehicle_query["features"] = "refrigerated"
        
        vehicles = await db.assets.find(vehicle_query, {"_id": 0}).to_list(5)
        
        # Create bundled matches
        for s in storages:
            for v in vehicles:
                if (s["capacity"]["available_weight"] >= total_weight and 
                    v["capacity"]["available_weight"] >= total_weight):
                    storage_price = (s.get("price_per_day") or 5000) * (order_data.storage_duration_days or 1)
                    transport_price = (v.get("price_per_km") or 100) * 100
                    bundle_discount = 0.1  # 10% bundle discount
                    total_price = (storage_price + transport_price) * (1 - bundle_discount)
                    
                    matches.append({
                        "bundle": {
                            "storage": AssetResponse(**{k: val for k, val in s.items() if k != "created_at"}),
                            "vehicle": AssetResponse(**{k: val for k, val in v.items() if k != "created_at"})
                        },
                        "type": "bundled",
                        "estimated_price": total_price,
                        "savings": (storage_price + transport_price) * bundle_discount,
                        "is_trusted": s.get("is_trusted", False) and v.get("is_trusted", False)
                    })
    
    # Sort by trusted first, then by price
    matches.sort(key=lambda x: (not x.get("is_trusted", False), x.get("estimated_price", 0)))
    
    return {
        "matches": matches[:5],
        "total_found": len(matches),
        "query_params": {
            "order_type": order_data.order_type,
            "total_weight": total_weight,
            "requires_cold": requires_cold,
            "pickup_city": pickup_city
        }
    }

# ==================== API KEY ENDPOINTS ====================

@api_router.post("/api-keys", response_model=APIKeyResponse)
async def create_api_key(key_data: APIKeyCreate, user: dict = Depends(get_current_user)):
    api_key = APIKey(**key_data.model_dump(), user_id=user["id"])
    api_key_dict = api_key.model_dump()
    api_key_dict["created_at"] = api_key_dict["created_at"].isoformat()
    
    await db.api_keys.insert_one(api_key_dict)
    return APIKeyResponse(**{k: v for k, v in api_key_dict.items()})

@api_router.get("/api-keys", response_model=List[APIKeyResponse])
async def get_api_keys(user: dict = Depends(get_current_user)):
    keys = await db.api_keys.find({"user_id": user["id"]}, {"_id": 0}).to_list(100)
    return [APIKeyResponse(**k) for k in keys]

@api_router.put("/api-keys/{key_id}/toggle-trusted")
async def toggle_trusted_partners(key_id: str, user: dict = Depends(get_current_user)):
    key = await db.api_keys.find_one({"id": key_id, "user_id": user["id"]})
    if not key:
        raise HTTPException(status_code=404, detail="API Key not found")
    
    new_value = not key.get("trusted_partners_only", False)
    await db.api_keys.update_one({"id": key_id}, {"$set": {"trusted_partners_only": new_value}})
    return {"trusted_partners_only": new_value}

@api_router.delete("/api-keys/{key_id}")
async def delete_api_key(key_id: str, user: dict = Depends(get_current_user)):
    result = await db.api_keys.delete_one({"id": key_id, "user_id": user["id"]})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="API Key not found")
    return {"message": "API Key deleted"}

# ==================== SMART PROMPTS ====================

@api_router.get("/prompts")
async def get_smart_prompts(user: dict = Depends(get_current_user)):
    """Generate context-aware smart prompts based on user data"""
    prompts = []
    
    if user["active_role"] == "merchant":
        # Check for pending orders
        pending_orders = await db.orders.count_documents({"merchant_id": user["id"], "status": "pending"})
        if pending_orders > 0:
            prompts.append({
                "id": str(uuid.uuid4()),
                "message": f"You have {pending_orders} pending orders. Find available trucks nearby?",
                "action_type": "find_transport",
                "priority": 1
            })
        
        # Check for available trucks with empty space
        available_trucks = await db.assets.find({
            "asset_type": {"$in": ["truck", "minivan"]},
            "status": "available",
            "current_capacity_percent": {"$gt": 30}
        }, {"_id": 0}).to_list(3)
        
        if available_trucks:
            prompts.append({
                "id": str(uuid.uuid4()),
                "message": f"{len(available_trucks)} trucks nearby with empty space. Save up to ₦15,000 by booking now!",
                "action_type": "book_now",
                "priority": 2
            })
    
    else:  # provider
        # Check for idle assets
        my_assets = await db.assets.find({"owner_id": user["id"]}, {"_id": 0}).to_list(100)
        idle_assets = [a for a in my_assets if a["status"] == "available"]
        
        if idle_assets:
            asset = idle_assets[0]
            if asset["asset_type"] in ["warehouse", "cold_storage", "dark_store"]:
                prompts.append({
                    "id": str(uuid.uuid4()),
                    "message": f"Your {asset['name']} has been idle. List it as a Dark Store for local retailers?",
                    "action_type": "list_asset",
                    "priority": 1
                })
            else:
                prompts.append({
                    "id": str(uuid.uuid4()),
                    "message": f"Your {asset['name']} is available. Accept third-party deliveries to earn extra?",
                    "action_type": "accept_jobs",
                    "priority": 1
                })
        
        # Check earnings potential
        total_assets = len(my_assets)
        if total_assets > 0:
            prompts.append({
                "id": str(uuid.uuid4()),
                "message": f"You have {total_assets} assets. Upgrade to Trusted Partner for 20% more bookings!",
                "action_type": "upgrade_tier",
                "priority": 3
            })
    
    return {"prompts": prompts, "role": user["active_role"]}

# ==================== DASHBOARD STATS ====================

@api_router.get("/stats/merchant")
async def get_merchant_stats(user: dict = Depends(get_current_user)):
    total_orders = await db.orders.count_documents({"merchant_id": user["id"]})
    pending_orders = await db.orders.count_documents({"merchant_id": user["id"], "status": "pending"})
    in_transit = await db.orders.count_documents({"merchant_id": user["id"], "status": "in_transit"})
    delivered = await db.orders.count_documents({"merchant_id": user["id"], "status": "delivered"})
    
    # Calculate total spent
    orders = await db.orders.find({"merchant_id": user["id"]}, {"_id": 0, "total_price": 1}).to_list(1000)
    total_spent = sum(o.get("total_price", 0) for o in orders)
    
    return {
        "total_orders": total_orders,
        "pending_orders": pending_orders,
        "in_transit": in_transit,
        "delivered": delivered,
        "total_spent": total_spent
    }

@api_router.get("/stats/provider")
async def get_provider_stats(user: dict = Depends(get_current_user)):
    total_assets = await db.assets.count_documents({"owner_id": user["id"]})
    active_assets = await db.assets.count_documents({"owner_id": user["id"], "status": {"$in": ["available", "busy"]}})
    
    # Get jobs assigned to user's assets
    my_asset_ids = [a["id"] async for a in db.assets.find({"owner_id": user["id"]}, {"id": 1})]
    completed_jobs = await db.orders.count_documents({"assigned_assets": {"$in": my_asset_ids}, "status": "delivered"})
    
    # Calculate earnings (simplified)
    earnings = completed_jobs * 5000  # Average ₦5000 per job
    
    return {
        "total_assets": total_assets,
        "active_assets": active_assets,
        "completed_jobs": completed_jobs,
        "total_earnings": earnings,
        "rating": user.get("rating", 0),
        "trust_tier": user.get("trust_tier", "bronze")
    }

# ==================== EXTERNAL API (E-commerce) ====================

async def validate_api_key(x_api_key: str = Header(None)):
    if not x_api_key:
        raise HTTPException(status_code=401, detail="API Key required")
    
    api_key = await db.api_keys.find_one({"key": x_api_key, "is_active": True}, {"_id": 0})
    if not api_key:
        raise HTTPException(status_code=401, detail="Invalid API Key")
    
    return api_key

@api_router.post("/external/orders")
async def create_external_order(order_data: OrderCreate, api_key: dict = Depends(validate_api_key)):
    """External endpoint for e-commerce platforms to create orders"""
    order = Order(**order_data.model_dump(), merchant_id=api_key["user_id"])
    
    # Calculate price
    total_weight = sum(item.quantity for item in order_data.items)
    order.total_price = total_weight * 500
    
    # Find trusted partner if required
    if api_key.get("trusted_partners_only"):
        trusted_asset = await db.assets.find_one({
            "is_trusted": True,
            "status": "available",
            "asset_type": {"$in": ["truck", "minivan", "bike"]},
            "capacity.available_weight": {"$gte": total_weight}
        }, {"_id": 0})
        
        if trusted_asset:
            order.assigned_assets = [trusted_asset["id"]]
            order.status = "matched"
    
    order_dict = order.model_dump()
    order_dict["created_at"] = order_dict["created_at"].isoformat()
    
    await db.orders.insert_one(order_dict)
    
    return {
        "success": True,
        "order_id": order.id,
        "tracking_code": order.tracking_code,
        "status": order.status,
        "assigned_partner": order.assigned_assets[0] if order.assigned_assets else None,
        "webhook_url": f"/api/orders/track/{order.tracking_code}"
    }

# ==================== LOCATION TRACKING (Adaptive Polling) ====================

class LocationUpdate(BaseModel):
    lat: float
    lng: float
    speed: Optional[float] = None  # km/h
    heading: Optional[float] = None  # degrees

class TrackingPhase:
    ARRIVING = "arriving"      # < 1km - poll every 90s
    CLOSE = "close"            # ≤ 10km - poll every 900s (15 min)
    MEDIUM = "medium"          # ≤ 100km - poll every 9000s (2.5 hrs)
    FAR = "far"                # ≤ 500km - poll every 120000s (33 hrs)
    VERY_FAR = "very_far"      # > 500km - poll every 1200000s (333 hrs)

def calculate_distance(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate distance between two points in km using Haversine formula"""
    from math import radians, cos, sin, asin, sqrt
    
    lat1, lng1, lat2, lng2 = map(radians, [lat1, lng1, lat2, lng2])
    dlat = lat2 - lat1
    dlng = lng2 - lng1
    
    a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlng/2)**2
    c = 2 * asin(sqrt(a))
    km = 6371 * c  # Earth's radius in km
    return km

def get_tracking_phase(distance_km: float) -> tuple:
    """Returns (phase, poll_interval_seconds)"""
    if distance_km < 1:
        return TrackingPhase.ARRIVING, 90          # < 1km: 90 sec
    elif distance_km <= 10:
        return TrackingPhase.CLOSE, 900            # ≤ 10km: 900 sec (15 min)
    elif distance_km <= 100:
        return TrackingPhase.MEDIUM, 9000          # ≤ 100km: 9000 sec (2.5 hrs)
    elif distance_km <= 500:
        return TrackingPhase.FAR, 120000           # ≤ 500km: 120000 sec (33 hrs)
    else:
        return TrackingPhase.VERY_FAR, 1200000     # > 500km: 1200000 sec (333 hrs)

@api_router.put("/orders/{order_id}/location")
async def update_order_location(
    order_id: str, 
    location: LocationUpdate, 
    user: dict = Depends(get_current_user)
):
    """Update current location for an order (called by driver/asset owner)"""
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Verify user owns the assigned asset
    if order.get("assigned_assets"):
        asset = await db.assets.find_one(
            {"id": {"$in": order["assigned_assets"]}, "owner_id": user["id"]},
            {"_id": 0}
        )
        if not asset:
            raise HTTPException(status_code=403, detail="Not authorized to update this order")
    
    # Calculate distance to destination
    destination = order.get("delivery_location") or order.get("pickup_location")
    distance_km = calculate_distance(
        location.lat, location.lng,
        destination["lat"], destination["lng"]
    )
    
    phase, poll_interval = get_tracking_phase(distance_km)
    
    # Calculate ETA based on speed
    eta_minutes = None
    if location.speed and location.speed > 0:
        eta_minutes = int((distance_km / location.speed) * 60)
    
    # Store location update
    location_record = {
        "order_id": order_id,
        "lat": location.lat,
        "lng": location.lng,
        "speed": location.speed,
        "heading": location.heading,
        "distance_to_destination": round(distance_km, 2),
        "phase": phase,
        "eta_minutes": eta_minutes,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
    
    # Update or insert location record
    await db.order_locations.update_one(
        {"order_id": order_id},
        {"$set": location_record},
        upsert=True
    )
    
    # Update order status if arriving
    if phase == TrackingPhase.ARRIVING and order["status"] == "in_transit":
        # Could trigger notification here
        pass
    
    return {
        "success": True,
        "distance_km": round(distance_km, 2),
        "phase": phase,
        "poll_interval": poll_interval,
        "eta_minutes": eta_minutes
    }

@api_router.get("/orders/{order_id}/tracking")
async def get_order_tracking(order_id: str):
    """Get current tracking info with adaptive polling interval"""
    order = await db.orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    # Get latest location
    location = await db.order_locations.find_one({"order_id": order_id}, {"_id": 0})
    
    if location:
        phase, poll_interval = get_tracking_phase(location.get("distance_to_destination", 999))
    else:
        phase, poll_interval = TrackingPhase.FAR, 30
    
    # Get assigned asset info
    asset_info = None
    if order.get("assigned_assets"):
        asset = await db.assets.find_one(
            {"id": order["assigned_assets"][0]},
            {"_id": 0, "name": 1, "asset_type": 1, "owner_id": 1}
        )
        if asset:
            owner = await db.users.find_one({"id": asset["owner_id"]}, {"_id": 0, "full_name": 1, "phone": 1})
            asset_info = {
                "name": asset["name"],
                "type": asset["asset_type"],
                "driver_name": owner.get("full_name") if owner else None,
                "driver_phone": owner.get("phone") if owner else None
            }
    
    return {
        "order_id": order_id,
        "tracking_code": order["tracking_code"],
        "status": order["status"],
        "order_type": order["order_type"],
        "pickup": order["pickup_location"],
        "delivery": order.get("delivery_location"),
        "current_location": {
            "lat": location["lat"],
            "lng": location["lng"],
            "speed": location.get("speed"),
            "heading": location.get("heading"),
            "updated_at": location.get("timestamp")
        } if location else None,
        "distance_km": location.get("distance_to_destination") if location else None,
        "eta_minutes": location.get("eta_minutes") if location else None,
        "phase": phase,
        "poll_interval": poll_interval,  # Frontend uses this for adaptive polling
        "asset": asset_info
    }

@api_router.get("/orders/track/{tracking_code}/live")
async def get_live_tracking(tracking_code: str):
    """Public endpoint for tracking with adaptive polling"""
    order = await db.orders.find_one({"tracking_code": tracking_code}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    
    location = await db.order_locations.find_one({"order_id": order["id"]}, {"_id": 0})
    
    if location:
        phase, poll_interval = get_tracking_phase(location.get("distance_to_destination", 999))
    else:
        phase, poll_interval = TrackingPhase.FAR, 30
    
    return {
        "tracking_code": tracking_code,
        "status": order["status"],
        "order_type": order["order_type"],
        "pickup_city": order["pickup_location"]["city"],
        "delivery_city": order.get("delivery_location", {}).get("city"),
        "current_location": {
            "lat": location["lat"],
            "lng": location["lng"],
            "updated_at": location.get("timestamp")
        } if location else None,
        "distance_km": location.get("distance_to_destination") if location else None,
        "eta_minutes": location.get("eta_minutes") if location else None,
        "phase": phase,
        "poll_interval": poll_interval,
        "phase_description": {
            "arriving": "Driver is almost there (<1km away)",
            "close": "Driver is getting close (within 10km)",
            "medium": "Driver is on the way (within 100km)",
            "far": "Driver is in transit (within 500km)",
            "very_far": "Long haul delivery (>500km away)"
        }.get(phase, "Waiting for updates")
    }

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ==================== PAYMENT MODELS ====================

class PaymentInitialize(BaseModel):
    amount: float  # In Naira
    email: str
    callback_url: str
    order_id: Optional[str] = None
    metadata: Optional[dict] = None

class PaymentResponse(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    order_id: Optional[str]
    reference: str
    amount: float
    status: str  # pending, success, failed
    payment_type: str  # delivery, storage, subscription
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

# ==================== PAYMENT ENDPOINTS ====================

@api_router.post("/payments/initialize")
async def initialize_payment(data: PaymentInitialize, user: dict = Depends(get_current_user)):
    """Initialize a Paystack payment"""
    if not PAYSTACK_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Payment not configured. Please add PAYSTACK_SECRET_KEY to environment.")
    
    amount_kobo = int(data.amount * 100)  # Convert Naira to Kobo
    reference = f"stq_{uuid.uuid4().hex[:16]}"
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.paystack.co/transaction/initialize",
            headers={
                "Authorization": f"Bearer {PAYSTACK_SECRET_KEY}",
                "Content-Type": "application/json"
            },
            json={
                "email": data.email,
                "amount": amount_kobo,
                "reference": reference,
                "callback_url": data.callback_url,
                "metadata": {
                    "user_id": user["id"],
                    "order_id": data.order_id,
                    **(data.metadata or {})
                }
            }
        )
        result = response.json()
    
    if result.get("status"):
        # Store payment record
        payment_record = {
            "id": str(uuid.uuid4()),
            "user_id": user["id"],
            "order_id": data.order_id,
            "reference": reference,
            "amount": data.amount,
            "status": "pending",
            "payment_type": "order",
            "created_at": datetime.now(timezone.utc).isoformat()
        }
        await db.payments.insert_one(payment_record)
        
        return {
            "authorization_url": result["data"]["authorization_url"],
            "reference": result["data"]["reference"],
            "access_code": result["data"]["access_code"]
        }
    
    raise HTTPException(status_code=400, detail=result.get("message", "Payment initialization failed"))

@api_router.get("/payments/verify/{reference}")
async def verify_payment(reference: str, user: dict = Depends(get_current_user)):
    """Verify a Paystack payment"""
    if not PAYSTACK_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Payment not configured")
    
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
        )
        result = response.json()
    
    if result.get("status") and result["data"]["status"] == "success":
        # Update payment record
        await db.payments.update_one(
            {"reference": reference},
            {"$set": {"status": "success", "verified_at": datetime.now(timezone.utc).isoformat()}}
        )
        
        # Update order status if applicable
        payment = await db.payments.find_one({"reference": reference}, {"_id": 0})
        if payment and payment.get("order_id"):
            await db.orders.update_one(
                {"id": payment["order_id"]},
                {"$set": {"status": "matched", "paid": True}}
            )
        
        return {
            "status": "success",
            "amount": result["data"]["amount"] / 100,  # Convert back to Naira
            "reference": reference,
            "paid_at": result["data"]["paid_at"]
        }
    
    # Update payment as failed
    await db.payments.update_one(
        {"reference": reference},
        {"$set": {"status": "failed"}}
    )
    
    return {"status": "failed", "message": "Payment verification failed"}

@api_router.post("/payments/webhook")
async def paystack_webhook(request: Request):
    """Handle Paystack webhook events"""
    if not PAYSTACK_SECRET_KEY:
        raise HTTPException(status_code=500, detail="Payment not configured")
    
    signature = request.headers.get("x-paystack-signature")
    body = await request.body()
    
    # Verify signature
    computed_signature = hmac.new(
        PAYSTACK_SECRET_KEY.encode('utf-8'),
        body,
        hashlib.sha512
    ).hexdigest()
    
    if not hmac.compare_digest(computed_signature, signature or ""):
        raise HTTPException(status_code=401, detail="Invalid signature")
    
    event = await request.json()
    
    if event.get("event") == "charge.success":
        reference = event["data"]["reference"]
        
        # Update payment record
        await db.payments.update_one(
            {"reference": reference},
            {"$set": {"status": "success", "webhook_verified": True}}
        )
        
        # Update order status
        payment = await db.payments.find_one({"reference": reference}, {"_id": 0})
        if payment and payment.get("order_id"):
            await db.orders.update_one(
                {"id": payment["order_id"]},
                {"$set": {"status": "matched", "paid": True}}
            )
        
        logger.info(f"Payment successful for reference: {reference}")
    
    return {"status": "ok"}

@api_router.get("/payments/history")
async def get_payment_history(user: dict = Depends(get_current_user)):
    """Get user's payment history"""
    payments = await db.payments.find(
        {"user_id": user["id"]},
        {"_id": 0}
    ).sort("created_at", -1).to_list(100)
    
    return {"payments": payments}

@api_router.get("/payments/config")
async def get_payment_config():
    """Get Paystack public key for frontend"""
    return {
        "public_key": PAYSTACK_PUBLIC_KEY,
        "currency": "NGN"
    }

# ==================== PUSH NOTIFICATIONS ====================

class PushSubscription(BaseModel):
    subscription: dict

class PushUnsubscribe(BaseModel):
    endpoint: str

class PushNotificationSend(BaseModel):
    user_ids: Optional[List[str]] = None  # None = all users
    title: str
    body: str
    url: Optional[str] = None
    tag: Optional[str] = None

@api_router.get("/push/config")
async def get_push_config():
    """Get VAPID public key for push subscription"""
    return {
        "vapid_public_key": VAPID_PUBLIC_KEY,
        "enabled": bool(VAPID_PUBLIC_KEY and VAPID_PRIVATE_KEY)
    }

@api_router.post("/push/subscribe")
async def subscribe_push(data: PushSubscription, user: dict = Depends(get_current_user)):
    """Subscribe to push notifications"""
    if not VAPID_PUBLIC_KEY or not VAPID_PRIVATE_KEY:
        raise HTTPException(status_code=500, detail="Push notifications not configured")
    
    subscription_record = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "endpoint": data.subscription.get("endpoint"),
        "keys": data.subscription.get("keys"),
        "subscription": data.subscription,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    # Upsert - update if endpoint exists, otherwise insert
    await db.push_subscriptions.update_one(
        {"endpoint": data.subscription.get("endpoint")},
        {"$set": subscription_record},
        upsert=True
    )
    
    return {"success": True, "message": "Subscribed to push notifications"}

@api_router.post("/push/unsubscribe")
async def unsubscribe_push(data: PushUnsubscribe, user: dict = Depends(get_current_user)):
    """Unsubscribe from push notifications"""
    await db.push_subscriptions.delete_one({
        "endpoint": data.endpoint,
        "user_id": user["id"]
    })
    return {"success": True, "message": "Unsubscribed from push notifications"}

class MobileDeviceRegister(BaseModel):
    token: str
    platform: str  # 'ios' or 'android'

@api_router.post("/push/register-device")
async def register_mobile_device(data: MobileDeviceRegister, user: dict = Depends(get_current_user)):
    """Register a mobile device for Expo push notifications"""
    device_record = {
        "id": str(uuid.uuid4()),
        "user_id": user["id"],
        "token": data.token,
        "platform": data.platform,
        "created_at": datetime.now(timezone.utc).isoformat()
    }
    
    # Upsert - update if token exists, otherwise insert
    await db.mobile_devices.update_one(
        {"token": data.token},
        {"$set": device_record},
        upsert=True
    )
    
    return {"success": True, "message": "Device registered for push notifications"}

@api_router.post("/push/send")
async def send_push_notification(data: PushNotificationSend, user: dict = Depends(get_current_user)):
    """Send push notification to users (admin only for now)"""
    if not VAPID_PUBLIC_KEY or not VAPID_PRIVATE_KEY:
        raise HTTPException(status_code=500, detail="Push notifications not configured")
    
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        raise HTTPException(status_code=500, detail="pywebpush not installed")
    
    # Get subscriptions
    query = {}
    if data.user_ids:
        query["user_id"] = {"$in": data.user_ids}
    
    subscriptions = await db.push_subscriptions.find(query, {"_id": 0}).to_list(1000)
    
    if not subscriptions:
        return {"success": False, "message": "No subscriptions found", "sent": 0}
    
    payload = json.dumps({
        "title": data.title,
        "body": data.body,
        "icon": "/logo192.png",
        "badge": "/logo192.png",
        "tag": data.tag or "strapq-notification",
        "data": {"url": data.url or "/"}
    })
    
    sent_count = 0
    failed_count = 0
    
    for sub in subscriptions:
        try:
            webpush(
                subscription_info=sub["subscription"],
                data=payload,
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims={"sub": VAPID_SUBJECT}
            )
            sent_count += 1
        except WebPushException as e:
            logger.error(f"Push failed for {sub['endpoint']}: {e}")
            failed_count += 1
            # Remove invalid subscriptions
            if e.response and e.response.status_code in [404, 410]:
                await db.push_subscriptions.delete_one({"endpoint": sub["endpoint"]})
        except Exception as e:
            logger.error(f"Push error: {e}")
            failed_count += 1
    
    return {"success": True, "sent": sent_count, "failed": failed_count}

# Helper function to send notification to specific user
async def notify_user(user_id: str, title: str, body: str, url: str = "/"):
    """Internal function to send push notification to a user"""
    if not VAPID_PUBLIC_KEY or not VAPID_PRIVATE_KEY:
        return False
    
    try:
        from pywebpush import webpush, WebPushException
    except ImportError:
        return False
    
    subscriptions = await db.push_subscriptions.find(
        {"user_id": user_id}, {"_id": 0}
    ).to_list(10)
    
    if not subscriptions:
        return False
    
    payload = json.dumps({
        "title": title,
        "body": body,
        "icon": "/logo192.png",
        "data": {"url": url}
    })
    
    for sub in subscriptions:
        try:
            webpush(
                subscription_info=sub["subscription"],
                data=payload,
                vapid_private_key=VAPID_PRIVATE_KEY,
                vapid_claims={"sub": VAPID_SUBJECT}
            )
        except Exception as e:
            logger.error(f"Failed to notify user {user_id}: {e}")
    
    return True

# Include the router at the end after all endpoints are defined
app.include_router(api_router)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
