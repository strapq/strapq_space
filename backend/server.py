# /app/backend/server.py
# strapQ Logistics OS — App factory, middleware, and router registration.
# All endpoint logic lives in routers/. All business logic in services/.

import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import get_cors_origins, logger, IS_PRODUCTION, STORAGE_BACKEND
from database import engine, Base

# ==================== APP FACTORY ====================

app = FastAPI(
    title="strapQ Logistics OS",
    version="2.0.0",
    description="Logistics infrastructure platform for African MSMEs",
)

# ==================== CORS MIDDLEWARE ====================

cors_origins = get_cors_origins()

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],
)

# ── V1 API Call Logging Middleware ──
from services.v1.api_logger import V1APILoggerMiddleware
app.add_middleware(V1APILoggerMiddleware)


# ==================== LIFECYCLE EVENTS ====================

@app.on_event("startup")
async def startup():
    # Schema is owned by Alembic (`alembic upgrade head` runs before the server starts in prod).
    # create_all is a dev convenience only: it creates missing tables but never adds columns,
    # so relying on it in production silently leaves the schema behind models.py.
    if not IS_PRODUCTION:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    logger.info("=" * 50)
    logger.info("strapQ backend started (%s, storage=%s)", "production" if IS_PRODUCTION else "development", STORAGE_BACKEND)
    logger.info("CORS allowed origins (%d):", len(cors_origins))
    for origin in cors_origins:
        logger.info("  • %s", origin)
    logger.info("=" * 50)

@app.on_event("shutdown")
async def shutdown():
    await engine.dispose()
    logger.info("strapQ backend shut down")


# ==================== ROUTER REGISTRATION ====================
# Each router is a self-contained module with its own endpoints.
# Import order doesn't matter — FastAPI resolves routes at startup.

from routers.auth import router as auth_router
from routers.users import router as users_router
from routers.assets import router as assets_router
from routers.slots import router as slots_router
from routers.orders import router as orders_router
from routers.drivers import router as drivers_router
from routers.tracking import router as tracking_router
from routers.api_keys import router as api_keys_router
from routers.external import router as external_router
from routers.partners import router as partners_router
from routers.analytics import router as analytics_router
from routers.qr import router as qr_router
from routers.wallet import router as wallet_router
from routers.notifications_api import router as notifications_router
from routers.payments import router as payments_router
from routers.ecommerce import router as ecommerce_router
from routers.dashboard import router as dashboard_router
from routers.recommendations import router as recommendations_router
from routers.price_alerts import router as price_alerts_router
from routers.health import router as health_router
from routers.geocoding import router as geocoding_router
from routers.chat import router as chat_router
from routers.confirmation import router as confirmation_router
from routers.handover import router as handover_router
from routers.marketplace import router as marketplace_router
from routers.staff import router as staff_router
from routers.documents import router as documents_router
from routers.iot import router as iot_router
from routers.verification import router as verification_router
from routers.fleet import router as fleet_router
from routers.admin_verification import router as admin_verification_router
from routers.negotiation import router as negotiation_router
from routers.settlement import router as settlement_router
from routers.admin_dashboard import router as admin_dashboard_router
from routers.driver_vehicle import router as driver_vehicle_router
from routers.schedules import router as schedules_router
from routers.business import router as business_router
from routers.uploads import router as uploads_router
from routers.files import router as files_router
from routers.ai import router as ai_router

# ── V1 Public Infrastructure API ──
from routers.v1.shipments import router as v1_shipments_router
from routers.v1.tracking import router as v1_tracking_router
from routers.v1.rates import router as v1_rates_router
from routers.v1.webhooks import router as v1_webhooks_router
from routers.v1.storage import router as v1_storage_router
from routers.v1.fleet import router as v1_fleet_router
from routers.v1.accounts import router as v1_accounts_router

app.include_router(auth_router)
app.include_router(users_router)
app.include_router(assets_router)
app.include_router(slots_router)
app.include_router(orders_router)
app.include_router(drivers_router)
app.include_router(tracking_router)
app.include_router(api_keys_router)
app.include_router(external_router)
app.include_router(partners_router)
app.include_router(analytics_router)
app.include_router(qr_router)
app.include_router(wallet_router)
app.include_router(notifications_router)
app.include_router(payments_router)
app.include_router(ecommerce_router)
app.include_router(dashboard_router)
app.include_router(recommendations_router)
app.include_router(price_alerts_router)
app.include_router(health_router)
app.include_router(geocoding_router)
app.include_router(chat_router)
app.include_router(confirmation_router)
app.include_router(handover_router)
app.include_router(marketplace_router)
app.include_router(staff_router)
app.include_router(documents_router)
app.include_router(iot_router)
app.include_router(verification_router)
app.include_router(fleet_router)
app.include_router(admin_verification_router)
app.include_router(negotiation_router)
app.include_router(settlement_router)
app.include_router(admin_dashboard_router)
app.include_router(driver_vehicle_router)
app.include_router(schedules_router)
app.include_router(business_router)
app.include_router(uploads_router)
app.include_router(files_router)
app.include_router(ai_router)

# ── V1 Public Infrastructure API ──
app.include_router(v1_shipments_router)
app.include_router(v1_tracking_router)
app.include_router(v1_rates_router)
app.include_router(v1_webhooks_router)
app.include_router(v1_storage_router)
app.include_router(v1_fleet_router)
app.include_router(v1_accounts_router)

