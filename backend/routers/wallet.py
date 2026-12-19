# /app/backend/routers/wallet.py
# Auto-extracted from server.py — Wallet endpoints

from fastapi import APIRouter, HTTPException, Depends, Query, Header, Request
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
from sqlalchemy import select, update, delete, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from database import get_db
from models import (
    User, Asset, Order, APIKey, Payment, PushSubscription, MobileDevice,
    OrderLocation, LogisticsPartner, PartnerConnection, WalletTransaction,
    StorageBooking, AssetType, AssetStatus, OrderStatus, OrderType,
    TrustTier, PricingModel, RoutingPriority, DeliveryCostBearer,
    PriceAlert, EcommerceIntegration, EcommerceVendor, EcommerceOrder,
    ChatMessage, DeliveryConfirmToken, AssetDocument, IoTSensorReading,
    AssetStaff, PriceNegotiation,
    DeliverySchedule, ScheduleBooking
)
from dependencies import (
    get_current_user, verify_api_key, build_user_response,
    create_access_token, hash_password, verify_password,
    generate_tracking_code, generate_api_key_value, generate_slug,
    calculate_distance, calculate_storage_slots,
    get_slot_reference, notify_user,
    SLOT_MATRIX, VISUAL_PROXY_OPTIONS
)
from dependencies import Actor, as_actor, require_permission
from schemas import *
from config import (
    SECRET_KEY, ALGORITHM, ACCESS_TOKEN_EXPIRE_HOURS,
    PAYSTACK_SECRET_KEY, PAYSTACK_PUBLIC_KEY,
    VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, VAPID_SUBJECT,
    logger
)
from services.trust_tier import (
    evaluate_trust_tier, get_user_stats, compute_tier_for_role,
    TIER_ORDER, TIER_LABELS, TIER_COLOURS
)
from services.commission import (
    create_dva_for_user, check_wallet_for_job, deduct_commission
)

import os
import uuid
import httpx
import hashlib
import hmac
import json

from services.money import sub, money, to_kobo
from services.ledger import (
    complete_payment, credit_dva_deposit, settle_withdrawal, lock_user
)
from config import DRIVER_MIN_WALLET_BALANCE
from services.commission import require_wallet_email

router = APIRouter(tags=['Wallet'])


def _reserve_balance(u) -> float:
    """Balance that must stay in the wallet (not withdrawable).
    Independent drivers keep the platform minimum needed to accept jobs
    (DRIVER_MIN_WALLET_BALANCE, ₦100) — older driver accounts stored ₦300."""
    if (u.wallet_type or "") == "dva_independent":
        return float(DRIVER_MIN_WALLET_BALANCE)
    return u.min_wallet_balance or 0

# ==================== WALLET ENDPOINTS ====================

@router.get("/api/wallet")
async def get_wallet(
    actor: Actor = Depends(require_permission("wallet:view")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner
    """Get wallet balance and transactions"""
    
    result = await db.execute(
        select(WalletTransaction).where(WalletTransaction.user_id == user.id)
        .order_by(WalletTransaction.created_at.desc()).limit(20)
    )
    transactions = result.scalars().all()
    
    balance = user.wallet_balance or 0
    min_balance = _reserve_balance(user)
    return {
        "balance": balance,
        "available_balance": max(0, sub(balance, min_balance)),
        "min_wallet_balance": min_balance,
        "current_debt": user.current_debt or 0,
        "debt_blocked": bool(user.debt_blocked),
        "wallet_type": user.wallet_type or "standard",
        "dva_details": {
            "bank_name": user.dva_bank_name,
            "account_number": user.dva_account_number,
            "account_name": user.dva_account_name,
        } if user.dva_account_number else None,
        "bank_details": {
            "bank_name": user.bank_name,
            "bank_code": user.bank_code,
            "account_number": user.bank_account_number,
            "account_name": user.bank_account_name,
        } if user.bank_account_number else None,
        "transactions": [{
            "id": t.id,
            "type": t.transaction_type,
            "amount": t.amount,
            "balance_after": t.balance_after,
            "description": t.description,
            "status": t.status,
            "reference": t.reference,
            "created_at": t.created_at.isoformat() if t.created_at else None
        } for t in transactions]
    }

@router.post("/api/wallet/dva")
async def create_or_retry_dva(
    actor: Actor = Depends(require_permission("wallet:view")),
    db: AsyncSession = Depends(get_db)
):
    """Create (or retry creating) your Paystack Dedicated Virtual Account — a personal
    bank account number that tops up your strapQ wallet whenever you transfer to it."""
    user = as_actor(actor).owner
    if not user.dva_account_number:
        require_wallet_email(user)          # 400 with a clear message (no email → no wallet)
        try:
            await create_dva_for_user(user, db)
        except Exception as e:
            logger.warning(f"DVA creation failed for {user.id}: {e}")
            raise HTTPException(status_code=502, detail="We couldn't create your account number right now. "
                                                        "Please try again shortly, or top up by card.")
    return {
        "bank_name": user.dva_bank_name,
        "account_number": user.dva_account_number,
        "account_name": user.dva_account_name,
    }


@router.post("/api/wallet/topup")
async def initiate_wallet_topup(
    topup: WalletTopupRequest,
    actor: Actor = Depends(require_permission("wallet:view")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner
    """Initiate wallet top-up via Paystack"""
    
    if topup.amount < 100:
        raise HTTPException(status_code=400, detail="Minimum top-up is 100")
    
    require_wallet_email(user)
    reference = f"wal_{uuid.uuid4().hex[:12]}"
    
    # Create payment record
    payment = Payment(
        user_id=user.id,
        reference=reference,
        amount=topup.amount,
        payment_type="wallet_topup"
    )
    db.add(payment)
    await db.commit()
    
    # Initialize Paystack transaction
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.paystack.co/transaction/initialize",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"},
            json={
                "email": user.email,
                "amount": to_kobo(topup.amount),
                "reference": reference,
                "callback_url": f"{os.environ.get('FRONTEND_URL', '')}/wallet/callback"
            }
        )
        data = response.json()
    
    if not data.get("status"):
        raise HTTPException(status_code=400, detail="Payment initialization failed")
    
    return {
        "authorization_url": data["data"]["authorization_url"],
        "reference": reference,
        "amount": topup.amount
    }

@router.get("/api/wallet/verify/{reference}")
async def verify_wallet_topup(
    reference: str,
    actor: Actor = Depends(require_permission("wallet:view")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner
    """Verify wallet top-up payment"""
    
    payment_result = await db.execute(
        select(Payment).where(and_(
            Payment.reference == reference,
            Payment.user_id == user.id
        ))
    )
    payment = payment_result.scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")
    
    if payment.status == "success":
        return {"status": "success", "message": "Already verified", "balance": user.wallet_balance}
    
    # Verify with Paystack
    async with httpx.AsyncClient(timeout=15.0) as client:
        response = await client.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
        )
        data = response.json()
    
    # P0-3: credit through the idempotent ledger — Paystack's amount is authoritative,
    # and a concurrent webhook for the same reference cannot double-credit.
    outcome = await complete_payment(db, reference, data.get("data") or {}, source="verify")
    if outcome["status"] in ("success", "already_processed"):
        balance = (await db.execute(
            select(User.wallet_balance).where(User.id == user.id)
        )).scalar_one()
        return {"status": "success", "balance": balance}
    if outcome["status"] == "amount_mismatch":
        raise HTTPException(
            status_code=400,
            detail="Amount paid does not match the top-up amount. Please contact support."
        )
    
    return {"status": "pending", "message": "Payment not yet confirmed"}


# ==================== DVA & COMMISSION SYSTEM ====================

@router.post("/api/webhooks/paystack")
async def paystack_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Handle Paystack webhook events.
    
    Key events:
    - charge.success: DVA deposit received → credit wallet, recover debt;
                      or a top-up / order payment we initialised → complete it
    - transfer.success / transfer.failed / transfer.reversed: Withdrawal status update
    
    Every handler is idempotent (P0-3): Paystack retries webhooks, so the same
    event may arrive many times and must change balances at most once.
    """
    if not PAYSTACK_SECRET_KEY:
        # Never accept unsigned money events — an empty key makes every HMAC "valid".
        raise HTTPException(status_code=503, detail="Payments not configured")
    
    # Verify webhook signature
    body = await request.body()
    signature = request.headers.get("x-paystack-signature", "")
    expected = hmac.new(
        PAYSTACK_SECRET_KEY.encode(),
        body,
        hashlib.sha512
    ).hexdigest()
    
    if not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail="Invalid signature")
    
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid payload")
    event = payload.get("event", "")
    data = payload.get("data") or {}
    
    if event == "charge.success":
        channel = data.get("channel") or (data.get("authorization") or {}).get("channel")
        reference = data.get("reference", "")
        
        if channel == "dedicated_nuban":
            # DVA deposit — credit wallet (debt recovered first)
            result = await credit_dva_deposit(db, data)
            if result["status"] == "success":
                amount = result["amount"]
                debt_recovered = result["debt_recovered"]
                await notify_user(
                    result["user_id"],
                    "Wallet Credited!",
                    f"₦{amount:,.2f} received via DVA."
                    + (f" ₦{debt_recovered:,.2f} used for debt recovery." if debt_recovered > 0 else "")
                    + f" Balance: ₦{result['balance']:,.2f}",
                    "/wallet", db
                )
                logger.info(f"DVA deposit: {amount} for user {result['user_id']}, debt_recovered={debt_recovered}")
        elif reference:
            # A top-up or order payment we initialised (completes even if the user never hits /verify)
            result = await complete_payment(db, reference, data, source="webhook")
            if result["status"] == "unknown_reference":
                logger.warning(f"Paystack charge.success for unknown reference {reference} (channel={channel})")
            elif result["status"] == "success" and result.get("payment_type") == "wallet_topup":
                await notify_user(
                    result["user_id"],
                    "Wallet Credited!",
                    f"₦{result['amount']:,.2f} top-up received. Balance: ₦{result['balance']:,.2f}",
                    "/wallet", db
                )
    
    elif event in ("transfer.success", "transfer.failed", "transfer.reversed"):
        # Withdrawal status update
        transfer_ref = data.get("reference", "")
        outcome = event.split(".", 1)[1]  # success | failed | reversed
        result = await settle_withdrawal(db, transfer_ref, outcome)
        if result["status"] == "refunded":
            await notify_user(
                result["user_id"],
                "Withdrawal Reversed",
                f"Your withdrawal of ₦{result['amount']:,.2f} did not go through and has been "
                f"returned to your wallet. Balance: ₦{result['balance']:,.2f}",
                "/wallet", db
            )
    
    return {"status": "ok"}


@router.post("/api/wallet/withdraw")
async def withdraw_to_bank(
    body: WithdrawRequest,
    actor: Actor = Depends(require_permission("wallet:withdraw")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner
    """
    Withdraw funds from StrapQ wallet to personal bank account.
    Uses Paystack Transfer API. Min withdrawal: ₦500.
    
    P0-3: the wallet is debited (under a row lock) and a pending withdrawal is
    recorded BEFORE money leaves via Paystack, so concurrent requests cannot
    overdraw. A failed transfer is refunded exactly once via settle_withdrawal.
    """
    amount = money(body.amount)
    
    if amount < 500:
        raise HTTPException(status_code=400, detail="Minimum withdrawal is ₦500")
    
    if (user.current_debt or 0) > 0 or user.debt_blocked:
        raise HTTPException(
            status_code=400,
            detail=f"Clear your outstanding balance of ₦{(user.current_debt or 0):,.2f} before withdrawing"
        )
    
    # Available balance = wallet_balance - reserve (min_wallet_balance; ₦100 for independent drivers)
    reserve = _reserve_balance(user)
    available = (user.wallet_balance or 0) - reserve
    if amount > available:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient available balance. "
                   f"Wallet: ₦{(user.wallet_balance or 0):,.2f}, "
                   f"Minimum required: ₦{reserve:,.2f}, "
                   f"Available: ₦{available:,.2f}"
        )
    
    # Ensure bank details exist
    bank_code = body.bank_code or user.bank_code
    account_number = body.account_number or user.bank_account_number
    
    if not bank_code or not account_number:
        raise HTTPException(
            status_code=400,
            detail="Please add your bank details first (bank code and account number)"
        )
    
    headers = {"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
    
    # Create transfer recipient (if not already created) — no lock held during this call
    if not user.paystack_recipient_code:
        async with httpx.AsyncClient(timeout=15.0) as client:
            recipient_resp = await client.post(
                "https://api.paystack.co/transferrecipient",
                headers=headers,
                json={
                    "type": "nuban",
                    "name": user.bank_account_name or user.full_name,
                    "account_number": account_number,
                    "bank_code": bank_code,
                    "currency": "NGN"
                }
            )
            recipient_data = recipient_resp.json()
        if not recipient_data.get("status"):
            raise HTTPException(status_code=400, detail=f"Bank verification failed: {recipient_data.get('message')}")
        
        user.paystack_recipient_code = recipient_data["data"]["recipient_code"]
        user.bank_code = bank_code
        user.bank_account_number = account_number
        user.bank_account_name = recipient_data["data"].get("details", {}).get("account_name", user.full_name)
        user.bank_name = recipient_data["data"].get("details", {}).get("bank_name", "")
        await db.commit()
    
    user_id = user.id
    
    # Lock, re-check, debit and record a pending withdrawal — committed before any money moves
    locked = await lock_user(db, user_id)
    available = (locked.wallet_balance or 0) - _reserve_balance(locked)
    if amount > available or (locked.current_debt or 0) > 0 or locked.debt_blocked:
        await db.rollback()
        raise HTTPException(status_code=400, detail="Insufficient available balance")
    
    transfer_ref = f"wdl_{uuid.uuid4().hex}"
    before = locked.wallet_balance or 0
    locked.wallet_balance = sub(before, amount)
    recipient_code = locked.paystack_recipient_code
    full_name = locked.full_name
    bank_name = locked.bank_name
    account_tail = (locked.bank_account_number or "")[-4:]
    db.add(WalletTransaction(
        user_id=user_id,
        transaction_type="withdrawal",
        amount=-amount,
        balance_before=before,
        balance_after=locked.wallet_balance,
        description=f"Withdrawal to {bank_name} {account_tail}",
        reference=transfer_ref,
        status="pending",
    ))
    await db.commit()
    new_balance = sub(before, amount)
    
    # Initiate transfer
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            transfer_resp = await client.post(
                "https://api.paystack.co/transfer",
                headers=headers,
                json={
                    "source": "balance",
                    "reason": f"StrapQ wallet withdrawal for {full_name}",
                    "amount": to_kobo(amount),  # kobo
                    "recipient": recipient_code,
                    "reference": transfer_ref
                }
            )
            transfer_data = transfer_resp.json()
    except Exception as e:
        # Outcome unknown — the transfer may or may not exist at Paystack. Only refund
        # if Paystack confirms it has no such transfer; otherwise the webhook settles it.
        logger.error(f"Withdrawal {transfer_ref}: transfer request error: {e}")
        if await _paystack_transfer_missing(transfer_ref, headers):
            await settle_withdrawal(db, transfer_ref, "failed")
            raise HTTPException(status_code=502, detail="Transfer could not be initiated. Your wallet was not charged.")
        return {
            "status": "processing",
            "message": f"₦{amount:,.2f} withdrawal is being processed",
            "reference": transfer_ref,
            "balance": new_balance
        }
    
    if not transfer_data.get("status"):
        await settle_withdrawal(db, transfer_ref, "failed")
        raise HTTPException(status_code=400, detail=f"Transfer failed: {transfer_data.get('message')}")
    
    return {
        "status": "processing",
        "message": f"₦{amount:,.2f} withdrawal initiated to {bank_name}",
        "reference": transfer_ref,
        "balance": new_balance
    }


async def _paystack_transfer_missing(transfer_ref: str, headers: dict) -> bool:
    """True only if Paystack positively reports it has no transfer with this reference."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"https://api.paystack.co/transfer/verify/{transfer_ref}", headers=headers
            )
        return resp.status_code == 404
    except Exception:
        return False


# ── Bank details endpoint ──

_BANKS_CACHE: dict = {"at": None, "banks": []}


@router.get("/api/wallet/banks")
async def list_banks(actor: Actor = Depends(require_permission("wallet:view"))):
    """Nigerian banks (name + Paystack code) for the bank-details form. Cached for 24h."""
    now = datetime.now(timezone.utc)
    if _BANKS_CACHE["at"] and now - _BANKS_CACHE["at"] < timedelta(hours=24) and _BANKS_CACHE["banks"]:
        return {"banks": _BANKS_CACHE["banks"]}
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://api.paystack.co/bank?country=nigeria&perPage=200",
                headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
            )
            data = resp.json()
    except Exception as e:
        logger.warning(f"Bank list fetch failed: {e}")
        data = {}
    banks = [{"name": b.get("name"), "code": b.get("code")}
             for b in (data.get("data") or []) if b.get("code") and b.get("active", True)]
    if banks:
        _BANKS_CACHE.update(at=now, banks=banks)
    elif not _BANKS_CACHE["banks"]:
        raise HTTPException(status_code=503, detail="Bank list unavailable. Please try again shortly.")
    return {"banks": banks or _BANKS_CACHE["banks"]}


@router.post("/api/wallet/bank-details")
async def update_bank_details(
    body: BankDetailsRequest,
    actor: Actor = Depends(require_permission("wallet:withdraw")),
    db: AsyncSession = Depends(get_db)
):
    user = as_actor(actor).owner
    """Add or update personal bank details for withdrawals."""
    # Verify account with Paystack
    async with httpx.AsyncClient(timeout=10.0) as client:
        verify_resp = await client.get(
            f"https://api.paystack.co/bank/resolve?account_number={body.account_number}&bank_code={body.bank_code}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
        )
        verify_data = verify_resp.json()
        if not verify_data.get("status"):
            raise HTTPException(status_code=400, detail=f"Account verification failed: {verify_data.get('message')}")
    
    user.bank_code = body.bank_code
    user.bank_account_number = body.account_number
    user.bank_account_name = verify_data["data"].get("account_name", "")
    user.bank_name = next((b["name"] for b in _BANKS_CACHE["banks"] if b["code"] == body.bank_code), user.bank_name)
    user.paystack_recipient_code = None  # Reset — will be recreated on next withdrawal
    
    await db.commit()
    
    return {
        "status": "success",
        "account_name": user.bank_account_name,
        "account_number": user.bank_account_number,
        "bank_code": user.bank_code,
        "bank_name": user.bank_name,
    }


