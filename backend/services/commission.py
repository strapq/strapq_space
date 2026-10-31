# /app/backend/services/commission.py
# DVA creation, wallet checks, and commission deduction logic.

import hashlib
import hmac
import logging
from datetime import datetime, timezone, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import PAYSTACK_SECRET_KEY
from models import User, Order, WalletTransaction
from dependencies import notify_user
from services.money import pct, add, sub

COMMISSION_RATE = 0.02  # StrapQ's 2% commission on the delivery fee

logger = logging.getLogger("strapq")


async def create_dva_for_user(user: User, db: AsyncSession):
    """
    Create a Paystack Dedicated Virtual Account for a driver or logistics provider.

    Steps:
    1. Create Paystack Customer (if not exists)
    2. Create DVA — Paystack returns a unique bank account number
    3. Store DVA details on the user record

    All DVA deposits settle to StrapQ's Paystack balance (de-facto escrow).
    The user's wallet_balance is an internal ledger.
    """
    if user.paystack_customer_code:
        return  # Already has a customer

    async with httpx.AsyncClient(timeout=15.0) as client:
        # Step 1: Create Paystack Customer
        customer_resp = await client.post(
            "https://api.paystack.co/customer",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"},
            json={
                "email": user.email,
                "first_name": user.full_name.split()[0] if user.full_name else "",
                "last_name": " ".join(user.full_name.split()[1:]) if user.full_name else "",
                "phone": user.phone,
            }
        )
        customer_data = customer_resp.json()
        if not customer_data.get("status"):
            raise Exception(f"Paystack customer creation failed: {customer_data.get('message')}")

        customer_code = customer_data["data"]["customer_code"]

        # Step 2: Create DVA
        dva_resp = await client.post(
            "https://api.paystack.co/dedicated_account",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"},
            json={
                "customer": customer_code,
                "preferred_bank": "wema-bank",
            }
        )
        dva_data = dva_resp.json()
        if not dva_data.get("status"):
            user.paystack_customer_code = customer_code
            await db.commit()
            raise Exception(f"DVA creation failed: {dva_data.get('message')}")

        account_data = dva_data["data"]

        # Step 3: Store DVA details on user
        user.paystack_customer_code = customer_code
        user.paystack_dva_id = str(account_data.get("id", ""))
        user.dva_bank_name = account_data.get("bank", {}).get("name", "Wema Bank")
        user.dva_account_number = account_data.get("account_number", "")
        user.dva_account_name = account_data.get("account_name", f"StrapQ/{user.full_name}")

        await db.commit()
        logger.info(f"DVA created for user {user.id}: {user.dva_bank_name} {user.dva_account_number}")


async def check_wallet_for_job(user: User, delivery_fee: float, db: AsyncSession) -> dict:
    """
    Check if a driver/provider's wallet can cover StrapQ's commission.

    Rules:
    - Independent drivers: wallet_balance >= commission. No debt.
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

    # Sufficient balance?
    if wallet_owner.wallet_balance >= commission:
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
    Called after delivery confirmation.

    Idempotent: the order row is locked (SELECT … FOR UPDATE) and
    `commission_deducted` is re-checked under the lock, so concurrent or
    repeated calls charge at most once. Pass commit=False to make the
    deduction part of the caller's transaction.

    Sets settlement_deadline = now + 7 days for withdrawal window.
    """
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
        reference=f"comm_{order.id}"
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
