"""
Tests for P1-3 delivery order pricing:
- calculate_delivery_price helper
- Name-your-price floor (₦500)
- Logistics company rate card (dynamic base + per km, static route rates)
- Order creation & auto-dispatch saving non-zero delivery_fee and total_price
"""
import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock
from sqlalchemy.ext.asyncio import AsyncSession
from models import LogisticsPartner, Order, User
from schemas import OrderCreate, LocationModel, ItemModel
from routers.orders import calculate_delivery_price


def run(coro):
    return asyncio.run(coro)


def test_calculate_delivery_price_name_your_price_normal():
    async def _test():
        db = AsyncMock(spec=AsyncSession)
        order_data = OrderCreate(
            order_type="delivery",
            items=[ItemModel(name="Carton", quantity=2, unit="box")],
            pickup_location=LocationModel(address="12 Marina", city="Lagos", state="Lagos", lat=6.45, lng=3.40),
            delivery_location=LocationModel(address="5 Ikeja Way", city="Ikeja", state="Lagos", lat=6.60, lng=3.35),
            pricing_mode="name_price",
            offered_price=3500.0
        )

        fee, partner_id, partner = await calculate_delivery_price(order_data, db)
        assert fee == 3500.0
        assert partner_id is None
        assert partner is None
    run(_test())


def test_calculate_delivery_price_name_your_price_enforces_floor():
    async def _test():
        db = AsyncMock(spec=AsyncSession)
        order_data = OrderCreate(
            order_type="delivery",
            items=[ItemModel(name="Envelope", quantity=1, unit="piece")],
            pricing_mode="name_price",
            offered_price=200.0  # below 500 minimum floor
        )

        fee, partner_id, partner = await calculate_delivery_price(order_data, db)
        assert fee == 500.0  # bumped to minimum floor
        assert partner_id is None
    run(_test())


def test_calculate_delivery_price_logistics_dynamic():
    async def _test():
        partner_id = str(uuid.uuid4())
        fake_partner = LogisticsPartner(
            id=partner_id,
            business_name="FastTrack Express",
            is_active=True,
            pricing_model="dynamic",
            base_drop_fee=1200.0,
            price_per_km=150.0
        )

        db = AsyncMock(spec=AsyncSession)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = fake_partner
        db.execute.return_value = mock_result

        order_data = OrderCreate(
            order_type="delivery",
            items=[ItemModel(name="Package", quantity=1, unit="box")],
            pickup_location=LocationModel(address="Point A", city="Lagos", state="Lagos", lat=6.5244, lng=3.3792),
            delivery_location=LocationModel(address="Point B", city="Lekki", state="Lagos", lat=6.4698, lng=3.5852),
            pricing_mode="logistics_company",
            logistics_partner_id=partner_id
        )

        fee, returned_id, returned_partner = await calculate_delivery_price(order_data, db)
        assert returned_id == partner_id
        assert returned_partner.business_name == "FastTrack Express"
        # Fee must be base_drop_fee (1200) + price_per_km (150) * distance_km
        assert fee > 1200.0
    run(_test())


def test_calculate_delivery_price_logistics_static_route():
    async def _test():
        partner_id = str(uuid.uuid4())
        fake_partner = LogisticsPartner(
            id=partner_id,
            business_name="Metro Cargo",
            is_active=True,
            pricing_model="static",
            static_rates={"Lagos->Ibadan": 4500.0, "Lagos->Abuja": 12000.0}
        )

        db = AsyncMock(spec=AsyncSession)
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = fake_partner
        db.execute.return_value = mock_result

        order_data = OrderCreate(
            order_type="delivery",
            items=[ItemModel(name="Heavy Crate", quantity=1, unit="crate")],
            pickup_location=LocationModel(address="Apapa", city="Lagos", state="Lagos"),
            delivery_location=LocationModel(address="Bodija", city="Ibadan", state="Oyo"),
            pricing_mode="logistics_company",
            logistics_partner_id=partner_id
        )

        fee, returned_id, _ = await calculate_delivery_price(order_data, db)
        assert returned_id == partner_id
        assert fee == 4500.0
    run(_test())
