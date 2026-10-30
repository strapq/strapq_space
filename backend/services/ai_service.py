# /app/backend/services/ai_service.py
# Production-grade AI service using LiteLLM for model-agnostic inference.
#
# Features:
#   - LiteLLM router: supports Gemini, OpenAI, Anthropic, Groq, etc.
#   - In-memory LRU cache with TTL to avoid redundant API calls
#   - Token budget tracking per request
#   - Graceful fallback when no API key is configured
#   - Structured output parsing (JSON mode)
#   - Prompt templates for domain-specific tasks

import json
import hashlib
import logging
import time
from typing import Optional
from collections import OrderedDict

from config import LITELLM_MODEL, LITELLM_API_KEY, AI_CACHE_TTL_SECONDS

logger = logging.getLogger("strapq")

# ── LRU Cache with TTL ──────────────────────────────────────────────
# Simple in-memory cache to avoid repeat LLM calls for identical prompts.
# In prod, swap for Redis if you need cross-instance caching.

_CACHE_MAX_SIZE = 256
_cache: OrderedDict[str, tuple[float, dict]] = OrderedDict()


def _cache_key(prompt: str, model: str) -> str:
    """Deterministic cache key from prompt + model."""
    raw = f"{model}::{prompt}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _cache_get(key: str) -> Optional[dict]:
    """Get from cache if not expired."""
    if key in _cache:
        ts, result = _cache[key]
        if time.time() - ts < AI_CACHE_TTL_SECONDS:
            _cache.move_to_end(key)  # LRU touch
            return result
        else:
            del _cache[key]  # Expired
    return None


def _cache_set(key: str, result: dict):
    """Set in cache, evicting oldest if full."""
    _cache[key] = (time.time(), result)
    _cache.move_to_end(key)
    while len(_cache) > _CACHE_MAX_SIZE:
        _cache.popitem(last=False)  # Evict oldest


# ── LiteLLM wrapper ─────────────────────────────────────────────────


def _is_configured() -> bool:
    """Check if AI is configured (API key present)."""
    return bool(LITELLM_API_KEY)


async def complete(
    prompt: str,
    system_prompt: str = "",
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 1024,
    json_mode: bool = False,
    use_cache: bool = True,
) -> dict:
    """
    Send a completion request to an LLM via LiteLLM.

    Returns:
        {
            "content": "...",          # The LLM's text response
            "model": "gemini/...",     # Model used
            "tokens_used": 150,        # Total tokens consumed
            "cached": False,           # Whether result came from cache
            "error": None,             # Error message if failed
        }
    """
    resolved_model = model or LITELLM_MODEL

    if not _is_configured():
        return {
            "content": "",
            "model": resolved_model,
            "tokens_used": 0,
            "cached": False,
            "error": "AI not configured — set LITELLM_API_KEY in .env",
        }

    # Check cache
    if use_cache:
        key = _cache_key(prompt + system_prompt, resolved_model)
        cached = _cache_get(key)
        if cached:
            logger.debug(f"AI cache hit for model={resolved_model}")
            return {**cached, "cached": True}

    try:
        import litellm

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs = {
            "model": resolved_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "api_key": LITELLM_API_KEY,
        }

        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        response = await litellm.acompletion(**kwargs)

        content = response.choices[0].message.content or ""
        tokens_used = (
            (response.usage.total_tokens if response.usage else 0)
        )

        result = {
            "content": content,
            "model": resolved_model,
            "tokens_used": tokens_used,
            "cached": False,
            "error": None,
        }

        # Cache the result
        if use_cache:
            _cache_set(key, result)

        logger.info(f"AI completion: model={resolved_model}, tokens={tokens_used}")
        return result

    except Exception as e:
        logger.error(f"AI completion error: {e}")
        return {
            "content": "",
            "model": resolved_model,
            "tokens_used": 0,
            "cached": False,
            "error": str(e),
        }


async def complete_json(
    prompt: str,
    system_prompt: str = "",
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int = 2048,
) -> dict:
    """
    Send a completion and parse the response as JSON.
    Returns the parsed dict or {"error": "..."} on failure.
    """
    result = await complete(
        prompt=prompt,
        system_prompt=system_prompt,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        json_mode=True,
    )

    if result.get("error"):
        return {"error": result["error"], "_ai_meta": result}

    try:
        # Try to parse JSON from response
        content = result["content"].strip()
        # Handle markdown-wrapped JSON
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        parsed = json.loads(content)
        parsed["_ai_meta"] = {
            "model": result["model"],
            "tokens_used": result["tokens_used"],
            "cached": result["cached"],
        }
        return parsed
    except json.JSONDecodeError as e:
        logger.warning(f"Failed to parse AI JSON response: {e}")
        return {
            "raw_content": result["content"],
            "error": f"Failed to parse JSON: {e}",
            "_ai_meta": result,
        }


# ── Domain-specific prompt templates ─────────────────────────────────

SYSTEM_PROMPT_LOGISTICS = """You are StrapQ AI, an intelligent logistics assistant for Nigeria's leading supply chain platform.
You help businesses find the best logistics partners, optimize delivery routes, and provide supply chain insights.
Always respond in valid JSON format. Be concise and actionable. Prices are in Nigerian Naira (₦)."""

SYSTEM_PROMPT_PARTNER_MATCH = """You are StrapQ AI, specializing in matching businesses with logistics providers.
Given a business profile and available partners, recommend the best matches with reasoning.
Consider: service coverage, pricing, reliability (rating), trust tier, industry fit, and service level match.
Always respond in valid JSON."""


async def recommend_partners(
    business_profile: dict,
    available_partners: list[dict],
) -> dict:
    """
    AI-powered partner recommendation.
    Takes a business profile and list of partners, returns ranked recommendations
    with reasoning.
    """
    if not available_partners:
        return {"recommendations": [], "reasoning": "No partners available in your area."}

    prompt = f"""Given this business profile:
{json.dumps(business_profile, indent=2)}

And these available logistics partners:
{json.dumps(available_partners[:20], indent=2)}

Recommend the top 3-5 best-matching partners. For each, provide:
- partner_id: the partner's ID
- rank: 1-5 ranking
- match_score: 0-100 score
- reasoning: 1-2 sentence explanation of why this partner is a good fit
- key_strengths: list of 2-3 specific strengths for this business

Return JSON: {{"recommendations": [...], "summary": "1-sentence overview"}}"""

    return await complete_json(
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT_PARTNER_MATCH,
        temperature=0.3,
        max_tokens=2048,
    )


async def analyze_delivery_route(
    pickup: dict,
    delivery: dict,
    items: list[dict] | None = None,
) -> dict:
    """
    AI-powered delivery route analysis.
    Provides cost estimation, time estimation, and route optimization tips.
    """
    prompt = f"""Analyze this delivery route in Nigeria:

Pickup: {json.dumps(pickup)}
Delivery: {json.dumps(delivery)}
Items: {json.dumps(items or [])}

Provide:
- estimated_cost_naira: rough cost range (min/max)
- estimated_time_minutes: delivery time range
- vehicle_recommendation: best vehicle type for these items
- route_tips: 2-3 tips for this specific route
- risk_factors: any risks (traffic, road conditions, weather)

Return JSON: {{"analysis": {{...}}, "confidence": "high/medium/low"}}"""

    return await complete_json(
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT_LOGISTICS,
        temperature=0.3,
    )


async def generate_business_insights(
    business_data: dict,
    order_history: list[dict] | None = None,
) -> dict:
    """
    AI-powered business insights — spending patterns, optimization suggestions,
    partner recommendations based on order history.
    """
    prompt = f"""Analyze this StrapQ business's logistics data:

Business Profile: {json.dumps(business_data, indent=2)}
Recent Orders (last 30 days): {json.dumps((order_history or [])[:20], indent=2)}

Provide actionable insights:
- spending_summary: total spent, avg per order, trend
- optimization_tips: 3 specific ways to reduce costs or improve delivery
- partner_fit: which type of logistics partner would serve them best
- growth_indicators: signs of scaling needs

Return JSON: {{"insights": {{...}}, "action_items": [...]}}"""

    return await complete_json(
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT_LOGISTICS,
        temperature=0.4,
        max_tokens=2048,
    )


def get_ai_status() -> dict:
    """Return current AI configuration status (for health checks)."""
    return {
        "configured": _is_configured(),
        "model": LITELLM_MODEL,
        "cache_size": len(_cache),
        "cache_max_size": _CACHE_MAX_SIZE,
        "cache_ttl_seconds": AI_CACHE_TTL_SECONDS,
    }
