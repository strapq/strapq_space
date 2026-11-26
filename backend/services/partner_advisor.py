"""
Partner advisor — rich carrier profiles + deterministic match scoring.

Works with no LLM configured. When AI is configured the router may ask it to
rewrite the rationale/tips, but ranking always comes from `score_partner`, so
results are explainable and stable.

Score (0-100):
  coverage   30  share of the merchant's corridors (or home state) the carrier serves
  priority   45  cost | speed | cold_chain | reliability — the merchant's stated priority leads
  trust      10  owner's trust tier
  verified    8  carrier verified by strapQ
  capacity    4  fleet size vs. monthly volume
  industry    3  cold-chain bonus for pharma/agriculture/food
Carriers that serve none of the corridors (or not the home state when no
corridors are given) are left out.
"""
from __future__ import annotations

from collections import Counter
from typing import Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Asset, LogisticsPartner, PartnerConnection
from services.coverage import coverage_check, static_price, resolve_state
from services.vehicle_class import VEHICLE_TYPES

PRIORITIES = ("cost", "speed", "cold_chain", "reliability")
TIER_POINTS = {"diamond": 10, "platinum": 9, "gold": 7, "silver": 6, "bronze": 5, "copper": 4, "newbie": 2}
COLD_TYPES = {"reefer_truck", "cold_storage"}
FAST_TYPES = {"motorcycle", "bike", "tricycle", "car", "van", "minivan"}
FREIGHT_TYPES = {"truck", "reefer_truck", "tanker"}
COLD_INDUSTRIES = {"pharma", "pharmaceuticals", "agriculture", "agro", "food", "fmcg"}
VOLUME_NEEDS = {"1-50/month": 1, "50-200/month": 3, "200-1000/month": 6, "1000+/month": 12}


def _corridor_ends(c: dict) -> tuple[Optional[str], Optional[str]]:
    a = (c.get("from") or c.get("origin") or "").strip() or None
    b = (c.get("to") or c.get("destination") or "").strip() or None
    return a, b


def _route_kwargs(a: Optional[str], b: Optional[str]) -> dict:
    # A corridor end may be a city ("Ikeja") or a state ("Oyo"); pass it as both.
    return dict(pickup_city=a, pickup_state=a, delivery_city=b, delivery_state=b)


async def build_profiles(db: AsyncSession, partners: list[LogisticsPartner], merchant_id: Optional[str] = None) -> list[dict]:
    """Partner cards: trust tier, verified, fleet breakdown, cold chain, speed tags, connection status."""
    if not partners:
        return []
    owner_ids = list({p.user_id for p in partners})
    owners = {u.id: u for u in (await db.execute(select(User).where(User.id.in_(owner_ids)))).scalars().all()}

    fleet: dict[str, Counter] = {oid: Counter() for oid in owner_ids}
    for owner_id, asset_type in (await db.execute(
            select(Asset.owner_id, Asset.asset_type).where(Asset.owner_id.in_(owner_ids)))).all():
        fleet[owner_id][str(asset_type).lower()] += 1
    for company_id, vtype in (await db.execute(
            select(User.company_id, User.vehicle_type).where(and_(
                User.company_id.in_(owner_ids), User.vehicle_type.isnot(None))))).all():
        fleet[company_id][str(vtype).lower()] += 1

    connections = {}
    if merchant_id:
        for pid, status in (await db.execute(
                select(PartnerConnection.partner_id, PartnerConnection.status).where(
                    PartnerConnection.business_id == merchant_id))).all():
            connections[pid] = status

    out = []
    for p in partners:
        owner = owners.get(p.user_id)
        counts = fleet.get(p.user_id, Counter())
        vehicles = {k: v for k, v in counts.items() if k in VEHICLE_TYPES or k in FREIGHT_TYPES}
        types = set(counts)
        speed = []
        if types & FAST_TYPES:
            speed.append("Same-day")
        if types & FREIGHT_TYPES:
            speed.append("Interstate freight")
        if not speed:
            speed.append("Next-day")
        out.append({
            "partner_id": p.id,
            "business_name": p.business_name,
            "description": p.description,
            "slug": owner.business_slug if owner else None,
            "is_verified": bool(p.is_verified),
            "trust_tier": (owner.trust_tier if owner and owner.trust_tier else "newbie"),
            "rating": float(p.rating or 0),
            "completed_jobs": int(p.completed_jobs or 0),
            "coverage_states": list(p.coverage_states or []),
            "city_routes": len(p.coverage_zones or []),
            "hub": ", ".join(x for x in ((owner.business_city if owner else None), (owner.business_state if owner else None)) if x) or None,
            "pricing_model": p.pricing_model,
            "allow_driver_negotiation": bool(p.allow_driver_negotiation),
            "fleet": dict(sorted(vehicles.items(), key=lambda kv: -kv[1])),
            "fleet_size": sum(vehicles.values()),
            "cold_chain": bool(types & COLD_TYPES),
            "offers_warehousing": bool(owner.offers_warehousing) if owner else False,
            "speed_tags": speed,
            "connection": connections.get(p.id),   # None | pending | approved | rejected
            "_partner": p,
        })
    return out


def score_partner(profile: dict, *, corridors: list[dict], priority: str, industry: Optional[str],
                  monthly_volume: Optional[str], home_state: Optional[str], cheapest: Optional[float],
                  best_fast: int = 0) -> dict:
    p = profile["_partner"]
    reasons: list[str] = []

    # Coverage (30)
    if corridors:
        covered = [c for c in corridors if coverage_check(p, strict=False, **_route_kwargs(*_corridor_ends(c)))[0]]
        covers = bool(covered)
        coverage = 30 * len(covered) / len(corridors)
        if covered:
            names = ", ".join(f"{a} → {b}" for a, b in (_corridor_ends(c) for c in covered[:2]))
            reasons.append(f"Covers {len(covered)}/{len(corridors)} of your routes ({names})")
    else:
        hs = resolve_state(home_state, home_state)
        states = p.coverage_states or []
        covers = (not hs) or (not states) or hs in states
        coverage = 30 if hs and hs in states else 15
        if hs and hs in states:
            reasons.append(f"Delivers in {hs}, where you're based")

    # Price for the first corridor (used for cost + display)
    price = None
    if corridors:
        a, b = _corridor_ends(corridors[0])
        price = static_price(p, **_route_kwargs(a, b))

    # Priority fit (45) — what the merchant said matters most
    if priority == "cost":
        if price and cheapest:
            fit = 42 * min(1.0, cheapest / price) ** 2   # 50% pricier → less than half the points
            if price <= cheapest * 1.05:
                reasons.append(f"Among the cheapest on your main route (₦{price:,.0f})")
        else:
            fit = 20.0
        if profile["allow_driver_negotiation"]:
            fit += 3
    elif priority == "speed":
        fast = sum(v for k, v in profile["fleet"].items() if k in FAST_TYPES)
        fit = 45.0 * fast / best_fast if fast and best_fast else 8.0
        if fast:
            reasons.append(f"{fast} fast vehicle(s) for same-day runs")
    elif priority == "cold_chain":
        fit = 45.0 if profile["cold_chain"] else 0.0
        if profile["cold_chain"]:
            reasons.append("Has cold-chain capacity (reefer / cold storage)")
    else:  # reliability
        fit = 30 * (profile["rating"] / 5) + 15 * min(profile["completed_jobs"], 100) / 100
        if profile["rating"] >= 4.5:
            reasons.append(f"Top rated ({profile['rating']:.1f}★, {profile['completed_jobs']} jobs)")

    trust = TIER_POINTS.get(profile["trust_tier"], 2)
    if trust >= 7:
        reasons.append(f"{profile['trust_tier'].title()} trust tier")
    verified = 8 if profile["is_verified"] else 0
    if verified:
        reasons.append("Verified by strapQ")

    need = VOLUME_NEEDS.get(monthly_volume or "", 1)
    capacity = 4 * min(1.0, (profile["fleet_size"] or 1) / need)

    bonus = 3 if (industry or "").lower() in COLD_INDUSTRIES and profile["cold_chain"] else 0
    score = round(min(100, coverage + fit + trust + verified + capacity + bonus))
    return {"match_score": score, "reasons": reasons[:4] or ["Active carrier on strapQ"],
            "price_estimate": price, "covers": covers}


def negotiation_tips(top: list[dict], *, monthly_volume: Optional[str], corridors: list[dict]) -> list[str]:
    tips = []
    need = VOLUME_NEEDS.get(monthly_volume or "", 1)
    if need >= 6:
        tips.append("At your volume, ask for 10–15% off the rate card in exchange for a monthly commitment.")
    elif need >= 3:
        tips.append("Bundle your weekly shipments into one pickup slot to unlock a lower per-drop fee.")
    if top and any(t["allow_driver_negotiation"] for t in top):
        tips.append("Some carriers let drivers negotiate — name your price on non-urgent jobs and let drivers counter.")
    if corridors:
        a, b = _corridor_ends(corridors[0])
        tips.append(f"Start with a 2-week trial on {a} → {b} before adding other routes.")
    tips.append("Connect 2–3 partners and set a priority order so jobs fall back automatically if one is busy.")
    return tips[:4]


async def advise(db: AsyncSession, user: User, *, corridors: list[dict], priority: str = "reliability",
                 industry: Optional[str] = None, monthly_volume: Optional[str] = None, limit: int = 5) -> dict:
    priority = priority if priority in PRIORITIES else "reliability"
    corridors = [c for c in (corridors or []) if all(_corridor_ends(c))][:5]
    partners = (await db.execute(select(LogisticsPartner).where(and_(
        LogisticsPartner.is_active.is_(True), LogisticsPartner.user_id != user.id)).limit(100))).scalars().all()
    profiles = await build_profiles(db, partners, merchant_id=user.id)

    cheapest = None
    if corridors:
        a, b = _corridor_ends(corridors[0])
        prices = [static_price(pr["_partner"], **_route_kwargs(a, b)) for pr in profiles
                  if coverage_check(pr["_partner"], strict=False, **_route_kwargs(a, b))[0]]
        cheapest = min(prices) if prices else None

    best_fast = max((sum(v for k, v in pr["fleet"].items() if k in FAST_TYPES) for pr in profiles), default=0)

    ranked = []
    for pr in profiles:
        s = score_partner(pr, corridors=corridors, priority=priority, industry=industry or user.industry_vertical,
                          monthly_volume=monthly_volume or user.annual_shipment_volume,
                          home_state=user.business_state, cheapest=cheapest, best_fast=best_fast)
        if not s.pop("covers"):                      # doesn't serve the routes / home state
            continue
        card = {k: v for k, v in pr.items() if k != "_partner"}
        ranked.append({**card, **s})
    ranked.sort(key=lambda r: (-r["match_score"], -r["rating"], -r["completed_jobs"]))
    top = ranked[:limit]
    return {
        "recommendations": top,
        "tips": negotiation_tips(top, monthly_volume=monthly_volume or user.annual_shipment_volume, corridors=corridors),
        "inputs": {"corridors": corridors, "priority": priority, "industry": industry or user.industry_vertical,
                   "monthly_volume": monthly_volume or user.annual_shipment_volume},
        "total_considered": len(profiles),
    }
