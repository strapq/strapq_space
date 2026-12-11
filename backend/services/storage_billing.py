# /app/backend/services/storage_billing.py
# Storage listing subscription rules (launch Phase 1).
#
#   - Listing a space is free.
#   - The first customer a listing accepts is free; it starts a free month.
#   - Accepting any later customer (a 2nd customer inside the free month, or any
#     customer after it) needs an active paid month for that listing:
#       ₦5,000 / month  warehouse-class (warehouse, cold storage, fulfilment centre)
#       ₦2,000 / month  smaller spaces (mini store / dark store, mini storage)
#     charged from the owner's strapQ wallet when they accept (or renew early).
#   - A paid month covers every customer accepted within it.

import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import (
    STORAGE_SUB_FEE_LARGE, STORAGE_SUB_FEE_SMALL, STORAGE_SUB_PERIOD_DAYS, STORAGE_FREE_PERIOD_DAYS,
)
from models import Asset, StorageSubscription, WalletTransaction
from services.money import money, sub
from services.ledger import lock_user

LARGE_TYPES = ("warehouse", "cold_storage", "fulfillment_centre")
SMALL_TYPES = ("dark_store", "mini_storage")
STORAGE_TYPES = LARGE_TYPES + SMALL_TYPES

TYPE_LABELS = {
    "warehouse": "Warehouse",
    "cold_storage": "Cold storage",
    "fulfillment_centre": "Fulfilment centre",
    "dark_store": "Mini store",
    "mini_storage": "Mini storage",
}


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def tier_for(asset_type: str) -> str:
    return "large" if asset_type in LARGE_TYPES else "small"


def monthly_fee(asset_type: str) -> float:
    return money(STORAGE_SUB_FEE_LARGE if tier_for(asset_type) == "large" else STORAGE_SUB_FEE_SMALL)


def fee_table() -> list[dict]:
    return [{"asset_type": t, "label": TYPE_LABELS[t], "tier": tier_for(t), "monthly_fee": monthly_fee(t)}
            for t in STORAGE_TYPES]


async def get_subscription(db: AsyncSession, asset: Asset, *, for_update: bool = False,
                           create: bool = True) -> Optional[StorageSubscription]:
    q = select(StorageSubscription).where(StorageSubscription.asset_id == asset.id)
    if for_update:
        q = q.with_for_update()
    s = (await db.execute(q)).scalar_one_or_none()
    if s is None and create:
        s = StorageSubscription(id=str(uuid.uuid4()), asset_id=asset.id, owner_id=asset.owner_id, total_paid=0)
        db.add(s)
        await db.flush()
    return s


def state_of(s: Optional[StorageSubscription], asset_type: str) -> dict:
    """Serializable billing state for one listing."""
    now = _now()
    fee = monthly_fee(asset_type)
    first = _utc(s.first_customer_at) if s else None
    free_until = _utc(s.free_until) if s else None
    paid_until = _utc(s.paid_until) if s else None

    if paid_until and paid_until > now:
        status = "active"
    elif first is None:
        status = "free"            # no customer yet — first acceptance is free
    elif free_until and free_until > now:
        status = "trial"           # first customer's free month; new customers need a paid month
    else:
        status = "due"             # free month over — pay to accept customers
    return {
        "status": status,
        "monthly_fee": fee,
        "tier": tier_for(asset_type),
        "first_customer_at": first.isoformat() if first else None,
        "free_until": free_until.isoformat() if free_until else None,
        "paid_until": paid_until.isoformat() if paid_until else None,
        "next_accept_requires_payment": status in ("trial", "due"),
        "next_accept_fee": fee if status in ("trial", "due") else 0,
        "total_paid": money((s.total_paid if s else 0) or 0),
    }


async def _charge(db: AsyncSession, asset: Asset, s: StorageSubscription, *, reason: str) -> float:
    """Debit one month from the owner's wallet and extend paid_until (no commit)."""
    fee = monthly_fee(asset.asset_type)
    owner = await lock_user(db, asset.owner_id)
    balance = (owner.wallet_balance or 0) if owner else 0
    if owner is None or balance < fee:
        raise HTTPException(status_code=402, detail={
            "code": "subscription_required",
            "monthly_fee": fee,
            "balance": money(balance),
            "shortfall": money(max(0, fee - balance)),
            "message": (f"Accepting more customers on this listing needs the ₦{fee:,.0f}/month subscription. "
                        f"Top up your wallet with ₦{max(0, fee - balance):,.0f} to continue."),
        })
    now = _now()
    before = balance
    owner.wallet_balance = sub(before, fee)
    start = max(now, _utc(s.paid_until) or now)
    s.paid_until = start + timedelta(days=STORAGE_SUB_PERIOD_DAYS)
    s.last_fee = fee
    s.last_paid_at = now
    s.total_paid = money((s.total_paid or 0) + fee)
    db.add(WalletTransaction(
        user_id=owner.id,
        transaction_type="storage_subscription",
        amount=-fee,
        balance_before=before,
        balance_after=owner.wallet_balance,
        description=f"Storage subscription — {asset.name} ({reason})",
        reference=f"stsub_{uuid.uuid4().hex}",
        status="success",
    ))
    return fee


async def charge_for_acceptance(db: AsyncSession, asset: Asset) -> float:
    """Apply the rules when the owner accepts a customer. Returns the amount charged (0 if free).
    Raises 402 subscription_required if the wallet can't cover a due month. No commit."""
    s = await get_subscription(db, asset, for_update=True)
    now = _now()
    if s.first_customer_at is None:
        s.first_customer_at = now
        s.free_until = now + timedelta(days=STORAGE_FREE_PERIOD_DAYS)
        return 0.0
    paid_until = _utc(s.paid_until)
    if paid_until is not None and paid_until > now:
        return 0.0
    return await _charge(db, asset, s, reason="new customer")


async def renew(db: AsyncSession, asset: Asset) -> float:
    """Owner pays a month in advance (extends from the current paid_until). No commit."""
    s = await get_subscription(db, asset, for_update=True)
    return await _charge(db, asset, s, reason="renewal")

