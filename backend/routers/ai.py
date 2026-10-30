# /app/backend/routers/ai.py
# AI-powered endpoints — partner recommendations, route analysis, business insights.
# Uses LiteLLM for model-agnostic inference with caching and token management.

from fastapi import APIRouter, HTTPException, Depends, Query
from typing import Optional
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User, Asset, Order, LogisticsPartner, PartnerConnection
from dependencies import get_current_user
from schemas import *
from config import logger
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
    AI-powered partner recommendations based on the user's business profile,
    industry, location, and service level expectations.

    Returns ranked list of logistics partners with match reasoning.
    """
    # Build business profile from user data
    business_profile = {
        "business_name": user.business_name or user.full_name,
        "industry": user.industry_vertical,
        "city": user.city,
        "state": user.state,
        "employee_count": user.employee_count,
        "service_level_expectation": user.service_level_expectation,
        "needs_transportation": True,
        "needs_warehousing": bool(user.active_role == "merchant"),
        "certifications": user.certifications or [],
        "operating_hours": user.operating_hours,
    }

    # Get recent orders for context
    orders_result = await db.execute(
        select(Order)
        .where(Order.merchant_id == user.id)
        .order_by(Order.created_at.desc())
        .limit(10)
    )
    recent_orders = orders_result.scalars().all()

    order_summary = {
        "total_orders": len(recent_orders),
        "order_types": list(set(o.order_type for o in recent_orders)),
        "avg_delivery_fee": (
            sum(o.delivery_fee or 0 for o in recent_orders) / max(len(recent_orders), 1)
        ),
        "cities_served": list(set(o.delivery_city for o in recent_orders if o.delivery_city)),
    }
    business_profile["order_history_summary"] = order_summary

    # Find available partners (not already connected)
    connected_result = await db.execute(
        select(PartnerConnection.partner_id).where(
            and_(
                PartnerConnection.merchant_id == user.id,
                PartnerConnection.status == "approved",
            )
        )
    )
    connected_ids = [r[0] for r in connected_result.fetchall()]

    partners_query = select(LogisticsPartner).where(
        LogisticsPartner.status == "active"
    )
    if connected_ids:
        partners_query = partners_query.where(
            LogisticsPartner.id.notin_(connected_ids)
        )

    partners_result = await db.execute(partners_query.limit(30))
    partners = partners_result.scalars().all()

    if not partners:
        return {
            "recommendations": [],
            "message": "No new partners available. You may already be connected to all active partners.",
        }

    # Get partner owner info for richer context
    available_partners = []
    for p in partners:
        owner_result = await db.execute(select(User).where(User.id == p.owner_id))
        owner = owner_result.scalar_one_or_none()

        available_partners.append({
            "partner_id": p.id,
            "company_name": p.company_name,
            "coverage_areas": p.coverage_areas or [],
            "vehicle_types": p.vehicle_types or [],
            "rating": p.rating or 0,
            "completed_jobs": p.completed_jobs or 0,
            "pricing_model": p.pricing_model,
            "trust_tier": owner.trust_tier if owner else "newbie",
            "city": owner.city if owner else None,
            "state": owner.state if owner else None,
            "certifications": owner.certifications if owner else [],
            "offers_transportation": owner.offers_transportation if owner else False,
            "offers_warehousing": owner.offers_warehousing if owner else False,
        })

    # Call AI
    result = await recommend_partners(business_profile, available_partners)

    if result.get("error"):
        # Graceful fallback: return partners sorted by rating
        fallback = sorted(available_partners, key=lambda x: -x.get("rating", 0))[:5]
        return {
            "recommendations": [
                {
                    "partner_id": p["partner_id"],
                    "company_name": p["company_name"],
                    "rating": p["rating"],
                    "match_score": 70,
                    "reasoning": "Recommended based on rating and availability.",
                }
                for p in fallback
            ],
            "ai_powered": False,
            "fallback_reason": result.get("error"),
        }

    return {
        **result,
        "ai_powered": True,
    }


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
        "city": user.city,
        "state": user.state,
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
    prompt = f"""The user ({user.full_name}, {user.active_role} role, based in {user.city or 'Nigeria'}) asks:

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
