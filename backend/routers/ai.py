# /app/backend/routers/ai.py
# AI-powered endpoints — partner recommendations, route analysis, business insights.
# Uses LiteLLM for model-agnostic inference with caching and token management.

from fastapi import APIRouter, HTTPException, Depends, Query
from typing import Optional, List, Dict
import json
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User, Asset, Order, LogisticsPartner, PartnerConnection
from dependencies import get_current_user
from schemas import *
from config import logger
from services import partner_advisor
from services.ai_service import (
    recommend_partners,
    analyze_delivery_route,
    generate_business_insights,
    get_ai_status,
    complete_json,
    SYSTEM_PROMPT_LOGISTICS,
)

router = APIRouter(tags=["AI"])


# ==================== AI HEALTH CHECK ====================


@router.get("/api/ai/status")
async def ai_status(user: User = Depends(get_current_user)):
    """Check AI configuration status — model, cache, and readiness."""
    status = get_ai_status()
    return status


# ==================== PARTNER RECOMMENDATIONS ====================


@router.get("/api/ai/recommend-partners")
async def ai_recommend_partners(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Partner recommendations from the user's profile (home state, industry, volume)
    and recent delivery corridors. Same engine as the advisor, no inputs needed.
    """
    recent = (await db.execute(
        select(Order.pickup_city, Order.delivery_city)
        .where(and_(Order.merchant_id == user.id, Order.pickup_city.isnot(None), Order.delivery_city.isnot(None)))
        .order_by(Order.created_at.desc()).limit(30)
    )).all()
    seen, corridors = set(), []
    for a, b in recent:
        key = (a.strip().lower(), b.strip().lower())
        if key not in seen:
            seen.add(key)
            corridors.append({"from": a, "to": b})
    result = await partner_advisor.advise(db, user, corridors=corridors[:3])
    if not result["recommendations"]:
        result["message"] = "No matching partners yet. Try the advisor with your main routes."
    result["ai_powered"] = False
    return result


class PartnerAdvisorRequest(BaseModel):
    corridors: List[Dict[str, str]] = Field(default_factory=list, max_length=5)  # [{"from": "Lagos", "to": "Ibadan"}]
    priority: str = "reliability"            # cost | speed | cold_chain | reliability
    industry: Optional[str] = None
    monthly_volume: Optional[str] = None      # "1-50/month" | "50-200/month" | "200-1000/month" | "1000+/month"


@router.post("/api/ai/partner-advisor")
async def ai_partner_advisor(
    body: PartnerAdvisorRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Strategic partner advisor: ranks carriers for the merchant's routes and priority,
    with an explainable match score, reasons and negotiation tips. When AI is
    configured it rewrites the rationale/summary; ranking never depends on it.
    """
    result = await partner_advisor.advise(
        db, user, corridors=body.corridors, priority=body.priority,
        industry=body.industry, monthly_volume=body.monthly_volume,
    )
    result["ai_powered"] = False
    top = result["recommendations"]
    if top and get_ai_status().get("configured"):
        compact = [{"partner_id": r["partner_id"], "name": r["business_name"], "score": r["match_score"],
                    "reasons": r["reasons"], "fleet": r["fleet"], "states": r["coverage_states"][:8],
                    "price": r["price_estimate"], "tier": r["trust_tier"]} for r in top]
        ai = await complete_json(
            prompt=(f"Merchant needs: {json.dumps(result['inputs'])}\nRanked carriers: {json.dumps(compact)}\n"
                    "Keep the ranking. Return JSON {\"summary\": one sentence, "
                    "\"rationale\": {partner_id: one or two sentences why it fits this merchant}, "
                    "\"tips\": [up to 3 short negotiation or contract tips]}"),
            system_prompt=SYSTEM_PROMPT_LOGISTICS, temperature=0.3, max_tokens=900,
        )
        if not ai.get("error"):
            rationale = ai.get("rationale") or {}
            for r in top:
                if isinstance(rationale.get(r["partner_id"]), str):
                    r["rationale"] = rationale[r["partner_id"]]
            if isinstance(ai.get("tips"), list) and ai["tips"]:
                result["tips"] = [str(t) for t in ai["tips"][:3]] + result["tips"][:1]
            if isinstance(ai.get("summary"), str):
                result["summary"] = ai["summary"]
            result["ai_powered"] = True
    return result


# ==================== ROUTE ANALYSIS ====================


@router.post("/api/ai/analyze-route")
async def ai_analyze_route(
    pickup_city: str = Query(...),
    pickup_state: str = Query(...),
    delivery_city: str = Query(...),
    delivery_state: str = Query(...),
    pickup_lat: Optional[float] = None,
    pickup_lng: Optional[float] = None,
    delivery_lat: Optional[float] = None,
    delivery_lng: Optional[float] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    AI-powered route analysis — cost estimation, time estimation,
    vehicle recommendation, and route tips for Nigerian roads.
    """
    pickup = {
        "city": pickup_city,
        "state": pickup_state,
        "lat": pickup_lat,
        "lng": pickup_lng,
    }

    delivery = {
        "city": delivery_city,
        "state": delivery_state,
        "lat": delivery_lat,
        "lng": delivery_lng,
    }

    result = await analyze_delivery_route(pickup, delivery)

    if result.get("error"):
        return {
            "analysis": {
                "estimated_cost_naira": {"min": 1500, "max": 5000},
                "estimated_time_minutes": {"min": 30, "max": 120},
                "vehicle_recommendation": "bike",
                "route_tips": ["Check traffic conditions before dispatch"],
                "risk_factors": [],
            },
            "ai_powered": False,
            "fallback_reason": result.get("error"),
        }

    return {**result, "ai_powered": True}


# ==================== BUSINESS INSIGHTS ====================


@router.get("/api/ai/business-insights")
async def ai_business_insights(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    AI-powered analytics — spending patterns, optimization suggestions,
    and growth indicators based on the user's order history.
    """
    # Gather business data
    business_data = {
        "business_name": user.business_name or user.full_name,
        "industry": user.industry_vertical,
        "city": user.business_city,
        "state": user.business_state,
        "trust_tier": user.trust_tier,
        "employee_count": user.employee_count,
        "member_since": user.created_at.isoformat() if user.created_at else None,
    }

    # Get order history
    orders_result = await db.execute(
        select(Order)
        .where(Order.merchant_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(50)
    )
    orders = orders_result.scalars().all()

    order_history = [
        {
            "order_type": o.order_type,
            "status": o.status,
            "total_price": o.total_price,
            "delivery_fee": o.delivery_fee,
            "pickup_city": o.pickup_city,
            "delivery_city": o.delivery_city,
            "created_at": o.created_at.isoformat() if o.created_at else None,
        }
        for o in orders
    ]

    if not order_history:
        return {
            "insights": {
                "spending_summary": "No orders yet. Start by creating your first delivery order.",
                "optimization_tips": [
                    "Register your business profile fully for better partner matching",
                    "Add your pickup locations for faster order creation",
                ],
            },
            "ai_powered": False,
            "reason": "Insufficient data — complete at least 5 orders for AI insights.",
        }

    result = await generate_business_insights(business_data, order_history)

    if result.get("error"):
        return {
            "insights": {
                "total_orders": len(order_history),
                "total_spent": sum(o.get("total_price", 0) or 0 for o in order_history),
            },
            "ai_powered": False,
            "fallback_reason": result.get("error"),
        }

    return {**result, "ai_powered": True}


# ==================== GENERAL AI CHAT ====================


@router.post("/api/ai/ask")
async def ai_ask(
    question: str = Query(..., min_length=5, max_length=500),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    General-purpose AI assistant for logistics questions.
    Scoped to supply chain, logistics, and StrapQ platform topics.
    """
    prompt = f"""The user ({user.full_name}, {user.active_role} role, based in {user.business_city or 'Nigeria'}) asks:

"{question}"

Provide a helpful, concise answer relevant to Nigerian logistics and supply chain.
If the question is outside logistics/supply chain scope, politely redirect.

Return JSON: {{"answer": "...", "related_actions": ["optional list of suggested next steps"]}}"""

    result = await complete_json(
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT_LOGISTICS,
        temperature=0.4,
        max_tokens=1024,
    )

    if result.get("error"):
        return {
            "answer": "I'm unable to process your question right now. Please try again later.",
            "ai_powered": False,
            "error": result.get("error"),
        }

    return {**result, "ai_powered": True}
