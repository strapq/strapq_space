# /app/backend/services/vehicle_public.py
# The vehicle details strapQ shows publicly about a driver (offers, live tracking, My Drivers,
# return trips, the recipient tracker): type, make/model, COLOUR, PLATE, fuel / power source,
# seats (buses) and body (trucks: open / closed). Senders and recipients use them to recognise
# the vehicle and to judge if it suits the goods.
#
# Works with ORM entities or column rows (missing attributes read as None). Asset values win over
# the driver's profile when both exist (fleet vehicles).

from __future__ import annotations

from services.vehicle_class import BODY_TYPES, FUEL_LABELS, VEHICLE_LABELS


def _g(obj, name):
    return getattr(obj, name, None) if obj is not None else None


def public_vehicle(driver=None, asset=None) -> dict:
    vtype = _g(asset, "asset_type") or _g(driver, "vehicle_type")
    make = _g(asset, "vehicle_make") or _g(driver, "vehicle_make")
    model = _g(asset, "vehicle_model") or _g(driver, "vehicle_model_name")
    color = _g(asset, "color") or _g(driver, "vehicle_color")
    plate = _g(asset, "registration_number") or _g(driver, "vehicle_plate")
    fuel = _g(asset, "fuel_type") or _g(driver, "vehicle_fuel_type")
    seats = _g(asset, "seat_count") or _g(driver, "vehicle_seats")
    body = _g(asset, "body_type") or _g(driver, "vehicle_body_type")
    wheels = _g(asset, "wheeler_type") or _g(driver, "vehicle_wheels")

    label = VEHICLE_LABELS.get(vtype, (vtype or "").replace("_", " ").title() or None)
    body_label = {"open": "Open body", "closed": "Closed body"}.get(body) if body in BODY_TYPES else None
    fuel_label = FUEL_LABELS.get(fuel) if fuel else None
    name = " ".join(p for p in (color, make, model) if p) or None
    summary = " · ".join(p for p in (
        name or label,
        label if name else None,
        body_label if vtype == "truck" else None,
        f"{seats} seats" if seats and vtype == "bus" else None,
        fuel_label if fuel and fuel != "none" else None,
    ) if p) or None
    return {
        "type": vtype, "label": label, "make": make, "model": model, "color": color, "plate": plate,
        "fuel_type": fuel, "fuel_label": fuel_label, "seats": seats, "body_type": body, "body_label": body_label,
        "wheels": wheels, "summary": summary,
    }
