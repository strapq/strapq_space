# /app/backend/services/coverage.py
# Where a logistics company delivers, and what its static rate card charges.
#
# Coverage is state-first: a carrier ticks the states it serves
# (LogisticsPartner.coverage_states). Specific city routes
# (coverage_zones: [{origin_cities, destination_cities}]) are optional extras —
# a matching route always counts, even across states the carrier didn't tick.
#
# Every quote/route/order path uses `coverage_check` + `static_price` so the
# wizard, the e-commerce API and /v1 agree on who can take a job and for how much.

from typing import Iterable, Optional

NIGERIAN_STATES = [
    "Abia", "Adamawa", "Akwa Ibom", "Anambra", "Bauchi", "Bayelsa", "Benue", "Borno",
    "Cross River", "Delta", "Ebonyi", "Edo", "Ekiti", "Enugu", "FCT", "Gombe", "Imo",
    "Jigawa", "Kaduna", "Kano", "Katsina", "Kebbi", "Kogi", "Kwara", "Lagos", "Nasarawa",
    "Niger", "Ogun", "Ondo", "Osun", "Oyo", "Plateau", "Rivers", "Sokoto", "Taraba",
    "Yobe", "Zamfara",
]
_STATE_BY_KEY = {s.lower(): s for s in NIGERIAN_STATES}
_STATE_ALIASES = {
    "abuja": "FCT", "fct abuja": "FCT", "abuja fct": "FCT",
    "federal capital territory": "FCT", "nassarawa": "Nasarawa", "akwa-ibom": "Akwa Ibom",
    "cross-river": "Cross River",
}

# Common cities/areas → state, for requests that only send a city
CITY_STATE = {
    **{c: "Lagos" for c in (
        "lagos", "ikeja", "lekki", "victoria island", "vi", "ikoyi", "surulere", "yaba", "agege",
        "ajah", "apapa", "festac", "ikorodu", "epe", "badagry", "oshodi", "maryland", "gbagada",
        "magodo", "ogba", "isolo", "mushin", "alimosho", "ojo", "ilupeju", "lagos island")},
    **{c: "FCT" for c in (
        "abuja", "wuse", "garki", "maitama", "asokoro", "gwarinpa", "kubwa", "jabi", "utako",
        "lugbe", "nyanya", "karu", "bwari", "gwagwalada")},
    "port harcourt": "Rivers", "kano": "Kano", "ibadan": "Oyo", "ogbomosho": "Oyo", "oyo": "Oyo",
    "kaduna": "Kaduna", "zaria": "Kaduna", "benin city": "Edo", "benin": "Edo", "enugu": "Enugu",
    "nsukka": "Enugu", "onitsha": "Anambra", "awka": "Anambra", "nnewi": "Anambra",
    "warri": "Delta", "asaba": "Delta", "calabar": "Cross River", "owerri": "Imo", "uyo": "Akwa Ibom",
    "jos": "Plateau", "ilorin": "Kwara", "abeokuta": "Ogun", "sango ota": "Ogun", "ota": "Ogun",
    "ijebu ode": "Ogun", "sagamu": "Ogun", "aba": "Abia", "umuahia": "Abia", "akure": "Ondo",
    "osogbo": "Osun", "ile-ife": "Osun", "ife": "Osun", "ado ekiti": "Ekiti", "lokoja": "Kogi",
    "makurdi": "Benue", "minna": "Niger", "sokoto": "Sokoto", "maiduguri": "Borno",
    "yola": "Adamawa", "bauchi": "Bauchi", "gombe": "Gombe", "katsina": "Katsina",
    "lafia": "Nasarawa", "yenagoa": "Bayelsa", "abakaliki": "Ebonyi", "jalingo": "Taraba",
    "damaturu": "Yobe", "gusau": "Zamfara", "birnin kebbi": "Kebbi", "dutse": "Jigawa",
}

INTRASTATE_KEY = "_intrastate"   # static rate when pickup and drop-off share a state
INTERSTATE_KEY = "_interstate"   # static rate across states
DEFAULT_STATIC_PRICE = 2000.0


def normalize_state(value: Optional[str]) -> Optional[str]:
    """'lagos state' / 'Abuja' / 'FCT' → canonical state name, else None."""
    if not value:
        return None
    key = " ".join(str(value).strip().lower().replace("_", " ").split())
    if key.endswith(" state"):
        key = key[: -len(" state")].strip()
    return _STATE_BY_KEY.get(key) or _STATE_ALIASES.get(key)


def resolve_state(state: Optional[str], city: Optional[str] = None) -> Optional[str]:
    """Best-effort state for a location: explicit state first, then the city."""
    s = normalize_state(state)
    if s:
        return s
    if city:
        key = " ".join(str(city).strip().lower().split())
        return CITY_STATE.get(key) or normalize_state(city)
    return None


def normalize_states(values: Iterable[str]) -> list[str]:
    """Validate + canonicalise a list of states (raises ValueError on unknown names)."""
    out, bad = [], []
    for v in values or []:
        s = normalize_state(v)
        if s is None:
            bad.append(v)
        elif s not in out:
            out.append(s)
    if bad:
        raise ValueError(f"Unknown state(s): {', '.join(map(str, bad))}")
    return sorted(out)


def _lower(items) -> set:
    return {str(i).strip().lower() for i in (items or []) if i}


def route_matches(zones, pickup_city: Optional[str], delivery_city: Optional[str]) -> bool:
    """True if a specific city route covers pickup → delivery (case-insensitive)."""
    if not pickup_city or not delivery_city:
        return False
    p, d = pickup_city.strip().lower(), delivery_city.strip().lower()
    for z in zones or []:
        origins = _lower(z.get("origin_cities") or z.get("origin"))
        dests = _lower(z.get("destination_cities") or z.get("destination"))
        if p in origins and d in dests:
            return True
    return False


def coverage_check(
    partner,
    *,
    pickup_city: Optional[str] = None,
    pickup_state: Optional[str] = None,
    delivery_city: Optional[str] = None,
    delivery_state: Optional[str] = None,
    strict: bool = True,
) -> tuple[bool, Optional[str]]:
    """
    Can `partner` take a job from pickup to delivery? Returns (ok, reason_if_not).

    strict=True  (routing/quotes): an unknown state counts as not covered.
    strict=False (merchant explicitly picked this carrier): only reject when a
                 known state is outside coverage.
    """
    if route_matches(partner.coverage_zones, pickup_city, delivery_city):
        return True, None

    states = set(partner.coverage_states or [])
    if not states:
        if strict or partner.coverage_zones:
            return False, f"{partner.business_name} doesn't cover this route"
        return True, None

    ps = resolve_state(pickup_state, pickup_city)
    ds = resolve_state(delivery_state, delivery_city)
    if strict and (ps is None or ds is None):
        return False, "Pickup and delivery state are needed to check coverage"
    missing = [s for s in dict.fromkeys((ps, ds)) if s and s not in states]
    if missing:
        return False, f"{partner.business_name} doesn't deliver in {' or '.join(missing)}"
    return True, None


def static_price(
    partner,
    *,
    pickup_city: Optional[str] = None,
    pickup_state: Optional[str] = None,
    delivery_city: Optional[str] = None,
    delivery_state: Optional[str] = None,
    default: float = DEFAULT_STATIC_PRICE,
) -> float:
    """
    Static rate card lookup, most specific first:
    city route ("Ikeja->Lekki") → state pair ("Lagos->Oyo") →
    _intrastate / _interstate → default.
    """
    rates = {str(k).strip().lower(): v for k, v in (partner.static_rates or {}).items()}

    def get(key):
        v = rates.get(key.lower())
        return float(v) if v not in (None, "") and float(v) > 0 else None

    if pickup_city and delivery_city:
        v = get(f"{pickup_city.strip()}->{delivery_city.strip()}")
        if v:
            return v
    ps = resolve_state(pickup_state, pickup_city)
    ds = resolve_state(delivery_state, delivery_city)
    if ps and ds:
        v = get(f"{ps}->{ds}") or get(INTRASTATE_KEY if ps == ds else INTERSTATE_KEY)
        if v:
            return v
    return float(default)
