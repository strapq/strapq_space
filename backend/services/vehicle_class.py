# /app/backend/services/vehicle_class.py
# strapQ vehicle size classification — one scale for every vehicle type.
#
#   micro    : 2–3 wheels        mopeds, motorbikes, scooters, tricycles (keke / tuk-tuk)
#   mini     : 4 wheels, short   microcars and city cars (Kei cars, Smart Fortwo)
#   medium   : 4 wheels, std.    sedans, crossovers, standard SUVs, minivans
#   large    : 4 wheels, heavy   full-size pickups, large SUVs, panel vans, mini-buses
#   x_large  : 6 wheels          dually pickups, box trucks, coaster buses
#   xx_large : 10–18+ wheels     semi-trailers, tankers, tippers, multi-axle haulers
#
# Picking a wheel count decides the class (4 wheels → mini / medium / large is
# chosen by the user). Picking a class limits the wheel counts on offer.

from __future__ import annotations

SIZE_CLASSES: dict[str, dict] = {
    "micro": {
        "label": "Micro", "wheels": [2, 3],
        "description": "Minimalist urban transport with a tiny footprint",
        "examples": "Mopeds, motorbikes, scooters, tricycles (keke)",
    },
    "mini": {
        "label": "Mini", "wheels": [4],
        "description": "Ultra-compact 4-wheelers for tight city spaces",
        "examples": "Microcars, city cars, Kei cars",
    },
    "medium": {
        "label": "Medium", "wheels": [4],
        "description": "The standard for personal transport on 2 axles",
        "examples": "Sedans, crossovers, standard SUVs, minivans",
    },
    "large": {
        "label": "Large", "wheels": [4],
        "description": "Maximum 4-wheel footprint, built for utility",
        "examples": "Full-size pickups, large SUVs, panel vans, mini-buses",
    },
    "x_large": {
        "label": "X-Large", "wheels": [6],
        "description": "6 tyres spread heavy payload across the chassis",
        "examples": "Dually pickups, box trucks, coaster buses",
    },
    "xx_large": {
        "label": "XX-Large", "wheels": [10, 12, 14, 18, 22],
        "description": "Industrial sizing for massive tonnage",
        "examples": "Semi-trailers, tankers, tippers, multi-axle haulers",
    },
}

SIZE_ORDER = list(SIZE_CLASSES.keys())
WHEEL_OPTIONS = sorted({w for c in SIZE_CLASSES.values() for w in c["wheels"]})
FOUR_WHEEL_CLASSES = ("mini", "medium", "large")


def is_four_wheeler_or_more(vehicle_type: str | None = None, wheels: int | None = None,
                            size_class: str | None = None) -> bool:
    """True for 4-wheelers and above (cars, minivans, vans, buses, trucks, tankers).
    2/3-wheelers (bicycle, bike, motorcycle, tricycle) and drones are excluded."""
    if wheels:
        return int(wheels) >= 4
    if size_class:
        return size_class in ("mini", "medium", "large", "x_large", "xx_large")
    default_wheels = TYPE_DEFAULTS.get((vehicle_type or "").lower().strip(), (None, None))[1]
    return bool(default_wheels and default_wheels >= 4)

# Vehicle types that carry passengers / must declare seats
SEATED_TYPES = {"bus"}

# Default class + wheels suggested when a vehicle type is picked
TYPE_DEFAULTS: dict[str, tuple[str | None, int | None]] = {
    "bicycle": ("micro", 2),
    "bike": ("micro", 2),
    "motorcycle": ("micro", 2),
    "tricycle": ("micro", 3),
    "car": ("medium", 4),
    "minivan": ("medium", 4),
    "van": ("large", 4),
    "bus": ("x_large", 6),
    "truck": ("x_large", 6),
    "reefer_truck": ("x_large", 6),
    "tanker": ("xx_large", 10),
    "drone": (None, None),   # no wheels — not size-classified
}

# Every vehicle type strapQ accepts (assets, driver vehicles, public API)
VEHICLE_TYPES = [
    "bicycle", "bike", "motorcycle", "tricycle", "car", "minivan", "van",
    "bus", "truck", "reefer_truck", "tanker", "drone",
]

# Human labels for clients (keke is the Nigerian name for a tricycle)
VEHICLE_LABELS: dict[str, str] = {
    "bicycle": "Bicycle",
    "bike": "Motorbike (Okada)",
    "motorcycle": "Motorbike (Okada)",
    "tricycle": "Tricycle (Keke)",
    "car": "Car",
    "minivan": "Minivan",
    "van": "Van",
    "bus": "Bus",
    "truck": "Truck",
    "reefer_truck": "Refrigerated truck",
    "tanker": "Tanker",
    "drone": "Drone",
}

# What powers the vehicle (asked at vehicle registration; bicycles are pedal-powered).
FUEL_TYPES: dict[str, str] = {
    "petrol": "Petrol",
    "diesel": "Diesel",
    "cng": "CNG (gas)",
    "electric": "Electric",
    "hybrid": "Hybrid (petrol + electric)",
    "other": "Other",
}
PEDAL_TYPES = {"bicycle"}          # no engine → fuel type "none"

# Truck body: senders need to know if goods ride in the open or in a closed box.
BODY_TYPES: dict[str, str] = {
    "open": "Open body (flatbed / tipper)",
    "closed": "Closed body (box / container)",
}
BODY_TYPE_VEHICLES = {"truck"}          # must choose open / closed
ALWAYS_CLOSED = {"reefer_truck", "van", "minivan", "bus"}   # implied closed, nothing to choose


def normalize_body_type(vehicle_type: str | None, body_type: str | None) -> str | None:
    """Trucks: 'open' | 'closed' (required). Reefers / vans / buses: 'closed'. Others: None."""
    vtype = (vehicle_type or "").lower().strip()
    body = (body_type or "").lower().strip()
    body = {"flatbed": "open", "tipper": "open", "open_body": "open", "box": "closed",
            "container": "closed", "closed_body": "closed", "covered": "closed"}.get(body, body)
    if vtype in BODY_TYPE_VEHICLES:
        if body not in BODY_TYPES:
            raise ValueError("Is your truck open (flatbed / tipper) or closed (box / container)?")
        return body
    if vtype in ALWAYS_CLOSED:
        return "closed"
    return None


def normalize_color(vehicle_type: str | None, color: str | None) -> str | None:
    """Vehicle colour is public (senders spot the vehicle by it) — required except for bicycles."""
    c = " ".join((color or "").split())[:50]
    if not c and (vehicle_type or "").lower().strip() not in PEDAL_TYPES:
        raise ValueError("Add your vehicle's colour (e.g. white, red, blue)")
    return c.title() if c else None
FUEL_LABELS = {**FUEL_TYPES, "none": "No engine (pedal)"}


def normalize_fuel_type(vehicle_type: str | None, fuel_type: str | None, *, required: bool = True) -> str | None:
    """Validate the fuel / power source for a vehicle. Bicycles are always 'none'.
    Raises ValueError with a user-facing message."""
    vtype = (vehicle_type or "").lower().strip()
    if vtype in PEDAL_TYPES:
        return "none"
    fuel = (fuel_type or "").lower().strip().replace(" ", "_")
    fuel = {"gas": "cng", "ev": "electric", "battery": "electric", "gasoline": "petrol", "pms": "petrol",
            "ago": "diesel"}.get(fuel, fuel)
    if not fuel:
        if required:
            raise ValueError("Choose what powers the vehicle: petrol, diesel, CNG, electric, hybrid or other")
        return None
    if fuel not in FUEL_TYPES:
        raise ValueError(f"Fuel type must be one of: {', '.join(FUEL_TYPES)}")
    return fuel


# Synonyms: a job asking for one may be served by the other.
_EQUIVALENT_GROUPS = [{"bike", "motorcycle"}]


def compatible_types(vehicle_type: str | None) -> list[str] | None:
    """Vehicle types that satisfy a request for `vehicle_type` (None = any)."""
    vtype = (vehicle_type or "").lower().strip()
    if not vtype:
        return None
    for group in _EQUIVALENT_GROUPS:
        if vtype in group:
            return sorted(group)
    return [vtype]


def compatible_types_for(vehicle_types) -> list[str] | None:
    """Union of compatible types for a multi-select request (None / empty = any vehicle).

    e.g. ["tricycle", "bike"] -> ["bike", "motorcycle", "tricycle"]
    """
    if isinstance(vehicle_types, str):
        vehicle_types = [vehicle_types]
    out: set[str] = set()
    for v in vehicle_types or []:
        out.update(compatible_types(v) or [])
    return sorted(out) or None


def order_vehicle_types(order) -> list[str] | None:
    """The vehicle types an order (or order payload) accepts — None means any vehicle."""
    types = getattr(order, "vehicle_types", None)
    if types:
        return list(types)
    single = getattr(order, "vehicle_type", None)
    return [single] if single else None


def size_label(size_class: str | None) -> str | None:
    return SIZE_CLASSES.get(size_class, {}).get("label") if size_class else None


def size_rank(size_class: str | None) -> int:
    """0-based position on the scale; -1 when unknown."""
    return SIZE_ORDER.index(size_class) if size_class in SIZE_CLASSES else -1


def class_for_wheels(wheels: int | None, preferred: str | None = None) -> str | None:
    """Wheel count → class. For 4 wheels the preferred class wins if it is a 4-wheel class."""
    if not wheels:
        return None
    if wheels == 4:
        return preferred if preferred in FOUR_WHEEL_CLASSES else "medium"
    if wheels <= 3:
        return "micro"
    if wheels <= 8:
        return "x_large"
    return "xx_large"


def normalize_vehicle_spec(
    vehicle_type: str | None,
    size_class: str | None = None,
    wheels: int | None = None,
    seats: int | None = None,
) -> dict:
    """
    Validate and complete a vehicle's size class / wheels / seats.
    Raises ValueError with a user-facing message on inconsistent input.
    Returns {"size_class", "wheels", "seats"}.
    """
    vtype = (vehicle_type or "").lower().strip()
    size_class = (size_class or "").lower().strip() or None

    if size_class and size_class not in SIZE_CLASSES:
        raise ValueError(f"Invalid vehicle size. Must be one of: {', '.join(SIZE_ORDER)}")

    if wheels is not None:
        if wheels < 2 or wheels > 30:
            raise ValueError("Wheel count must be between 2 and 30")
        derived = class_for_wheels(wheels, preferred=size_class)
        if size_class and size_class != derived:
            allowed = ", ".join(str(w) for w in SIZE_CLASSES[size_class]["wheels"])
            raise ValueError(
                f"A {SIZE_CLASSES[size_class]['label']} vehicle has {allowed} wheels, not {wheels}"
            )
        size_class = derived
    elif size_class:
        # Class only → assume the class's first wheel option (or the type default if it fits)
        default_wheels = TYPE_DEFAULTS.get(vtype, (None, None))[1]
        wheels = default_wheels if default_wheels in SIZE_CLASSES[size_class]["wheels"] \
            else SIZE_CLASSES[size_class]["wheels"][0]
    elif vtype in TYPE_DEFAULTS:
        size_class, wheels = TYPE_DEFAULTS[vtype]

    if seats is not None and (seats < 1 or seats > 120):
        raise ValueError("Seat count must be between 1 and 120")
    if vtype in SEATED_TYPES and not seats:
        raise ValueError("Number of seats is required for a bus")

    return {"size_class": size_class, "wheels": wheels, "seats": seats}


def meets_requirement(
    size_class: str | None,
    seats: int | None,
    min_size: str | None = None,
    min_seats: int | None = None,
) -> bool:
    """True when a vehicle is at least `min_size` and has at least `min_seats` seats."""
    if min_size and min_size in SIZE_CLASSES:
        if size_rank(size_class) < size_rank(min_size):
            return False
    if min_seats:
        if not seats or seats < min_seats:
            return False
    return True


def catalog() -> dict:
    """Serializable catalog for clients (GET /api/vehicle-classes)."""
    return {
        "size_classes": [{"id": k, **v} for k, v in SIZE_CLASSES.items()],
        "wheel_options": WHEEL_OPTIONS,
        "vehicle_types": VEHICLE_TYPES,
        "vehicle_labels": VEHICLE_LABELS,
        "type_defaults": {k: {"size_class": c, "wheels": w} for k, (c, w) in TYPE_DEFAULTS.items()},
        "seated_types": sorted(SEATED_TYPES),
        "fuel_types": [{"value": k, "label": v} for k, v in FUEL_TYPES.items()],
        "pedal_types": sorted(PEDAL_TYPES),
        "body_types": [{"value": k, "label": v} for k, v in BODY_TYPES.items()],
        "body_type_vehicles": sorted(BODY_TYPE_VEHICLES),
    }
