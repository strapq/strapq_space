"""
Delivery handover codes.

Flow (see models.DeliveryCode):
  1. A carrier is assigned → `issue_codes_for_order` creates one 6-digit code
     per recipient (the recipient account — or the merchant if none — plus an
     email-only recipient when `order.recipient_email` is set).
  2. The recipient views it (`reveal_code`) in-app, by email, or on the
     /confirm/{token} page, and reads it to the driver.
  3. The assigned driver submits it → `verify_and_consume` checks the hash in
     constant time, counts wrong attempts and locks after N.

Codes are never returned to the carrier.
"""
import base64
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import datetime, timezone, timedelta

from cryptography.fernet import Fernet
from fastapi import HTTPException
from sqlalchemy import select, and_, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import SECRET_KEY, DELIVERY_CODE_TTL_HOURS, DELIVERY_CODE_MAX_ATTEMPTS
from models import DeliveryCode, Order, User

logger = logging.getLogger("strapq")

_FERNET = Fernet(base64.urlsafe_b64encode(
    hashlib.sha256(b"strapq-delivery-code:" + SECRET_KEY.encode()).digest()
))


def _utc(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; treat them as UTC."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash(code_id: str, code: str) -> str:
    return hmac.new(SECRET_KEY.encode(), f"{code_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def reveal_code(dc: DeliveryCode) -> str:
    return _FERNET.decrypt(dc.code_encrypted.encode()).decode()


def code_state(dc: DeliveryCode) -> str:
    now = datetime.now(timezone.utc)
    if dc.used_at:
        return "used"
    if dc.revoked_at:
        return "revoked"
    if dc.locked_at:
        return "locked"
    expires = _utc(dc.expires_at)
    if expires is not None and expires <= now:
        return "expired"
    return "active"


def _build(order: Order, *, recipient_user_id=None, recipient_email=None, recipient_name=None) -> tuple[DeliveryCode, str]:
    code = _new_code()
    dc = DeliveryCode(
        id=str(uuid.uuid4()),
        order_id=order.id,
        recipient_user_id=recipient_user_id,
        recipient_email=(recipient_email or None),
        recipient_name=recipient_name,
        attempts=0,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=DELIVERY_CODE_TTL_HOURS),
        code_encrypted=_FERNET.encrypt(code.encode()).decode(),
    )
    dc.code_hash = _hash(dc.id, code)
    return dc, code


async def active_codes(db: AsyncSession, order_id: str, *, for_update: bool = False) -> list[DeliveryCode]:
    q = select(DeliveryCode).where(and_(
        DeliveryCode.order_id == order_id,
        DeliveryCode.used_at.is_(None),
        DeliveryCode.revoked_at.is_(None),
    ))
    if for_update:
        q = q.with_for_update()
    return list((await db.execute(q)).scalars().all())


async def issue_codes_for_order(db: AsyncSession, order: Order, *, reissue: bool = False) -> list[tuple[DeliveryCode, str]]:
    """
    Create codes for every recipient of the order (no commit — caller commits,
    then calls `send_code_emails`). If codes already exist and reissue=False,
    nothing is created.
    """
    existing = await active_codes(db, order.id, for_update=True)
    if existing and not reissue:
        return []
    now = datetime.now(timezone.utc)
    for dc in existing:
        dc.revoked_at = now

    account_id = order.recipient_user_id or order.merchant_id
    account = await db.get(User, account_id) if account_id else None
    issued = [_build(
        order,
        recipient_user_id=account_id,
        recipient_email=account.email if account else None,
        recipient_name=account.full_name if account else None,
    )]
    extra_email = (order.recipient_email or "").strip().lower()
    if extra_email and (not account or (account.email or "").lower() != extra_email):
        issued.append(_build(
            order,
            recipient_email=extra_email,
            recipient_name=order.off_platform_recipient_name,
        ))
    for dc, _ in issued:
        db.add(dc)
    return issued


async def external_code(db: AsyncSession, order: Order) -> DeliveryCode | None:
    """The code shown on the public /confirm/{token} page (email/off-platform recipient first)."""
    codes = [c for c in await active_codes(db, order.id) if code_state(c) == "active"]
    codes.sort(key=lambda c: (c.recipient_user_id is not None, _utc(c.created_at) or datetime.min.replace(tzinfo=timezone.utc)))
    return codes[0] if codes else None


async def verify_and_consume(db: AsyncSession, order_id: str, code: str) -> DeliveryCode:
    """
    Check `code` against the order's active codes. On success marks it used
    (caller commits together with the delivery). On failure increments
    attempts, locks at the limit, COMMITS the attempt count, and raises.
    """
    code = (code or "").strip()
    codes = await active_codes(db, order_id, for_update=True)
    if not codes:
        raise HTTPException(status_code=409, detail="No delivery code has been issued for this order yet")

    live = [c for c in codes if code_state(c) == "active"]
    if not live:
        if any(code_state(c) == "locked" for c in codes):
            raise HTTPException(status_code=423, detail="Delivery code locked after too many wrong attempts. Ask the merchant to reissue it.")
        raise HTTPException(status_code=410, detail="Delivery code expired. Ask the merchant to reissue it.")

    now = datetime.now(timezone.utc)
    if code.isdigit() and len(code) == 6:
        for dc in live:
            if hmac.compare_digest(_hash(dc.id, code), dc.code_hash):
                dc.used_at = now
                # other recipients' codes for this order are no longer needed
                await db.execute(
                    update(DeliveryCode)
                    .where(and_(DeliveryCode.order_id == order_id, DeliveryCode.id != dc.id,
                                DeliveryCode.used_at.is_(None), DeliveryCode.revoked_at.is_(None)))
                    .values(revoked_at=now)
                    .execution_options(synchronize_session=False)
                )
                return dc

    # Wrong code: attempts are counted per order (across all its live codes)
    remaining = DELIVERY_CODE_MAX_ATTEMPTS
    for dc in live:
        dc.attempts = (dc.attempts or 0) + 1
        if dc.attempts >= DELIVERY_CODE_MAX_ATTEMPTS:
            dc.locked_at = now
        remaining = min(remaining, DELIVERY_CODE_MAX_ATTEMPTS - dc.attempts)
    await db.commit()
    if remaining <= 0:
        raise HTTPException(status_code=423, detail="Wrong code. The delivery code is now locked — ask the merchant to reissue it.")
    raise HTTPException(status_code=400, detail=f"Wrong code. {remaining} attempt(s) left.")


def _track_link(order) -> str:
    """Public tracking page (status, no exact GPS) — for recipients reached by email only."""
    from config import FRONTEND_URL
    return f"{(FRONTEND_URL or 'https://strapq.com').rstrip('/')}/track/{order.tracking_code}"


async def send_code_emails(order: Order, issued: list[tuple[DeliveryCode, str]], db: AsyncSession | None = None) -> None:
    """Best-effort email of freshly issued codes (after commit).

    With `db`, on-platform recipients also get an in-app notification pointing to
    where the code is shown. The code itself is never put in a notification.
    """
    from notifications import send_email, email_template_wrapper

    if db is not None:
        from dependencies import notify_user
        for dc, _ in issued:
            if not dc.recipient_user_id:
                continue
            is_sender = dc.recipient_user_id == order.merchant_id
            try:
                await notify_user(
                    dc.recipient_user_id, "Your delivery code is ready",
                    f"A driver is on the way with {order.tracking_code}. Open strapQ to see your code - "
                    f"only give it to the driver after you have your items.",
                    f"/orders/{order.id}" if is_sender else "/dashboard", db,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"Delivery code in-app notify failed for order {order.id}: {exc}")

    for dc, code in issued:
        if not dc.recipient_email:
            continue
        html = email_template_wrapper(
            "Your delivery code",
            f"<p>Your strapQ delivery <b>{order.tracking_code}</b> is on its way.</p>"
            f"<p>When the driver arrives, give them this code to confirm you received it:</p>"
            f"<p style='font-size:28px;letter-spacing:6px;font-weight:bold'>{code}</p>"
            f"<p>Only share it once you have the items. It expires in {DELIVERY_CODE_TTL_HOURS} hours.</p>"
            f"<p><a href='{_track_link(order)}'>Track this delivery</a></p>",
        )
        try:
            await send_email(dc.recipient_email, dc.recipient_name or "", f"Delivery code for {order.tracking_code}", html)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Delivery code email failed for order {order.id}: {exc}")
