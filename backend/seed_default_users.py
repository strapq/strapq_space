"""
Seed default users and logistics partners for local dev and demo.
Credentials:
- Merchant:  merchant@strapq.com / password123
- Driver:    driver@strapq.com   / password123
- Provider:  provider@strapq.com / password123
"""
import asyncio
import uuid
from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy import select

from database import AsyncSessionLocal, Base, engine
from models import (
    User, Asset, AssetType, AssetStatus, LogisticsPartner, 
    PartnerConnection, WalletTransaction
)
from dependencies import hash_password


async def seed():
    # Ensure tables exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        # 1. Merchant
        res = await db.execute(select(User).where(User.email == "merchant@strapq.com"))
        merchant = res.scalar_one_or_none()
        if not merchant:
            merchant = User(
                id=str(uuid.uuid4()),
                email="merchant@strapq.com",
                password_hash=hash_password("password123"),
                full_name="Amina Bello",
                phone="08012345678",
                business_name="Bello Agro Foods Ltd",
                business_type="agriculture",
                business_address="14 Marina Street, Lagos Island",
                business_city="Lagos",
                business_state="Lagos",
                business_slug="bello-agro-foods",
                roles=["merchant"],
                active_role="merchant",
                intended_role="merchant",
                trust_tier="gold",
                wallet_balance=50000.00,
                wallet_type="standard",
                dva_bank_name="Wema Bank",
                dva_account_number="9920112345",
                dva_account_name="Bello Agro Foods / strapQ",
                kyc_verified=True,
            )
            db.add(merchant)
            print("Created default merchant: merchant@strapq.com / password123")
        else:
            merchant.wallet_balance = 50000.00
            print("Default merchant already exists, updated wallet balance.")

        # 2. Driver
        res = await db.execute(select(User).where(User.email == "driver@strapq.com"))
        driver = res.scalar_one_or_none()
        if not driver:
            driver = User(
                id=str(uuid.uuid4()),
                email="driver@strapq.com",
                password_hash=hash_password("password123"),
                full_name="Emeka Obi",
                phone="08087654321",
                roles=["driver"],
                active_role="driver",
                intended_role="driver",
                driver_type="independent",
                trust_tier="gold",
                rating=4.9,
                total_ratings=42,
                total_trips=156,
                driver_status="online",
                current_city="Lagos",
                current_city_key="lagos",
                current_lat=6.5244,
                current_lng=3.3792,
                last_location_at=datetime.now(timezone.utc),
                verification_status="verified",
                driver_onboarding_complete=True,
                vehicle_type="van",
                vehicle_size_class="medium",
                vehicle_wheels=4,
                vehicle_plate="KJA-428-XA",
                vehicle_make="Toyota",
                vehicle_model_name="Hiace",
                vehicle_color="Silver",
                wallet_balance=15000.00,
                min_wallet_balance=300.00,
                wallet_type="dva_independent",
                dva_bank_name="Wema Bank",
                dva_account_number="9930887654",
                dva_account_name="Emeka Obi / strapQ",
                kyc_verified=True,
                identity_verified=True,
                driver_licence_verified=True,
            )
            db.add(driver)
            print("Created default driver: driver@strapq.com / password123")
        else:
            driver.driver_status = "online"
            driver.current_city = "Lagos"
            driver.current_city_key = "lagos"
            driver.current_lat = 6.5244
            driver.current_lng = 3.3792
            driver.last_location_at = datetime.now(timezone.utc)
            driver.wallet_balance = 15000.00
            print("Default driver already exists, set to online in Lagos.")

        # 3. Provider
        res = await db.execute(select(User).where(User.email == "provider@strapq.com"))
        provider = res.scalar_one_or_none()
        if not provider:
            provider = User(
                id=str(uuid.uuid4()),
                email="provider@strapq.com",
                password_hash=hash_password("password123"),
                full_name="Tunde Bakare",
                phone="08055512345",
                business_name="FastTrack Express Logistics",
                business_type="integrated",  # offers transport + storage
                business_address="8 Airport Road, Ikeja",
                business_city="Ikeja",
                business_state="Lagos",
                business_slug="fasttrack-express",
                roles=["provider"],
                active_role="provider",
                intended_role="provider",
                trust_tier="platinum",
                offers_transportation=True,
                offers_warehousing=True,
                wallet_balance=120000.00,
                min_wallet_balance=1000.00,
                max_debt_allowed=2000.00,
                wallet_type="dva_master",
                dva_bank_name="Providus Bank",
                dva_account_number="7720998811",
                dva_account_name="FastTrack Express / strapQ",
                kyc_verified=True,
            )
            db.add(provider)
            print("Created default provider: provider@strapq.com / password123")

        await db.commit()
        await db.refresh(driver)
        await db.refresh(provider)

        # 4. Link Driver Delivery Asset
        res = await db.execute(select(Asset).where(Asset.owner_id == driver.id))
        driver_asset = res.scalar_one_or_none()
        if not driver_asset:
            driver_asset = Asset(
                id=str(uuid.uuid4()),
                owner_id=driver.id,
                name="Emeka's Delivery Van",
                asset_type="van",
                status="available",
                city="Lagos",
                state="Lagos",
                lat=6.5244,
                lng=3.3792,
                registration_number="KJA-428-XA",
                vehicle_make="Toyota",
                vehicle_model="Hiace",
                size_class="medium",
                wheeler_type=4,
                price_per_km=150.00,
                is_trusted=True,
            )
            db.add(driver_asset)
            print("Linked delivery asset to driver.")

        # 5. Seed Logistics Partners (for Order Carrier Selection)
        res = await db.execute(select(LogisticsPartner).where(LogisticsPartner.business_name == "FastTrack Logistics"))
        lp1 = res.scalar_one_or_none()
        if not lp1:
            lp1 = LogisticsPartner(
                id=str(uuid.uuid4()),
                user_id=provider.id,
                business_name="FastTrack Logistics",
                description="Same-day express delivery across Lagos and South-West Nigeria.",
                is_verified=True,
                is_active=True,
                pricing_model="dynamic",
                base_drop_fee=1500.00,
                price_per_km=120.00,
                coverage_zones=[{"origin_cities": ["Lagos", "Ikeja", "Lekki"], "destination_cities": ["Lagos", "Ibadan", "Abeokuta"]}],
                coverage_states=["Lagos", "Ogun", "Oyo"],
                rating=4.8,
                completed_jobs=240,
            )
            db.add(lp1)
            print("Created logistics partner: FastTrack Logistics (Dynamic)")

        res = await db.execute(select(LogisticsPartner).where(LogisticsPartner.business_name == "Metro Cargo & Freight"))
        lp2 = res.scalar_one_or_none()
        if not lp2:
            lp2 = LogisticsPartner(
                id=str(uuid.uuid4()),
                user_id=provider.id,
                business_name="Metro Cargo & Freight",
                description="Interstate zonal freight and heavy cargo delivery.",
                is_verified=True,
                is_active=True,
                pricing_model="static",
                static_rates={
                    "Lagos->Ibadan": 4500.00,
                    "Lagos->Abuja": 14000.00,
                    "Lagos->Port Harcourt": 16500.00,
                    "Lagos->Lagos": 2500.00,
                },
                coverage_zones=[{"origin_cities": ["Lagos"], "destination_cities": ["Ibadan", "Abuja", "Port Harcourt"]}],
                coverage_states=["FCT", "Lagos", "Oyo", "Rivers"],
                rating=4.7,
                completed_jobs=185,
            )
            db.add(lp2)
            print("Created logistics partner: Metro Cargo & Freight (Static Zonal)")

        # 5b. Public delivery schedules (shown on /schedules and the business page)
        from models import DeliverySchedule
        res = await db.execute(select(DeliverySchedule).where(DeliverySchedule.provider_id == provider.id))
        if not res.scalars().first():
            db.add_all([
                DeliverySchedule(
                    provider_id=provider.id, route_name="Ikeja → Lekki keke run",
                    origin_city="Ikeja", origin_state="Lagos", destination_city="Lekki", destination_state="Lagos",
                    schedule_type="recurring", days_of_week=[1, 2, 3, 4, 5, 6], departure_time="09:00",
                    estimated_arrival="11:00", total_slots=6, price_per_slot=1200, vehicle_type="tricycle",
                    is_active=True,
                ),
                DeliverySchedule(
                    provider_id=provider.id, route_name="Lagos → Ibadan express",
                    origin_city="Lagos", origin_state="Lagos", destination_city="Ibadan", destination_state="Oyo",
                    schedule_type="recurring", days_of_week=[1, 3, 5], departure_time="06:30",
                    estimated_arrival="10:00", total_slots=20, price_per_slot=3500, vehicle_type="truck",
                    is_active=True,
                ),
            ])
            print("Created 2 delivery schedules")

        # 6. Managed fleet driver (works only for the provider's companies)
        res = await db.execute(select(User).where(User.email == "fleet@strapq.com"))
        fleet_driver = res.scalar_one_or_none()
        if not fleet_driver:
            fleet_driver = User(
                id=str(uuid.uuid4()),
                email="fleet@strapq.com",
                password_hash=hash_password("password123"),
                full_name="Kunle Adeyemi",
                phone="08033344455",
                roles=["driver"],
                active_role="driver",
                intended_role="driver",
                driver_type="managed",
                company_id=provider.id,
                trust_tier="silver",
                rating=4.7,
                total_ratings=18,
                total_trips=64,
                driver_status="online",
                current_city="Lagos",
                current_city_key="lagos",
                current_lat=6.5300,
                current_lng=3.3850,
                last_location_at=datetime.now(timezone.utc),
                verification_status="verified",
                driver_onboarding_complete=True,
                vehicle_type="bike",
                vehicle_size_class="small",
                vehicle_wheels=2,
                vehicle_plate="LND-221-FT",
                wallet_balance=5000.00,
                min_wallet_balance=300.00,
                max_active_orders=2,
                kyc_verified=True,
                identity_verified=True,
                driver_licence_verified=True,
            )
            db.add(fleet_driver)
            await db.flush()
            db.add(Asset(
                id=str(uuid.uuid4()),
                owner_id=fleet_driver.id,
                name="Kunle's Dispatch Bike",
                asset_type="bike",
                status="available",
                city="Lagos",
                state="Lagos",
                lat=6.5300,
                lng=3.3850,
                registration_number="LND-221-FT",
                size_class="small",
                wheeler_type=2,
                price_per_km=80.00,
                is_trusted=True,
            ))
            print("Created managed fleet driver: fleet@strapq.com / password123")
        else:
            fleet_driver.driver_status = "online"
            fleet_driver.last_location_at = datetime.now(timezone.utc)
            fleet_driver.company_id = provider.id
            print("Managed fleet driver already exists, set to online.")

        await db.commit()
        print("\nSeed completed successfully!")

if __name__ == "__main__":
    asyncio.run(seed())
