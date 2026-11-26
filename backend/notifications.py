# /app/backend/notifications.py
# strapQ Unified Notification Service
# Channels: Web Push, ZeptoMail (email), WhatsApp (deep-link)

import os
import json
import logging
import urllib.parse
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

import httpx

logger = logging.getLogger(__name__)

# ==================== CONFIGURATION ====================

ZEPTOMAIL_TOKEN = os.environ.get("ZEPTOMAIL_TOKEN", "")
ZEPTOMAIL_FROM_EMAIL = os.environ.get("ZEPTOMAIL_FROM_EMAIL", "noreply@strapq.com")
ZEPTOMAIL_FROM_NAME = os.environ.get("ZEPTOMAIL_FROM_NAME", "strapQ Logistics")
ZEPTOMAIL_API_URL = "https://api.zeptomail.com/v1.1/email"

# Vehicle asset types that indicate a registered business
VEHICLE_ASSET_TYPES = {
    "truck", "minivan", "van", "bike", "drone",
    "tanker", "bicycle", "reefer_truck"
}

# Storage-only asset types (can be listed by unregistered providers)
STORAGE_ASSET_TYPES = {
    "warehouse", "fulfillment_centre", "cold_storage",
    "dark_store", "mini_storage"
}


# ==================== WHATSAPP DEEP-LINK ====================

def generate_whatsapp_link(phone: str, message: str) -> str:
    """
    Generate a WhatsApp deep-link URL (wa.me) with a pre-filled message.
    
    Args:
        phone: Phone number in international format (e.g., +2348012345678)
        message: Pre-filled message text
    
    Returns:
        WhatsApp deep-link URL that opens WhatsApp with the message
    """
    # Clean phone number: remove spaces, dashes, leading zeros
    clean_phone = phone.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    
    # If starts with 0, assume Nigerian number
    if clean_phone.startswith("0"):
        clean_phone = "234" + clean_phone[1:]
    
    # Remove leading +
    if clean_phone.startswith("+"):
        clean_phone = clean_phone[1:]
    
    encoded_message = urllib.parse.quote(message)
    return f"https://wa.me/{clean_phone}?text={encoded_message}"


# ==================== ZEPTOMAIL EMAIL ====================

async def send_email(
    to_email: str,
    to_name: str,
    subject: str,
    html_body: str
) -> bool:
    """
    Send transactional email via ZeptoMail API.
    Only used for registered providers (those with vehicle assets).
    
    Returns True if sent successfully, False otherwise.
    """
    if not ZEPTOMAIL_TOKEN:
        logger.warning("ZeptoMail token not configured — skipping email send")
        return False
    
    payload = {
        "from": {
            "address": ZEPTOMAIL_FROM_EMAIL,
            "name": ZEPTOMAIL_FROM_NAME
        },
        "to": [{
            "email_address": {
                "address": to_email,
                "name": to_name
            }
        }],
        "subject": subject,
        "htmlbody": html_body
    }
    
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        # ZeptoMail expects "Zoho-enczapikey <token>"; accept the env var with or without the prefix
        "Authorization": ZEPTOMAIL_TOKEN if ZEPTOMAIL_TOKEN.lower().startswith("zoho-enczapikey")
                         else f"Zoho-enczapikey {ZEPTOMAIL_TOKEN}"
    }
    
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                ZEPTOMAIL_API_URL,
                headers=headers,
                json=payload
            )
        
        if response.status_code == 200:
            logger.info(f"Email sent to {to_email}: {subject}")
            return True
        else:
            logger.error(f"ZeptoMail error {response.status_code}: {response.text}")
            return False
    except Exception as e:
        logger.error(f"ZeptoMail send failed: {e}")
        return False


# ==================== EMAIL TEMPLATES ====================

def email_template_wrapper(title: str, content: str) -> str:
    """Wrap content in strapQ branded email template."""
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
    </head>
    <body style="margin:0;padding:0;background:#f4f6f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
        <div style="max-width:600px;margin:0 auto;padding:24px;">
            <!-- Header -->
            <div style="background:linear-gradient(135deg,#0952b5,#0741a0);border-radius:12px 12px 0 0;padding:24px 32px;text-align:center;">
                <h1 style="color:#fff;margin:0;font-size:24px;font-weight:700;letter-spacing:-0.5px;">strapQ</h1>
                <p style="color:rgba(255,255,255,0.8);margin:4px 0 0;font-size:13px;">Logistics OS</p>
            </div>
            
            <!-- Body -->
            <div style="background:#fff;padding:32px;border-radius:0 0 12px 12px;box-shadow:0 2px 8px rgba(0,0,0,0.06);">
                <h2 style="color:#1a1a2e;margin:0 0 16px;font-size:20px;">{title}</h2>
                {content}
            </div>
            
            <!-- Footer -->
            <div style="text-align:center;padding:16px;color:#888;font-size:12px;">
                <p>© strapQ Logistics OS — Digitising African logistics</p>
                <p style="margin:4px 0 0;">This is a transactional email. You are receiving this because you are a registered provider on strapQ.</p>
            </div>
        </div>
    </body>
    </html>
    """


# ==================== NOTIFICATION MESSAGE TEMPLATES ====================

NOTIFICATION_TEMPLATES = {
    "order_status_change": {
        "title": "Order Update — {tracking_code}",
        "body": "Your order {tracking_code} status changed to {status}.",
        "email_subject": "Order {tracking_code} — Status Update",
    },
    "new_job_available": {
        "title": "New Job Available",
        "body": "A new {order_type} job is available in {city}. Tap to view.",
        "email_subject": "New {order_type} Job in {city}",
    },
    "job_accepted": {
        "title": "Job Accepted",
        "body": "Your order {tracking_code} has been accepted by a driver.",
        "email_subject": "Driver Assigned — Order {tracking_code}",
    },
    "payment_confirmed": {
        "title": "Payment Confirmed",
        "body": "Payment of ₦{amount:,.0f} for order {tracking_code} is confirmed.",
        "email_subject": "Payment Confirmed — ₦{amount:,.0f}",
    },
    "verification_approved": {
        "title": "Verification Approved ✅",
        "body": "Your identity verification has been approved. You're now fully verified on strapQ.",
        "email_subject": "Verification Approved — strapQ",
    },
    "verification_rejected": {
        "title": "Verification Update",
        "body": "Your verification needs attention: {reason}. Please resubmit.",
        "email_subject": "Verification Update — Action Required",
    },
    "price_alert_triggered": {
        "title": "Price Alert 🔔",
        "body": "Storage in {city} dropped to ₦{price:,.0f}/slot — below your ₦{threshold:,.0f} alert.",
        "email_subject": "Price Alert — Storage Deal in {city}",
    },
    "wallet_topup": {
        "title": "Wallet Top-Up",
        "body": "₦{amount:,.0f} has been added to your wallet. Balance: ₦{balance:,.0f}.",
        "email_subject": "Wallet Top-Up — ₦{amount:,.0f}",
    },
    "booking_confirmed": {
        "title": "Booking Confirmed",
        "body": "Your storage booking at {asset_name} for {slots} slots is confirmed.",
        "email_subject": "Storage Booking Confirmed — {asset_name}",
    },
}


def format_template(template_key: str, field: str, **kwargs) -> str:
    """Format a notification template with provided data."""
    template = NOTIFICATION_TEMPLATES.get(template_key, {})
    text = template.get(field, "")
    try:
        return text.format(**kwargs)
    except (KeyError, IndexError):
        return text


# ==================== UNIFIED NOTIFICATION ROUTER ====================

async def notify_user(
    db_session,
    user,
    event_type: str,
    data: Dict[str, Any],
    push_subscriptions: Optional[List] = None
) -> Dict[str, Any]:
    """
    Smart notification router — picks channels based on user type and preferences.
    
    For registered providers (those with vehicle assets): Email (ZeptoMail) + Push
    For everyone else: WhatsApp deep-link + Push
    
    Args:
        db_session: SQLAlchemy async session
        user: User model instance
        event_type: Key from NOTIFICATION_TEMPLATES
        data: Template variables (tracking_code, status, amount, etc.)
        push_subscriptions: Optional list of PushSubscription objects
    
    Returns:
        Dict with results for each channel attempted
    """
    from models import PushSubscription, Asset
    from sqlalchemy import select, and_
    
    results = {"push": False, "email": False, "whatsapp_link": None}
    
    title = format_template(event_type, "title", **data)
    body = format_template(event_type, "body", **data)
    email_subject = format_template(event_type, "email_subject", **data)
    
    preference = getattr(user, "notification_preference", "push_and_whatsapp") or "push_and_whatsapp"
    
    # ── Determine if user is a registered provider (has vehicle assets) ──
    is_registered_provider = False
    if user.active_role in ("provider", "logistics"):
        result = await db_session.execute(
            select(Asset.asset_type).where(
                and_(Asset.owner_id == user.id, Asset.asset_type.in_(VEHICLE_ASSET_TYPES))
            ).limit(1)
        )
        is_registered_provider = result.scalar_one_or_none() is not None
    
    # ── Channel 1: Web Push (always attempted if subscriptions exist) ──
    if "push" in preference:
        try:
            if push_subscriptions is None:
                result = await db_session.execute(
                    select(PushSubscription).where(PushSubscription.user_id == user.id)
                )
                push_subscriptions = result.scalars().all()
            
            # Push sending is handled by the existing pywebpush mechanism in server.py
            # We return the push data for the caller to send
            if push_subscriptions:
                results["push"] = True
                results["push_data"] = {
                    "title": title,
                    "body": body,
                    "subscriptions": [
                        json.loads(sub.subscription_info) if isinstance(sub.subscription_info, str)
                        else sub.subscription_info
                        for sub in push_subscriptions
                    ]
                }
        except Exception as e:
            logger.error(f"Push notification prep failed: {e}")
    
    # ── Channel 2: Email via ZeptoMail (registered providers only) ──
    if is_registered_provider and ("email" in preference):
        html_content = f"""
            <p style="color:#333;line-height:1.6;margin:0 0 16px;">{body}</p>
            <div style="text-align:center;margin:24px 0;">
                <a href="https://app.strapq.com/dashboard" 
                   style="background:#0952b5;color:#fff;padding:12px 32px;border-radius:8px;text-decoration:none;font-weight:600;display:inline-block;">
                    Open strapQ Dashboard
                </a>
            </div>
        """
        html_body = email_template_wrapper(title, html_content)
        email_sent = await send_email(
            to_email=user.email,
            to_name=user.full_name or "Provider",
            subject=email_subject,
            html_body=html_body
        )
        results["email"] = email_sent
    
    # ── Channel 3: WhatsApp deep-link (non-registered-provider users) ──
    # #toggle: skipped until WhatsApp notifications work (config.WHATSAPP_ENABLED)
    from config import WHATSAPP_ENABLED
    if WHATSAPP_ENABLED and not is_registered_provider and ("whatsapp" in preference):
        wa_number = getattr(user, "whatsapp_number", None) or user.phone
        if wa_number:
            wa_message = f"🔔 *{title}*\n\n{body}\n\n— strapQ Logistics"
            results["whatsapp_link"] = generate_whatsapp_link(wa_number, wa_message)
    
    # For registered providers who also want WhatsApp
    if WHATSAPP_ENABLED and is_registered_provider and preference == "push_and_whatsapp":
        wa_number = getattr(user, "whatsapp_number", None) or user.phone
        if wa_number:
            wa_message = f"🔔 *{title}*\n\n{body}\n\n— strapQ Logistics"
            results["whatsapp_link"] = generate_whatsapp_link(wa_number, wa_message)
    
    logger.info(
        f"Notification sent to {user.email} ({event_type}): "
        f"push={results['push']}, email={results['email']}, "
        f"whatsapp={'yes' if results['whatsapp_link'] else 'no'}"
    )
    
    return results


# ==================== CONVENIENCE FUNCTIONS ====================

async def notify_order_status(db_session, user, tracking_code: str, status: str, **extra):
    """Notify user about order status change."""
    return await notify_user(db_session, user, "order_status_change", {
        "tracking_code": tracking_code,
        "status": status,
        **extra
    })


async def notify_new_job(db_session, user, order_type: str, city: str, **extra):
    """Notify driver about new available job."""
    return await notify_user(db_session, user, "new_job_available", {
        "order_type": order_type,
        "city": city,
        **extra
    })


async def notify_payment(db_session, user, tracking_code: str, amount: float, **extra):
    """Notify user about confirmed payment."""
    return await notify_user(db_session, user, "payment_confirmed", {
        "tracking_code": tracking_code,
        "amount": amount,
        **extra
    })


async def notify_verification(db_session, user, approved: bool, reason: str = "", **extra):
    """Notify user about verification status change."""
    event = "verification_approved" if approved else "verification_rejected"
    return await notify_user(db_session, user, event, {
        "reason": reason,
        **extra
    })


async def notify_price_alert(db_session, user, city: str, price: float, threshold: float, **extra):
    """Notify user about triggered price alert."""
    return await notify_user(db_session, user, "price_alert_triggered", {
        "city": city,
        "price": price,
        "threshold": threshold,
        **extra
    })


async def notify_wallet_topup(db_session, user, amount: float, balance: float, **extra):
    """Notify user about wallet top-up."""
    return await notify_user(db_session, user, "wallet_topup", {
        "amount": amount,
        "balance": balance,
        **extra
    })
