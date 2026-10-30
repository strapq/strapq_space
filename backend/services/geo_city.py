# /app/backend/services/geo_city.py
# City resolution for city-scoped driver matching.
#
# Drivers and order pickups are both reverse-geocoded with the SAME provider
# (Nominatim / OpenStreetMap), so "which city is this point in?" gets the same
# answer on both sides even when users type city names inconsistently.

import re
import time
import logging
from typing import Optional

import httpx

logger = logging.getLogger("strapq")

NOMINATIM_REVERSE_URL = "https://nominatim.openstreetmap.org/reverse"
NOMINATIM_HEADERS = {
    "User-Agent": "strapQ/1.0 (logistics@strapq.com)",
    "Accept-Language": "en",
}

# Cache on a ~1.1 km grid. Nominatim's usage policy is max 1 req/s, so caching
# is what keeps "Go Available" taps and dispatch refills cheap.
_CACHE: dict[tuple[float, float], tuple[float, Optional[dict]]] = {}
_CACHE_TTL_SECONDS = 6 * 60 * 60
_CACHE_MAX = 5000

# Address components to try, most specific "city-like" first.
_CITY_FIELDS = ("city", "town", "municipality", "village", "county", "state_district")

_NOISE = re.compile(
    r"\b(city|metropolis|metropolitan|municipal|municipality|local government area|lga|state|"
    r"federal capital territory)\b"
)


def normalize_city(name: Optional[str]) -> Optional[str]:
    """
    Normalise a city name for equality matching:
    "Lagos ", "LAGOS", "Lagos City" -> "lagos"; "Port-Harcourt" -> "portharcourt".
    """
    if not name:
        return None
    s = _NOISE.sub(" ", name.lower())
    s = re.sub(r"[^a-z0-9]", "", s)
    return s or None


def _pick_city(address: dict) -> Optional[str]:
    for field in _CITY_FIELDS:
        value = address.get(field)
        if value:
            return value
    return None


async def reverse_geocode_city(lat: float, lng: float) -> Optional[dict]:
    """
    Resolve a GPS point to its city.
    Returns {"city": "Ikeja", "key": "ikeja", "state": "Lagos State"} or None.
    """
    if lat is None or lng is None:
        return None

    grid = (round(lat, 2), round(lng, 2))
    cached = _CACHE.get(grid)
    if cached and (time.monotonic() - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    result: Optional[dict] = None
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                NOMINATIM_REVERSE_URL,
                params={
                    "lat": lat,
                    "lon": lng,
                    "format": "jsonv2",
                    "zoom": 10,            # city-level
                    "addressdetails": 1,
                },
                headers=NOMINATIM_HEADERS,
            )
            if resp.status_code == 200:
                address = (resp.json() or {}).get("address") or {}
                city = _pick_city(address)
                if city:
                    result = {
                        "city": city,
                        "key": normalize_city(city),
                        "state": address.get("state"),
                    }
    except Exception as e:  # network errors must never block going online
        logger.warning(f"Reverse geocode failed for ({lat}, {lng}): {e}")
        return None  # don't cache transient failures

    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.clear()
    _CACHE[grid] = (time.monotonic(), result)
    return result


async def match_city_keys(
    lat: Optional[float],
    lng: Optional[float],
    typed_city: Optional[str] = None,
) -> tuple[set[str], Optional[str]]:
    """
    City keys a driver's current_city_key must match for an order pickup.
    Combines the geocoded city of the pickup point with whatever the merchant
    typed, so either one matching is enough.

    Returns (keys, display_city).
    """
    keys: set[str] = set()
    display: Optional[str] = None

    geo = await reverse_geocode_city(lat, lng) if lat is not None and lng is not None else None
    if geo and geo.get("key"):
        keys.add(geo["key"])
        display = geo["city"]

    typed_key = normalize_city(typed_city)
    if typed_key:
        keys.add(typed_key)
        display = display or typed_city.strip()

    return keys, display
