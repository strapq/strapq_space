# /app/backend/schemas_v1/shipments.py
# Request/response schemas for /v1/shipments endpoints.

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from schemas_v1.common import LocationInput, LocationOutput, ShipmentItem


class CreateShipmentRequest(BaseModel):
    """Create a new shipment through the strapQ infrastructure."""
    type: str = Field("delivery", description="delivery | storage | bundled")
    pickup: LocationInput
    delivery: Optional[LocationInput] = None
    items: List[ShipmentItem] = []
    urgency: str = Field("instant", description="instant | scheduled | flexible")
    preferred_date: Optional[str] = None
    vehicle_preference: Optional[str] = None
    routing: str = Field("cheapest_first", description="cheapest_first | fastest | preferred_partner")
    preferred_partner_id: Optional[str] = None
    notes: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

    # Storage-specific fields
    storage_duration_days: Optional[int] = None
    slots_needed: Optional[int] = None
    storage_category: Optional[str] = None
    perishable_type: Optional[str] = None
