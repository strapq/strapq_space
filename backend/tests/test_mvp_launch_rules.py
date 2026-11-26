"""
MVP launch rules (Phase 1):
  - businesses must be KYC-verified to send; individuals ("basic") are exempt
  - payment method is cash or transfer
  - strapQ commission is charged when the driver ACCEPTS, refunded if released before
    pickup, and can be charged again for the next driver (unique ledger references)

Run:  python -m pytest tests/test_mvp_launch_rules.py -q
"""
import asyncio
import pathlib
import sys
import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config  # noqa: E402
from database import Base  # noqa: E402
from models import User, Order, WalletTransaction  # noqa: E402
from services.commission import deduct_commission, refund_commission  # noqa: E402
from services.shipment_service import ensure_sender_verified, normalize_payment_method  # noqa: E402


def run(coro):
    return asyncio.run(coro)


def _user(**kw) -> User:
    uid = str(uuid.uuid4())
    d = dict(id=uid, email=f"{uid[:8]}@t.local", password_hash="x", full_name="T", phone="0800",
             roles=["merchant"], active_role="merchant", wallet_balance=0, current_debt=0,
             max_debt_allowed=0, verification_status="pending")
    d.update(kw)
    return User(**d)


# ── business KYC gate ───────────────────────────────────────────────────────

@pytest.fixture
def gate_on(monkeypatch):
    monkeypatch.setattr(config, "REQUIRE_BUSINESS_VERIFICATION", True)


def test_unverified_business_cannot_send(gate_on):
    with pytest.raises(HTTPException) as e:
        ensure_sender_verified(_user(), "web")
    assert e.value.status_code == 403 and e.value.detail["code"] == "verification_required"
    # under review → a "being reviewed" message
    with pytest.raises(HTTPException) as e:
        ensure_sender_verified(_user(verification_status="under_review"), "web")
    assert "review" in e.value.detail["message"]


def test_verified_business_and_individuals_can_send(gate_on):
    ensure_sender_verified(_user(verification_status="verified"), "web")
    ensure_sender_verified(_user(verification_status="verified"), "api")
    # individuals (basic) send from the web app without KYC
    ensure_sender_verified(_user(roles=["basic"], active_role="basic"), "web")


def test_api_and_bulk_always_need_verification(gate_on):
    individual = _user(roles=["basic"], active_role="basic")
    for source in ("api", "bulk"):
        with pytest.raises(HTTPException):
            ensure_sender_verified(individual, source)


def test_gate_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(config, "REQUIRE_BUSINESS_VERIFICATION", False)
    ensure_sender_verified(_user(), "api")


# ── payment method ──────────────────────────────────────────────────────────

def test_payment_method_normalisation():
    assert normalize_payment_method("cash") == "cash"
    assert normalize_payment_method("Transfer") == "transfer"
    assert normalize_payment_method("bank_transfer") == "transfer"
    with pytest.raises(HTTPException):
        normalize_payment_method("bitcoin")


# ── commission at acceptance + refund ───────────────────────────────────────

async def _setup(wallet=1000.0, fee=10000.0):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    db = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)()
    merchant = _user()
    driver = _user(roles=["driver"], active_role="driver", wallet_balance=wallet)
    db.add_all([merchant, driver])
    await db.flush()
    order = Order(id=str(uuid.uuid4()), tracking_code=f"SQ-{uuid.uuid4().hex[:8]}",
                  merchant_id=merchant.id, assigned_driver_id=driver.id, order_type="delivery",
                  status="matched", delivery_fee=fee)
    db.add(order)
    await db.commit()
    return engine, db, driver, order


def test_refund_then_recharge_uses_unique_references():
    async def go():
        engine, db, driver, order = await _setup()
        await deduct_commission(order, db)                     # 2% of ₦10,000 = ₦200
        await db.refresh(driver)
        assert driver.wallet_balance == 800

        out = await refund_commission(order, db, reason="released before pickup", commit=True)
        assert out["status"] == "refunded" and out["amount"] == 200
        await db.refresh(driver)
        await db.refresh(order)
        assert driver.wallet_balance == 1000 and not order.commission_deducted

        # Refund is idempotent
        assert (await refund_commission(order, db, reason="again", commit=True))["status"] == "nothing_to_refund"

        # The next driver who accepts is charged again — no unique-constraint clash
        await deduct_commission(order, db)
        await db.refresh(driver)
        assert driver.wallet_balance == 800
        txs = (await db.execute(select(WalletTransaction).where(
            WalletTransaction.user_id == driver.id))).scalars().all()
        kinds = sorted(t.transaction_type for t in txs)
        assert kinds == ["commission_deduct", "commission_deduct", "commission_refund"]
        assert len({t.reference for t in txs}) == 3
        assert all(t.order_id == order.id for t in txs)
        await db.close()
        await engine.dispose()
    run(go())


def test_refund_clears_debt_first():
    async def go():
        engine, db, driver, order = await _setup(wallet=50.0)
        await deduct_commission(order, db)                     # ₦200 with ₦50 → ₦150 debt
        await db.refresh(driver)
        assert driver.wallet_balance == 0 and driver.current_debt == 150
        await refund_commission(order, db, reason="cancelled", commit=True)
        await db.refresh(driver)
        assert driver.current_debt == 0 and driver.wallet_balance == 50
        await db.close()
        await engine.dispose()
    run(go())



# ── vehicle fuel / power source ─────────────────────────────────────────────

def test_fuel_type_rules():
    from services.vehicle_class import normalize_fuel_type, catalog
    assert normalize_fuel_type("tricycle", "CNG") == "cng"
    assert normalize_fuel_type("car", "gas") == "cng" and normalize_fuel_type("van", "EV") == "electric"
    assert normalize_fuel_type("truck", "AGO") == "diesel" and normalize_fuel_type("car", "pms") == "petrol"
    assert normalize_fuel_type("bicycle", None) == "none"            # pedal-powered
    assert normalize_fuel_type("car", None, required=False) is None
    with pytest.raises(ValueError):
        normalize_fuel_type("car", None)
    with pytest.raises(ValueError):
        normalize_fuel_type("car", "steam")
    assert {f["value"] for f in catalog()["fuel_types"]} == {"petrol", "diesel", "cng", "electric", "hybrid", "other"}
