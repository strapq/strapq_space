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

router = APIRouter(tags=['Wallet'])

# ==================== WALLET ENDPOINTS ====================

@router.get("/api/wallet")
async def get_wallet(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Get wallet balance and transactions"""
    
    result = await db.execute(
        select(WalletTransaction).where(WalletTransaction.user_id == user.id)
        .order_by(WalletTransaction.created_at.desc()).limit(20)
    )
    transactions = result.scalars().all()
    
    return {
        "balance": user.wallet_balance,
        "transactions": [{
            "id": t.id,
            "type": t.transaction_type,
            "amount": t.amount,
            "balance_after": t.balance_after,
            "description": t.description,
            "created_at": t.created_at.isoformat() if t.created_at else None
        } for t in transactions]
    }

@router.post("/api/wallet/topup")
async def initiate_wallet_topup(
    topup: WalletTopupRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Initiate wallet top-up via Paystack"""
    
    if topup.amount < 100:
        raise HTTPException(status_code=400, detail="Minimum top-up is 100")
    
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
                "amount": int(topup.amount * 100),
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
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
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
        return {"status": "success", "message": "Already verified"}
    
    # Verify with Paystack
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"https://api.paystack.co/transaction/verify/{reference}",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"}
        )
        data = response.json()
    
    if data.get("data", {}).get("status") == "success":
        # Update payment status
        await db.execute(
            update(Payment).where(Payment.id == payment.id)
            .values(status="success", verified_at=datetime.now(timezone.utc))
        )
        
        # Credit wallet
        new_balance = user.wallet_balance + payment.amount
        await db.execute(
            update(User).where(User.id == user.id).values(wallet_balance=new_balance)
        )
        
        # Log transaction
        transaction = WalletTransaction(
            user_id=user.id,
            transaction_type="topup",
            amount=payment.amount,
            balance_after=new_balance,
            description=f"Wallet top-up via Paystack",
            reference=reference
        )
        db.add(transaction)
        await db.commit()
        
        return {"status": "success", "balance": new_balance}
    
    return {"status": "pending", "message": "Payment not yet confirmed"}


# ==================== DVA & COMMISSION SYSTEM ====================

@router.post("/api/webhooks/paystack")
async def paystack_webhook(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Handle Paystack webhook events.
    
    Key events:
    - charge.success: DVA deposit received → credit wallet, recover debt
    - transfer.success / transfer.failed: Withdrawal status update
    """
    # Verify webhook signature
    body = await request.body()
    signature = request.headers.get("x-paystack-signature", "")
    expected = hmac.new(
        PAYSTACK_SECRET_KEY.encode(),
        body,
        hashlib.sha512
    ).hexdigest()
    
    if signature != expected:
        raise HTTPException(status_code=401, detail="Invalid signature")
    
    payload = await request.json()
    event = payload.get("event", "")
    data = payload.get("data", {})
    
    if event == "charge.success":
        # DVA deposit — credit wallet
        customer_code = data.get("customer", {}).get("customer_code")
        amount_kobo = data.get("amount", 0)
        amount = amount_kobo / 100  # Convert kobo to naira
        reference = data.get("reference", "")
        
        if not customer_code:
            return {"status": "ok"}  # Not a DVA charge
        
        # Find user by paystack_customer_code
        result = await db.execute(
            select(User).where(User.paystack_customer_code == customer_code)
        )
        user = result.scalar_one_or_none()
        if not user:
            logger.warning(f"Webhook: No user found for customer_code {customer_code}")
            return {"status": "ok"}
        
        # Debt recovery: if user has outstanding debt, recover it first
        credit_amount = amount
        debt_recovered = 0
        
        if user.current_debt > 0:
            debt_recovered = min(user.current_debt, credit_amount)
            user.current_debt -= debt_recovered
            credit_amount -= debt_recovered
            
            if user.current_debt <= 0:
                user.current_debt = 0
                user.debt_blocked = False  # Unblock if debt cleared
            
            # Log debt recovery transaction
            debt_tx = WalletTransaction(
                user_id=user.id,
                transaction_type="debt_recovery",
                amount=-debt_recovered,
                balance_after=user.wallet_balance,
                description=f"Debt recovery from DVA deposit (ref: {reference})",
                reference=f"debt_{reference}"
            )
            db.add(debt_tx)
        
        # Credit remaining to wallet
        if credit_amount > 0:
            user.wallet_balance += credit_amount
        
        # Log deposit transaction
        deposit_tx = WalletTransaction(
            user_id=user.id,
            transaction_type="dva_deposit",
            amount=amount,
            balance_after=user.wallet_balance,
            description=f"DVA deposit via {user.dva_bank_name} (ref: {reference})"
                + (f" [debt recovered: ₦{debt_recovered:.2f}]" if debt_recovered > 0 else ""),
            reference=reference
        )
        db.add(deposit_tx)
        await db.commit()
        
        # Notify user
        await notify_user(
            user.id,
            "Wallet Credited!",
            f"₦{amount:,.2f} received via DVA."
            + (f" ₦{debt_recovered:,.2f} used for debt recovery." if debt_recovered > 0 else "")
            + f" Balance: ₦{user.wallet_balance:,.2f}",
            "/wallet", db
        )
        
        logger.info(f"DVA deposit: {amount} for user {user.id}, debt_recovered={debt_recovered}")
    
    elif event in ("transfer.success", "transfer.failed"):
        # Withdrawal status update
        transfer_ref = data.get("reference", "")
        status = "success" if event == "transfer.success" else "failed"
        
        tx_result = await db.execute(
            select(WalletTransaction).where(WalletTransaction.reference == transfer_ref)
        )
        tx = tx_result.scalar_one_or_none()
        if tx:
            # Update transaction status
            tx.description = tx.description + f" [{status}]"
            
            if status == "failed":
                # Refund wallet on failed transfer
                user = await db.get(User, tx.user_id)
                if user:
                    user.wallet_balance += abs(tx.amount)
                    refund_tx = WalletTransaction(
                        user_id=user.id,
                        transaction_type="withdrawal_refund",
                        amount=abs(tx.amount),
                        balance_after=user.wallet_balance,
                        description=f"Withdrawal refund - transfer failed (ref: {transfer_ref})",
                        reference=f"refund_{transfer_ref}"
                    )
                    db.add(refund_tx)
            
            await db.commit()
    
    return {"status": "ok"}


@router.post("/api/wallet/withdraw")
async def withdraw_to_bank(
    body: WithdrawRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Withdraw funds from StrapQ wallet to personal bank account.
    Uses Paystack Transfer API. Min withdrawal: ₦500.
    """
    amount = body.amount
    
    if amount < 500:
        raise HTTPException(status_code=400, detail="Minimum withdrawal is ₦500")
    
    # Available balance = wallet_balance - min_wallet_balance
    available = user.wallet_balance - user.min_wallet_balance
    if amount > available:
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient available balance. "
                   f"Wallet: ₦{user.wallet_balance:,.2f}, "
                   f"Minimum required: ₦{user.min_wallet_balance:,.2f}, "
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
    
    async with httpx.AsyncClient(timeout=15.0) as client:
        # Create transfer recipient (if not already created)
        if not user.paystack_recipient_code:
            recipient_resp = await client.post(
                "https://api.paystack.co/transferrecipient",
                headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"},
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
        
        # Initiate transfer
        transfer_ref = f"wdl_{user.id[:8]}_{int(datetime.now(timezone.utc).timestamp())}"
        transfer_resp = await client.post(
            "https://api.paystack.co/transfer",
            headers={"Authorization": f"Bearer {PAYSTACK_SECRET_KEY}"},
            json={
                "source": "balance",
                "reason": f"StrapQ wallet withdrawal for {user.full_name}",
                "amount": int(amount * 100),  # kobo
                "recipient": user.paystack_recipient_code,
                "reference": transfer_ref
            }
        )
        transfer_data = transfer_resp.json()
        if not transfer_data.get("status"):
            raise HTTPException(status_code=400, detail=f"Transfer failed: {transfer_data.get('message')}")
    
    # Debit wallet immediately
    user.wallet_balance -= amount
    
    # Log transaction
    tx = WalletTransaction(
        user_id=user.id,
        transaction_type="withdrawal",
        amount=-amount,
        balance_after=user.wallet_balance,
        description=f"Withdrawal to {user.bank_name} {user.bank_account_number[-4:]}",
        reference=transfer_ref
    )
    db.add(tx)
    await db.commit()
    
    return {
        "status": "processing",
        "message": f"₦{amount:,.2f} withdrawal initiated to {user.bank_name}",
        "reference": transfer_ref,
        "balance": user.wallet_balance
    }


# ── Bank details endpoint ──


@router.post("/api/wallet/bank-details")
async def update_bank_details(
    body: BankDetailsRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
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
    user.paystack_recipient_code = None  # Reset — will be recreated on next withdrawal
    
    await db.commit()
    
    return {
        "status": "success",
        "account_name": user.bank_account_name,
        "account_number": user.bank_account_number,
        "bank_code": user.bank_code
    }


