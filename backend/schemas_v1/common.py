# /app/backend/schemas_v1/common.py
# Shared Pydantic models for the /v1/ public API.

from pydantic import BaseModel, Field
from typing import Optional, List, Any


# ── Location ──

class LocationInput(BaseModel):
    """Location for pickup/delivery — at minimum city is required."""
    address: Optional[str] = None
    city: str
    state: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None


class LocationOutput(BaseModel):
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


# ── Pagination ──

class PaginationParams(BaseModel):
    """Query params for paginated list endpoints."""
    page: int = Field(1, ge=1, description="Page number (1-indexed)")
    per_page: int = Field(20, ge=1, le=100, description="Items per page (max 100)")


# ── Items ──

class ShipmentItem(BaseModel):
    name: str
    quantity: int = 1
    unit: str = "piece"
    weight_kg: Optional[float] = None
    requires_cold_chain: bool = False
    image_url: Optional[str] = Field(None, max_length=1000, pattern=r"^https?://\S+$",
                                     description="Optional public product photo URL (http/https)")
