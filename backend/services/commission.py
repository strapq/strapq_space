# /app/backend/services/commission.py
# DVA creation, wallet checks, and commission deduction logic.
#
# Commission (2% of the delivery fee) is taken from the driver's wallet when they
# ACCEPT a job (services.job_claim.claim_order) and refunded if the job is released
# or cancelled before pickup (refund_commission). complete_delivery() calls
# deduct_commission() again as a safety net — it is idempotent.

import hashlib
import hmac
import logging
import uuid
from datetime import datetime, timezone, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import PAYSTACK_SECRET_KEY, DRIVER_MIN_WALLET_BALANCE, PAYSTACK_DVA_BANK
from models import User, Order, WalletTransaction
from dependencies import notify_user
from services.money import pct, add, sub, money

COMMISSION_RATE = 0.02  # StrapQ's 2% commission on the delivery fee

logger = logging.getLogger("strapq")


def require_wallet_email(user) -> None:
    """Wallets (Paystack dedicated account, top-ups, card payments) need a real email on the account.
    Phone-only accounts (personal senders / unregistered businesses) add one in their profile first."""
    if not getattr(user, "email", None):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail={
            "code": "email_required",
            "message": "Add an email address in your profile to set up your strapQ wallet.",
        })


def required_wallet_balance(delivery_fee) -> float:
    """Balance an independent driver must hold to accept (or be offered) a job:
    the platform minimum (DRIVER_MIN_WALLET_BALANCE, ₦100) or the 2% commission,
    whichever is higher."""
    return max(float(DRIVER_MIN_WALLET_BALANCE), pct(delivery_fee or 0, COMMISSION_RATE))


def is_independent_wallet(user: User) -> bool:
    """True when the user's own wallet funds jobs with no debt allowance
    (independent drivers). Managed drivers use the company wallet and providers
    may run a debt — both keep their existing rules."""
    if user.driver_type == "managed" and user.company_id:
        return False
    return (user.max_debt_allowed or 0) <= 0


async def create_dva_for_user(user: User, db: AsyncSession):
    require_wallet_email(user)
    """
    Create a Paystack Dedicated Virtual Account (DVA) for a user — a personal bank
    account number; every transfer into it tops up their strapQ wallet (webhook).

    Steps:
    1. Create the Paystack customer (reused if an earlier attempt got that far)
    2. Create the DVA — Paystack returns a unique bank account number
    3. Store the DVA details on the user record

    All DVA deposits settle to strapQ's Paystack balance (de-facto escrow);
    the user's wallet_balance is an internal ledger. Safe to call repeatedly.
    """
    if user.dva_account_number:
        return  # already has a virtual account
    if not PAYSTACK_SECRET_KEY:
        raise Exception("PAYSTACK_SECRET_KEY is not configured")

    headers = {"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
    async with httpx.AsyncClient(timeout=15.0) as client:
        # Legal names from KYC (as on NIN) beat the display name — banks match on them
        names = (user.full_name or "").split()
        first = (user.legal_first_name or (names[0] if names else "")).strip()
        last = (user.legal_last_name or " ".join(names[1:])).strip()
        customer_code = user.paystack_customer_code
        if not customer_code:
            customer_resp = await client.post("https://api.paystack.co/customer", headers=headers, json={
                "email": user.email,
                "first_name": first,
                "last_name": last,
                "phone": user.phone,
            })
            customer_data = customer_resp.json()
            if not customer_data.get("status"):
                raise Exception(f"Paystack customer creation failed: {customer_data.get('message')}")
            customer_code = customer_data["data"]["customer_code"]
            user.paystack_customer_code = customer_code
            await db.commit()

        # Paystack customer identification (BVN + payout bank), when the driver gave them in KYC.
        # Async on Paystack's side (customeridentification.* webhook); best-effort here.
        if user.bvn and user.bank_account_number and user.bank_code:
            try:
                await client.post(f"https://api.paystack.co/customer/{customer_code}/identification",
                                  headers=headers, json={
                    "country": "NG", "type": "bank_account", "account_number": user.bank_account_number,
                    "bvn": user.bvn, "bank_code": user.bank_code, "first_name": first, "last_name": last,
                })
            except Exception as e:  # noqa: BLE001
                logger.warning(f"Paystack identification failed for {user.id}: {e}")

        dva_resp = await client.post("https://api.paystack.co/dedicated_account", headers=headers, json={
            "customer": customer_code,
            # wema-bank / titan-paystack in live mode; "test-bank" with test keys
            "preferred_bank": PAYSTACK_DVA_BANK,
        })
        dva_data = dva_resp.json()
        if not dva_data.get("status"):
            raise Exception(f"DVA creation failed: {dva_data.get('message')}")

        account_data = dva_data["data"]
        user.paystack_dva_id = str(account_data.get("id", ""))
        user.dva_bank_name = (account_data.get("bank") or {}).get("name", "Wema Bank")
        user.dva_account_number = account_data.get("account_number", "")
        user.dva_account_name = account_data.get("account_name", f"StrapQ/{user.full_name}")
        await db.commit()
        logger.info(f"DVA created for user {user.id}: {user.dva_bank_name} {user.dva_account_number}")


async def check_wallet_for_job(user: User, delivery_fee: float, db: AsyncSession) -> dict:
    """
    Check if a driver/provider's wallet can cover StrapQ's commission.

    Rules:
    - Independent drivers: wallet_balance >= max(DRIVER_MIN_WALLET_BALANCE, commission). No debt.
    - Logistics providers: can go into debt up to ₦2,000.
    - Managed drivers: uses provider's master wallet.

    Returns: {"allowed": bool, "message": str, "via_debt": bool, "commission": float}
    """
    commission = pct(delivery_fee, COMMISSION_RATE)  # 2% commission

    # Determine wallet owner
    wallet_owner = user
    if user.driver_type == "managed" and user.company_id:
        wallet_owner = await db.get(User, user.company_id)
        if not wallet_owner:
            return {"allowed": False, "message": "Provider account not found", "commission": commission}

    # Check if debt-blocked
    if wallet_owner.debt_blocked:
        return {
            "allowed": False,
            "message": f"Wallet is blocked due to outstanding debt of ₦{wallet_owner.current_debt:,.2f}. Top up to continue.",
            "commission": commission,
            "dva_details": {
                "bank": wallet_owner.dva_bank_name,
                "account_number": wallet_owner.dva_account_number,
                "account_name": wallet_owner.dva_account_name,
            }
        }

    balance = wallet_owner.wallet_balance or 0

    # Independent driver — no debt: must hold the platform minimum AND cover the commission
    if wallet_owner is user and is_independent_wallet(user):
        required = required_wallet_balance(delivery_fee)
        if balance >= required:
            return {"allowed": True, "commission": commission, "via_debt": False}
        shortfall = sub(required, balance)
        return {
            "allowed": False,
            "message": (f"Keep at least ₦{required:,.0f} in your wallet to accept this job "
                        f"(minimum ₦{DRIVER_MIN_WALLET_BALANCE:,.0f}; strapQ commission ₦{commission:,.2f}). "
                        f"Top up ₦{shortfall:,.2f}."),
            "commission": commission,
            "required_balance": required,
            "shortfall": shortfall,
            "dva_details": {
                "bank": wallet_owner.dva_bank_name,
                "account_number": wallet_owner.dva_account_number,
                "account_name": wallet_owner.dva_account_name,
            }
        }

    # Sufficient balance?
    if balance >= commission:
        return {"allowed": True, "commission": commission, "via_debt": False}

    # Insufficient — check debt allowance (only for providers)
    if wallet_owner.max_debt_allowed > 0:
        potential_debt = wallet_owner.current_debt + (commission - wallet_owner.wallet_balance)
        if potential_debt <= wallet_owner.max_debt_allowed:
            return {"allowed": True, "commission": commission, "via_debt": True}
        else:
            return {
                "allowed": False,
                "message": f"Debt limit (₦{wallet_owner.max_debt_allowed:,.0f}) would be exceeded. "
                           f"Current debt: ₦{wallet_owner.current_debt:,.2f}. Top up your wallet.",
                "commission": commission,
                "dva_details": {
                    "bank": wallet_owner.dva_bank_name,
                    "account_number": wallet_owner.dva_account_number,
                    "account_name": wallet_owner.dva_account_name,
                }
            }

    # Independent driver — no debt, must top up
    shortfall = commission - wallet_owner.wallet_balance
    return {
        "allowed": False,
        "message": f"Top up ₦{shortfall:,.2f} to accept this job. Commission: ₦{commission:,.2f}",
        "commission": commission,
        "dva_details": {
            "bank": wallet_owner.dva_bank_name,
            "account_number": wallet_owner.dva_account_number,
            "account_name": wallet_owner.dva_account_name,
        }
    }


async def deduct_commission(order: Order, db: AsyncSession, *, commit: bool = True) -> dict:
    """
    Deduct StrapQ's 2% commission from the driver/provider wallet.
    Called when a driver accepts the job (services.job_claim); refunded via
    refund_commission() if released/cancelled before pickup.

    Idempotent: the order row is locked (SELECT … FOR UPDATE) and
    `commission_deducted` is re-checked under the lock, so concurrent or
    repeated calls charge at most once. Pass commit=False to make the
    deduction part of the caller's transaction.

    Sets settlement_deadline = now + 7 days for withdrawal window.
    """
    # Flush the caller's pending changes first (e.g. status='delivered'): the app's
    # sessions run with autoflush=False, and the populate_existing reload below would
    # otherwise silently overwrite those unsaved attributes with the old DB values.
    await db.flush()
    order = (await db.execute(
        select(Order).where(Order.id == order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one()

    if order.commission_deducted:
        return {"status": "already_deducted", "amount": order.commission_amount or 0}

    delivery_amount = order.delivery_fee or order.total_price or 0
    commission = pct(delivery_amount, COMMISSION_RATE)

    if commission <= 0:
        return {"status": "no_commission", "amount": 0}

    # Determine wallet owner
    wallet_owner_id = None
    if order.assigned_driver_id:
        driver = await db.get(User, order.assigned_driver_id)
        if driver and driver.driver_type == "managed" and driver.company_id:
            wallet_owner_id = driver.company_id
        elif driver:
            wallet_owner_id = driver.id
    elif order.assigned_partner_id:
        wallet_owner_id = order.assigned_partner_id

    wallet_owner = None
    if wallet_owner_id:
        wallet_owner = (await db.execute(
            select(User).where(User.id == wallet_owner_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )).scalar_one_or_none()

    if not wallet_owner:
        return {"status": "error", "message": "No wallet owner found"}

    # Deduct commission
    result = {"status": "success", "amount": commission, "wallet_owner_id": wallet_owner.id}
    balance = wallet_owner.wallet_balance or 0

    if balance >= commission:
        wallet_owner.wallet_balance = sub(balance, commission)
        settlement_status = "settled"
    else:
        deficit = sub(commission, balance)
        wallet_owner.wallet_balance = 0
        wallet_owner.current_debt = add(wallet_owner.current_debt, deficit)
        wallet_owner.last_debt_at = datetime.now(timezone.utc)

        if wallet_owner.current_debt >= (wallet_owner.max_debt_allowed or 0):
            wallet_owner.debt_blocked = True

        result["debt_created"] = deficit
        settlement_status = "pending"  # outstanding debt — flagged overdue after the deadline

    # Log commission transaction
    tx = WalletTransaction(
        user_id=wallet_owner.id,
        transaction_type="commission_deduct",
        amount=-commission,
        balance_after=wallet_owner.wallet_balance,
        description=f"StrapQ commission (2%) on order {order.tracking_code} "
                    f"(delivery fee: ₦{delivery_amount:,.2f})",
        balance_before=balance,
        order_id=order.id,
        # unique per charge: an order can be charged again after a pre-pickup refund
        reference=f"comm_{order.id}_{uuid.uuid4().hex[:8]}",
    )
    db.add(tx)

    # Update order commission fields
    now = datetime.now(timezone.utc)
    order.commission_amount = commission
    order.commission_rate = COMMISSION_RATE
    order.commission_deducted = True
    order.commission_deducted_at = now
    order.commission_wallet_id = wallet_owner.id

    # Set settlement deadline
    order.settlement_deadline = now + timedelta(days=7)
    order.settlement_status = settlement_status

    if commit:
        await db.commit()

    logger.info(f"Commission deducted: ₦{commission:.2f} from {wallet_owner.id} for order {order.tracking_code}")
    return result


async def refund_commission(order: Order, db: AsyncSession, *, reason: str, commit: bool = False) -> dict:
    """
    Give back the commission charged at job acceptance when the job is released or
    cancelled BEFORE pickup. Clears the order's commission fields so the next driver
    who accepts is charged afresh. Idempotent (no-op if nothing was charged).
    """
    await db.flush()
    order = (await db.execute(
        select(Order).where(Order.id == order.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one()
    if not order.commission_deducted or not order.commission_wallet_id:
        return {"status": "nothing_to_refund", "amount": 0}

    amount = money(order.commission_amount or 0)
    owner = (await db.execute(
        select(User).where(User.id == order.commission_wallet_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()
    if owner and amount > 0:
        # If the charge had created debt, cancel that debt first, then credit the rest
        debt = money(owner.current_debt or 0)
        from_debt = min(debt, amount)
        owner.current_debt = sub(debt, from_debt)
        if owner.debt_blocked and (owner.current_debt <= 0 or owner.current_debt < (owner.max_debt_allowed or 0)):
            owner.debt_blocked = False
        before = money(owner.wallet_balance or 0)
        owner.wallet_balance = add(before, sub(amount, from_debt))
        db.add(WalletTransaction(
            user_id=owner.id,
            transaction_type="commission_refund",
            amount=amount,
            balance_before=before,
            balance_after=owner.wallet_balance,
            description=f"Commission refunded for {order.tracking_code} ({reason})",
            reference=f"comm_refund_{order.id}_{uuid.uuid4().hex[:8]}",
            order_id=order.id,
        ))

    order.commission_deducted = False
    order.commission_amount = 0
    order.commission_deducted_at = None
    order.commission_wallet_id = None
    order.settlement_status = "pending"
    order.settlement_deadline = None
    if commit:
        await db.commit()
    logger.info(f"Commission ₦{amount:.2f} refunded for order {order.tracking_code}: {reason}")
    return {"status": "refunded", "amount": amount}
