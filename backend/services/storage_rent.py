# /app/backend/services/storage_rent.py
# Storage marketplace payments.
#
#   1. A business requests space in an approved listing (monthly or yearly billing).
#   2. The owner accepts → the rent per period is fixed on the request (status "accepted").
#   3. The renter pays from their strapQ wallet (topped up by bank transfer to their
#      Paystack virtual account, or card):  rent  +  strapQ fee (STORAGE_RENTER_FEE_RATE, 3%).
#      The owner's wallet is credited the full rent (withdrawable to their bank).
#      Status → "active"; the exact address and both parties' contacts are shared.
#   4. Renewal: the renter pays again before/after `paid_until`; each payment extends it.
#
# All balance changes use exact money helpers and row locks; every movement is
# recorded as a WalletTransaction (renter debit, owner credit).

from __future__ import annotations

import uuid
from datetime import datetime, timezone, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from models import Asset, StorageRequest, User, WalletTransaction
from services.ledger import lock_user
from services.money import money, add, sub, pct

PERIOD_DAYS = {"monthly": 30, "yearly": 365}
PERIOD_MONTHS = {"monthly": 1, "yearly": 12}
MAX_PERIODS = {"monthly": 24, "yearly": 5}


def fee_rate() -> float:
    from config import STORAGE_RENTER_FEE_RATE
    return float(STORAGE_RENTER_FEE_RATE)


def _utc(dt):
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def monthly_rent(asset: Asset, space_sqm: Optional[float]) -> float:
    """Whole space: price_per_month. Shared: price_per_slot (per m²/month) × m² requested."""
    if asset.rental_mode == "shared_slot":
        sqm = space_sqm or asset.floor_area_sqm or 0
        return money((asset.price_per_slot or 0) * sqm)
    return money(asset.price_per_month or 0)


def rent_for_period(asset: Asset, space_sqm: Optional[float], period: str) -> float:
    return money(monthly_rent(asset, space_sqm) * PERIOD_MONTHS[period])


def quote(r: StorageRequest, periods: int = 1) -> dict:
    """What the renter pays now for `periods` billing periods."""
    period = r.billing_period or "monthly"
    if periods < 1 or periods > MAX_PERIODS[period]:
        raise HTTPException(status_code=422, detail=f"Pay for 1–{MAX_PERIODS[period]} {period} period(s) at a time")
    rate = float(r.platform_fee_rate if r.platform_fee_rate is not None else fee_rate())
    rent = money((r.rent_per_period or 0) * periods)
    fee = pct(rent, rate)
    return {
        "billing_period": period,
        "periods": periods,
        "rent_per_period": money(r.rent_per_period or 0),
        "rent": rent,
        "platform_fee_rate": rate,
        "platform_fee": fee,
        "total": add(rent, fee),
        "currency": "NGN",
    }


def fix_terms_on_accept(r: StorageRequest, asset: Asset) -> None:
    """Called when the owner accepts: lock in the price the renter will pay."""
    period = r.billing_period if r.billing_period in PERIOD_DAYS else "monthly"
    r.billing_period = period
    r.rent_per_period = rent_for_period(asset, r.space_sqm, period)
    r.platform_fee_rate = fee_rate()
    if not r.rent_per_period or r.rent_per_period <= 0:
        raise HTTPException(status_code=409, detail="This listing has no price set — update the listing price before accepting.")


async def pay(db: AsyncSession, r: StorageRequest, renter: User, periods: int = 1) -> dict:
    """Debit renter (rent + fee), credit owner (rent), extend paid_until. Caller commits."""
    if r.status not in ("accepted", "active", "expired"):
        raise HTTPException(status_code=409, detail=f"This request is {r.status} — nothing to pay")
    q = quote(r, periods)
    now = datetime.now(timezone.utc)

    payer = await lock_user(db, renter.id)
    balance = money(payer.wallet_balance or 0)
    if balance < q["total"]:
        raise HTTPException(status_code=402, detail={
            "code": "insufficient_wallet",
            "message": f"Top up ₦{sub(q['total'], balance):,.2f} to pay ₦{q['total']:,.2f} "
                       f"(rent ₦{q['rent']:,.2f} + strapQ fee ₦{q['platform_fee']:,.2f}).",
            "shortfall": sub(q["total"], balance),
            "quote": q,
            "dva_details": {"bank": payer.dva_bank_name, "account_number": payer.dva_account_number,
                            "account_name": payer.dva_account_name},
        })
    owner = await lock_user(db, r.owner_id)
    if owner is None:
        raise HTTPException(status_code=404, detail="Storage owner account not found")

    ref = f"rent_{r.id[:8]}_{uuid.uuid4().hex[:10]}"
    payer.wallet_balance = sub(balance, q["total"])
    db.add(WalletTransaction(
        user_id=payer.id, transaction_type="storage_rent_payment", amount=-q["total"],
        balance_before=balance, balance_after=payer.wallet_balance, reference=ref,
        description=f"Storage rent ({q['periods']} {q['billing_period']}) ₦{q['rent']:,.2f} + strapQ fee ₦{q['platform_fee']:,.2f}",
    ))
    owner_before = money(owner.wallet_balance or 0)
    owner.wallet_balance = add(owner_before, q["rent"])
    db.add(WalletTransaction(
        user_id=owner.id, transaction_type="storage_rent_income", amount=q["rent"],
        balance_before=owner_before, balance_after=owner.wallet_balance, reference=ref,
        description=f"Storage rent received ({q['periods']} {q['billing_period']})",
    ))

    start = max(now, _utc(r.paid_until) or now)
    if r.paid_until is None and r.start_date:
        planned = datetime(r.start_date.year, r.start_date.month, r.start_date.day, tzinfo=timezone.utc)
        start = max(start, planned)
    r.paid_until = start + timedelta(days=PERIOD_DAYS[q["billing_period"]] * q["periods"])
    r.total_rent_paid = add(r.total_rent_paid or 0, q["rent"])
    r.total_fees_paid = add(r.total_fees_paid or 0, q["platform_fee"])
    r.last_paid_at = now
    r.status = "active"
    return {**q, "reference": ref, "paid_until": r.paid_until.isoformat(),
            "wallet_balance": payer.wallet_balance}


def effective_status(r: StorageRequest) -> str:
    """'active' rentals whose paid period has ended read as 'expired' until renewed."""
    paid_until = _utc(r.paid_until) if r.paid_until else None
    if r.status == "active" and paid_until is not None and paid_until < datetime.now(timezone.utc):
        return "expired"
    return r.status

