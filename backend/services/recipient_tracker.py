# /app/backend/services/recipient_tracker.py
# Who receives an order, and the tracker link for recipients who are NOT on strapQ.
#
#   recipient_mode(order):
#     self          the sender receives it ("I'm receiving it") — they track it and hold the code
#     on_platform   the recipient has a strapQ account — they track it in-app (dashboard → Incoming)
#     off_platform  recipient phone given, no account — the sender shares a tracker link (/r/{token});
#                   the recipient unlocks it with the LAST 4 DIGITS of that phone number
#     email_only    only an email — the code is emailed (no phone to unlock a tracker with)
#
# The tracker link is created when a driver accepts the job and stops working (shows "delivered")
# once the delivery is confirmed — by the driver entering the recipient's 6-digit code.

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import jwt

from config import SECRET_KEY, ALGORITHM, FRONTEND_URL
from models import Order

UNLOCK_MAX_ATTEMPTS = 5
UNLOCK_LOCK_MINUTES = 15
ACCESS_HOURS = 12
PURPOSE = "recipient_track"
CLOSED = ("delivered", "completed", "cancelled")


def _digits(value) -> str:
    return "".join(ch for ch in str(value or "") if ch.isdigit())


def recipient_mode(order: Order) -> str:
    if order.recipient_is_sender:
        return "self"
    if order.recipient_user_id and order.recipient_user_id != order.merchant_id:
        return "on_platform"
    if len(_digits(order.off_platform_recipient_phone)) >= 4:
        return "off_platform"
    if order.recipient_email:
        return "email_only"
    return "self"          # no recipient given (API / older orders): the sender receives it


def tracker_url(order: Order) -> Optional[str]:
    if not order.recipient_track_token:
        return None
    base = (FRONTEND_URL or "https://strapq.com").rstrip("/")
    return f"{base}/r/{order.recipient_track_token}"


def ensure_tracker(order: Order, *, rotate: bool = False) -> Optional[str]:
    """Create (or rotate) the off-platform recipient's tracker token. Caller commits."""
    if recipient_mode(order) != "off_platform":
        return None
    if rotate or not order.recipient_track_token:
        order.recipient_track_token = secrets.token_urlsafe(18)
        order.recipient_track_attempts = 0
        order.recipient_track_locked_until = None
    return tracker_url(order)


def _utc(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def locked_for(order: Order) -> int:
    """Seconds until the tracker accepts another try (0 = open)."""
    until = _utc(order.recipient_track_locked_until)
    if not until:
        return 0
    return max(0, int((until - datetime.now(timezone.utc)).total_seconds()))


def check_last4(order: Order, last4: str) -> tuple[bool, int]:
    """Compare the last 4 digits; counts wrong tries and locks after UNLOCK_MAX_ATTEMPTS.
    Returns (ok, attempts_left). Caller commits."""
    expected = _digits(order.off_platform_recipient_phone)[-4:]
    given = _digits(last4)
    if len(given) == 4 and len(expected) == 4 and secrets.compare_digest(given, expected):
        order.recipient_track_attempts = 0
        order.recipient_track_locked_until = None
        return True, UNLOCK_MAX_ATTEMPTS
    attempts = (order.recipient_track_attempts or 0) + 1
    if attempts >= UNLOCK_MAX_ATTEMPTS:
        order.recipient_track_attempts = 0
        order.recipient_track_locked_until = datetime.now(timezone.utc) + timedelta(minutes=UNLOCK_LOCK_MINUTES)
        return False, 0
    order.recipient_track_attempts = attempts
    return False, UNLOCK_MAX_ATTEMPTS - attempts


def access_token(order: Order) -> str:
    payload = {"purpose": PURPOSE, "oid": order.id, "tok": order.recipient_track_token,
               "exp": datetime.now(timezone.utc) + timedelta(hours=ACCESS_HOURS)}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def access_ok(order: Order, token: Optional[str]) -> bool:
    """The short-lived access token from /unlock, bound to the CURRENT tracker link."""
    if not token:
        return False
    try:
        data = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return False
    return (data.get("purpose") == PURPOSE and data.get("oid") == order.id
            and data.get("tok") == order.recipient_track_token)

