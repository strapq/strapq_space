# /app/backend/services/business_profile.py
# Public business pages (/biz/{slug}) and the business directory.
#
# - Only verified businesses can edit their public extras (social links, description, logo …) and
#   only verified businesses are listed in the directory — the page link works for everyone else
#   too, but shows "not verified yet".
# - Directory categories: "business" (merchants who send goods), "logistics" (transport providers),
#   "storage" (warehouse / storage owners). Multi-select = any of them.

from __future__ import annotations

import re
from typing import Iterable, Optional

from fastapi import HTTPException

from config import FRONTEND_URL

SOCIAL_KEYS = {
    "instagram": ("instagram.com", "https://instagram.com/{}"),
    "facebook": ("facebook.com", "https://facebook.com/{}"),
    "x": ("x.com", "https://x.com/{}"),
    "linkedin": ("linkedin.com", "https://linkedin.com/company/{}"),
    "tiktok": ("tiktok.com", "https://tiktok.com/@{}"),
    "youtube": ("youtube.com", "https://youtube.com/@{}"),
}
_HANDLE = re.compile(r"^@?[A-Za-z0-9._-]{1,60}$")
CATEGORIES = ("business", "logistics", "storage")


def normalize_social_links(raw: Optional[dict]) -> dict:
    """{"instagram": "@shop" | "https://instagram.com/shop", "whatsapp": "0803…"} → clean https URLs.
    Raises 422 for unknown networks, wrong domains or junk. Empty values remove the link."""
    out: dict[str, str] = {}
    for key, value in (raw or {}).items():
        key = (key or "").strip().lower()
        value = (value or "").strip()
        if key == "twitter":
            key = "x"
        if not value:
            continue
        if key == "whatsapp":
            digits = re.sub(r"\D", "", value)
            if digits.startswith("0") and len(digits) == 11:
                digits = "234" + digits[1:]
            if not (10 <= len(digits) <= 15):
                raise HTTPException(status_code=422, detail="WhatsApp: enter a phone number, e.g. 08031234567")
            out["whatsapp"] = f"https://wa.me/{digits}"
            continue
        if key not in SOCIAL_KEYS:
            raise HTTPException(status_code=422, detail=f"Unknown social network '{key}'")
        domain, template = SOCIAL_KEYS[key]
        if value.lower().startswith(("http://", "https://")):
            host = re.sub(r"^https?://", "", value.lower()).split("/")[0]
            ok = host == domain or host.endswith("." + domain) or (key == "x" and host in ("twitter.com", "www.twitter.com"))
            if not ok or len(value) > 300:
                raise HTTPException(status_code=422, detail=f"{key.capitalize()}: use a {domain} link or your @handle")
            out[key] = "https://" + re.sub(r"^https?://", "", value)
        elif _HANDLE.match(value):
            out[key] = template.format(value.lstrip("@"))
        else:
            raise HTTPException(status_code=422, detail=f"{key.capitalize()}: use a {domain} link or your @handle")
    return out


def normalize_website(url: Optional[str]) -> Optional[str]:
    url = (url or "").strip()
    if not url:
        return None
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    if len(url) > 300 or "." not in url.split("//", 1)[1].split("/")[0]:
        raise HTTPException(status_code=422, detail="Website: enter a valid address, e.g. https://myshop.ng")
    return url


def share_url(slug: Optional[str]) -> Optional[str]:
    if not slug:
        return None
    base = (FRONTEND_URL or "https://strapq.com").rstrip("/")
    return f"{base}/biz/{slug}"


def is_business_account(user) -> bool:
    roles = set(user.roles or []) | {user.active_role}
    return bool(roles & {"merchant", "provider"})


def categories_for(user, *, has_live_storage: bool = False, has_carrier_listing: bool = False) -> list[str]:
    roles = set(user.roles or []) | {user.active_role}
    cats = []
    if "merchant" in roles:
        cats.append("business")
    if user.offers_transportation or has_carrier_listing:
        cats.append("logistics")
    if user.offers_warehousing or has_live_storage:
        cats.append("storage")
    return cats


def parse_multi(value: Optional[str], allowed: Optional[Iterable[str]] = None) -> list[str]:
    """'a,b , c' → ['a','b','c'] (optionally restricted to `allowed`)."""
    items = [v.strip().lower() for v in (value or "").split(",") if v.strip()]
    if allowed is not None:
        allowed = set(allowed)
        items = [v for v in items if v in allowed]
    return list(dict.fromkeys(items))
