"""
Wallet ledger — the only place wallet balances are credited from Paystack.

Rules (P0-3):
  • Every credit is keyed by the Paystack reference. A unique index on
    wallet_transactions(reference, transaction_type) makes a second credit for
    the same reference impossible, even under concurrent webhook retries.
  • The amount credited is what Paystack says was paid (kobo → naira), never
    the amount we asked for.
  • Balances are changed only on a row locked with SELECT … FOR UPDATE.
  • Top-ups are completed by whichever arrives first — the webhook or the
    user's /verify call — through the same idempotent function.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from models import User, Payment, WalletTransaction, Order
from services.money import add, sub, money, from_kobo

logger = logging.getLogger("strapq")


async def lock_user(db: AsyncSession, user_id: str) -> User | None:
    await db.flush()   # keep the caller's unsaved changes (autoflush=False + populate_existing)
    return (await db.execute(
        select(User).where(User.id == user_id).with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()


async def lock_payment(db: AsyncSession, reference: str) -> Payment | None:
    await db.flush()
    return (await db.execute(
        select(Payment).where(Payment.reference == reference).with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()


async def ledger_has(db: AsyncSession, reference: str, tx_type: str) -> bool:
    return (await db.execute(
        select(WalletTransaction.id).where(and_(
            WalletTransaction.reference == reference,
            WalletTransaction.transaction_type == tx_type,
        )).limit(1)
    )).scalar_one_or_none() is not None


def _paid_naira(paystack_data: dict) -> float | None:
    """Amount actually paid according to Paystack, or None if not a successful NGN charge."""
    if (paystack_data or {}).get("status") != "success":
        return None
    if (paystack_data.get("currency") or "NGN").upper() != "NGN":
        return None
    try:
        return from_kobo(int(paystack_data.get("amount", 0)))
    except (TypeError, ValueError):
        return None


async def complete_payment(db: AsyncSession, reference: str, paystack_data: dict, *, source: str) -> dict:
    """
    Idempotently settle a Payment we initialised (wallet top-up or order payment)
    using Paystack's verified transaction data. Commits.
    """
    payment = await lock_payment(db, reference)
    if not payment:
        return {"status": "unknown_reference"}
    if payment.status == "success":
        await db.rollback()
        return {"status": "already_processed"}

    paid = _paid_naira(paystack_data)
    if paid is None:
        await db.rollback()
        return {"status": "not_successful"}
    expected = money(payment.amount)
    if paid < expected:
        payment.status = "amount_mismatch"
        await db.commit()
        logger.error(f"Paystack amount mismatch for {reference}: paid {paid}, expected {expected}")
        return {"status": "amount_mismatch", "paid": paid, "expected": expected}

    now = datetime.now(timezone.utc)
    payment.status = "success"
    payment.verified_at = now
    if source == "webhook":
        payment.webhook_verified = True

    result = {"status": "success", "amount": paid, "user_id": payment.user_id,
              "payment_type": payment.payment_type}
    if payment.payment_type == "wallet_topup":
        user = await lock_user(db, payment.user_id)
        before = user.wallet_balance or 0
        user.wallet_balance = add(before, paid)
        db.add(WalletTransaction(
            user_id=user.id, transaction_type="topup", amount=paid,
            balance_before=before, balance_after=user.wallet_balance,
            description=f"Wallet top-up via Paystack ({source})", reference=reference,
        ))
        result["balance"] = user.wallet_balance
    elif payment.order_id:
        order = await db.get(Order, payment.order_id)
        if order:
            order.paid = True
            order.payment_reference = reference

    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return {"status": "already_processed"}
    return result


async def credit_dva_deposit(db: AsyncSession, paystack_data: dict) -> dict:
    """Credit a Dedicated Virtual Account transfer (recovering debt first). Idempotent. Commits."""
    reference = paystack_data.get("reference") or ""
    customer_code = (paystack_data.get("customer") or {}).get("customer_code")
    amount = _paid_naira(paystack_data)
    if not reference or not customer_code or amount is None or amount <= 0:
        return {"status": "ignored"}
    if await ledger_has(db, reference, "dva_deposit"):
        return {"status": "already_processed"}

    user_id = (await db.execute(
        select(User.id).where(User.paystack_customer_code == customer_code)
    )).scalar_one_or_none()
    if not user_id:
        logger.warning(f"DVA deposit {reference}: no user for customer_code {customer_code}")
        return {"status": "unknown_customer"}
    user = await lock_user(db, user_id)

    before = user.wallet_balance or 0
    credit = amount
    debt_recovered = 0.0
    if (user.current_debt or 0) > 0:
        debt_recovered = money(min(user.current_debt, credit))
        user.current_debt = sub(user.current_debt, debt_recovered)
        credit = sub(credit, debt_recovered)
        if user.current_debt <= 0:
            user.current_debt = 0
            user.debt_blocked = False
        db.add(WalletTransaction(
            user_id=user.id, transaction_type="debt_recovery", amount=-debt_recovered,
            balance_before=before, balance_after=before,
            description=f"Debt recovery from DVA deposit (ref: {reference})", reference=reference,
        ))
    user.wallet_balance = add(before, credit)
    db.add(WalletTransaction(
        user_id=user.id, transaction_type="dva_deposit", amount=amount,
        balance_before=before, balance_after=user.wallet_balance,
        description=f"DVA deposit via {user.dva_bank_name} (ref: {reference})"
                    + (f" [debt recovered: ₦{debt_recovered:.2f}]" if debt_recovered > 0 else ""),
        reference=reference,
    ))
    try:
        await db.commit()
    except IntegrityError:  # concurrent retry won the race
        await db.rollback()
        return {"status": "already_processed"}
    return {"status": "success", "user_id": user.id, "amount": amount,
            "debt_recovered": debt_recovered, "balance": user.wallet_balance}


async def settle_withdrawal(db: AsyncSession, transfer_ref: str, outcome: str) -> dict:
    """
    Apply a Paystack transfer outcome to a pending withdrawal. Idempotent. Commits.
    outcome: 'success' | 'failed' | 'reversed'
    """
    tx = (await db.execute(
        select(WalletTransaction).where(and_(
            WalletTransaction.reference == transfer_ref,
            WalletTransaction.transaction_type == "withdrawal",
        )).with_for_update()
    )).scalar_one_or_none()
    if not tx:
        return {"status": "unknown_reference"}
    # A refund (new style, or legacy "refund_<ref>") means this withdrawal is closed.
    if (await ledger_has(db, transfer_ref, "withdrawal_refund")
            or await ledger_has(db, f"refund_{transfer_ref}", "withdrawal_refund")):
        await db.rollback()
        return {"status": "already_processed"}

    user_id = tx.user_id
    if outcome == "success":
        if tx.status == "completed":
            await db.rollback()
            return {"status": "already_processed", "user_id": user_id}
        tx.status = "completed"
        await db.commit()
        return {"status": "completed", "user_id": user_id}

    # failed / reversed (reversal can follow a success) → refund exactly once
    tx.status = "failed"
    user = await lock_user(db, user_id)
    before = user.wallet_balance or 0
    refund = money(abs(tx.amount or 0))
    user.wallet_balance = add(before, refund)
    db.add(WalletTransaction(
        user_id=user.id, transaction_type="withdrawal_refund", amount=refund,
        balance_before=before, balance_after=user.wallet_balance,
        description=f"Withdrawal refund — transfer {outcome} (ref: {transfer_ref})",
        reference=transfer_ref,
    ))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return {"status": "already_processed", "user_id": user_id}
    return {"status": "refunded", "user_id": user_id, "amount": refund,
            "balance": user.wallet_balance}
