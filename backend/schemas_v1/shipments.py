# /app/backend/schemas_v1/shipments.py
# Request/response schemas for /v1/shipments and /v1/stores endpoints.
#
# One model for every kind of merchant:
#   single vendor    send `pickup` (or a default `store_id`) on each shipment
#   multi-vendor     register each vendor as a Store (PUT /v1/stores/by-external/{id}),
#   (Jumia / Konga)  then send `store_external_id` per shipment, or POST /v1/shipments/batch
#                    with one entry per vendor for a mixed cart.

from pydantic import BaseModel, Field, EmailStr, model_validator
from typing import Optional, List, Dict, Any
from schemas_v1.common import LocationInput, LocationOutput, ShipmentItem


class PickupInput(LocationInput):
    """Pickup point. City is optional when a store supplies the pickup."""
    city: Optional[str] = None


class Recipient(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=30)
    email: Optional[EmailStr] = None


class CreateShipmentRequest(BaseModel):
    """Create a new shipment through the strapQ infrastructure."""
    type: str = Field("delivery", description="delivery | storage | bundled")
    pickup: Optional[PickupInput] = Field(None, description="Pickup point. Omit when using store_id / store_external_id.")
    delivery: Optional[LocationInput] = None
    items: List[ShipmentItem] = []

    # Multi-vendor: which store / vendor ships this (pickup is taken from the store)
    store_id: Optional[str] = Field(None, description="strapQ store id")
    store_external_id: Optional[str] = Field(None, description="Your own vendor/store id (registered via /v1/stores)")
    external_order_id: Optional[str] = Field(None, max_length=100, description="Your order reference, e.g. JUM-12345")

    recipient: Optional[Recipient] = Field(None, description="Who receives the parcel (gets the delivery code)")
    urgency: str = Field("instant", description="instant | scheduled | flexible")
    preferred_date: Optional[str] = None

    # Vehicle requirements
    vehicle_type: Optional[str] = Field(None, description="e.g. motorcycle, tricycle (keke), car, van, truck")
    vehicle_types: Optional[List[str]] = Field(
        None, max_length=12,
        description='Any of these vehicles may take the job, e.g. ["motorcycle", "tricycle"]. Omit for any vehicle.')
    vehicle_preference: Optional[str] = Field(None, description="Deprecated alias of vehicle_type")
    vehicle_size: Optional[str] = Field(None, pattern="^(micro|mini|medium|large|x_large|xx_large)$")
    min_seats: Optional[int] = Field(None, ge=1, le=120)

    # Price & dispatch
    offered_price: Optional[float] = Field(None, ge=0, description="Delivery fee you offer drivers (min ₦500)")
    dispatch: bool = Field(True, description="Find drivers immediately and keep searching until one accepts")

    # Logistics-company routing (launch Phase 2)
    routing: str = Field("cheapest_first", description="cheapest_first | fastest | preferred_partner")
    preferred_partner_id: Optional[str] = None

    notes: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = Field(None, description="Pass-through; echoed in responses and webhooks")

    # Storage-specific fields (launch Phase 2)
    storage_duration_days: Optional[int] = None
    slots_needed: Optional[int] = None
    storage_category: Optional[str] = None
    perishable_type: Optional[str] = None

    @model_validator(mode="after")
    def _pickup_or_store(self):
        if not self.pickup and not (self.store_id or self.store_external_id):
            raise ValueError("Send `pickup`, or `store_id` / `store_external_id` to use a registered store's pickup")
        return self


class BatchShipmentPart(BaseModel):
    """One vendor's part of a multi-vendor order."""
    store_id: Optional[str] = None
    store_external_id: Optional[str] = None
    pickup: Optional[PickupInput] = None
    items: List[ShipmentItem] = []
    offered_price: Optional[float] = Field(None, ge=0)
    vehicle_type: Optional[str] = None
    vehicle_types: Optional[List[str]] = Field(None, max_length=12)
    notes: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    @model_validator(mode="after")
    def _pickup_or_store(self):
        if not self.pickup and not (self.store_id or self.store_external_id):
            raise ValueError("Each part needs `pickup` or `store_id` / `store_external_id`")
        return self


class CreateShipmentBatchRequest(BaseModel):
    """A customer order fulfilled by several vendors: one shipment per vendor, same drop-off."""
    external_order_id: Optional[str] = Field(None, max_length=100)
    delivery: LocationInput
    recipient: Optional[Recipient] = None
    urgency: str = "instant"
    dispatch: bool = True
    shipments: List[BatchShipmentPart] = Field(..., min_length=1, max_length=50)
    metadata: Optional[Dict[str, Any]] = None


class StoreInput(BaseModel):
    """A pickup location / marketplace vendor."""
    name: str = Field(..., min_length=1, max_length=200)
    external_id: Optional[str] = Field(None, max_length=100, description="Your own vendor/store id")
    contact_name: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=30)
    email: Optional[EmailStr] = None
    address: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=100)
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lng: Optional[float] = Field(None, ge=-180, le=180)
    is_default: bool = False


class StoreUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    contact_name: Optional[str] = Field(None, max_length=200)
    phone: Optional[str] = Field(None, max_length=30)
    email: Optional[EmailStr] = None
    address: Optional[str] = Field(None, max_length=500)
    city: Optional[str] = Field(None, max_length=100)
    state: Optional[str] = Field(None, max_length=100)
    lat: Optional[float] = Field(None, ge=-90, le=90)
    lng: Optional[float] = Field(None, ge=-180, le=180)
    is_default: Optional[bool] = None
    status: Optional[str] = Field(None, pattern="^(active|inactive)$")
