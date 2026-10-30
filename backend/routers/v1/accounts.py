# /app/backend/routers/v1/accounts.py
# strapQ Public API v1 — Account endpoints.
# Wallet balance, transaction history.
# Wraps: User.wallet_balance + WalletTransaction model.

from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import User, WalletTransaction
from services.v1.auth import require_scopes, V1AuthContext
from services.v1.envelope import success, error, paginated_list

router = APIRouter(prefix="/v1", tags=["Accounts"])


@router.get("/accounts/balance", summary="Get wallet balance")
async def get_balance(
    auth: V1AuthContext = Depends(require_scopes("accounts:read")),
    db: AsyncSession = Depends(get_db),
):
    """
    Get your current wallet balance and dedicated virtual account (DVA) details.

    The DVA is a Nigerian bank account number that auto-credits your strapQ wallet
    when payments are received.
    """

    result = await db.execute(select(User).where(User.id == auth.user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail=error("NOT_FOUND", "Account not found"))

    return success({
        "wallet_balance": user.wallet_balance or 0,
        "currency": "NGN",
        "dva": {
            "bank_name": user.dva_bank_name,
            "account_number": user.dva_account_number,
            "account_name": user.dva_account_name,
        } if user.dva_account_number else None,
    })


@router.get("/accounts/transactions", summary="Get transaction history")
async def list_transactions(
    auth: V1AuthContext = Depends(require_scopes("accounts:read")),
    db: AsyncSession = Depends(get_db),
    type: Optional[str] = Query(None, description="Filter: credit | debit"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
):
    """
    Get paginated wallet transaction history.

    Includes all credits (top-ups, refunds) and debits (delivery fees, commissions).
    """

    query = select(WalletTransaction).where(WalletTransaction.user_id == auth.user_id)

    if type:
        query = query.where(WalletTransaction.transaction_type == type)

    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar() or 0

    result = await db.execute(
        query
        .order_by(WalletTransaction.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    txns = result.scalars().all()

    items = [{
        "id": t.id,
        "type": t.transaction_type,
        "amount": t.amount,
        "currency": "NGN",
        "description": t.description,
        "reference": t.reference,
        "balance_after": t.balance_after,
        "order_id": t.order_id,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    } for t in txns]

    return paginated_list(items, total, page, per_page)
