# /app/backend/server.py
# strapQ Logistics OS — App factory, middleware, and router registration.
# All endpoint logic lives in routers/. All business logic in services/.

import asyncio
import logging
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware

from config import (
    get_cors_origins, logger, IS_PRODUCTION, STORAGE_BACKEND,
    DISPATCH_LOOP_SECONDS, OFFER_TTL_SECONDS, REDISPATCH_MAX_AGE_HOURS, DISPATCH_BATCH_LIMIT,
)
from database import engine, Base, AsyncSessionLocal, add_missing_columns
from dependencies import require_feature

# ==================== APP FACTORY ====================

app = FastAPI(
    title="strapQ Logistics OS",
    version="2.0.0",
    description="Logistics infrastructure platform for African MSMEs",
)

# ==================== MIDDLEWARE ====================
# Starlette runs middleware in REVERSE order of add_middleware(): the LAST one added is the
# OUTERMOST. CORS must be outermost so that
#   - OPTIONS preflights are answered before any other middleware / routing / auth runs, and
#   - every response — including 4xx/5xx and unhandled crashes — carries Access-Control-Allow-Origin
#     (otherwise the browser reports a misleading "CORS error" instead of the real error).

from starlette.middleware.cors import CORSMiddleware as _StarletteCORS
from starlette.responses import JSONResponse
from config import CORS_ORIGIN_REGEX

cors_origins = get_cors_origins()


class LoggingCORSMiddleware(_StarletteCORS):
    """CORSMiddleware that logs WHY a preflight was rejected (Starlette returns a bare 400)."""

    def preflight_response(self, request_headers):
        response = super().preflight_response(request_headers)
        if response.status_code == 400:
            logger.warning(
                "CORS preflight REJECTED (400): origin=%r method=%r headers=%r. "
                "Add this exact origin to CORS_ORIGINS on the API (no trailing slash). Allowed: %s",
                request_headers.get("origin"), request_headers.get("access-control-request-method"),
                request_headers.get("access-control-request-headers"), cors_origins,
            )
        return response


class CatchAllErrorsMiddleware:
    """Pure-ASGI: turn unhandled exceptions into JSON 500 INSIDE the CORS layer, so the browser
    sees the real 500 (with CORS headers) instead of a CORS failure."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        started = False

        async def _send(message):
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive, _send)
        except Exception:
            logger.exception("Unhandled error on %s %s", scope.get("method"), scope.get("path"))
            if started:
                raise
            await JSONResponse({"detail": "Internal server error. Please try again shortly."},
                               status_code=500)(scope, receive, send)


class CollapseSlashesMiddleware:
    """'//api/auth/login' → '/api/auth/login'. A frontend API base URL saved with a trailing slash
    otherwise turns every call into a 404 (which browsers often surface as a confusing CORS error)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and "//" in scope.get("path", ""):
            import re
            path = re.sub(r"/{2,}", "/", scope["path"])
            scope = {**scope, "path": path, "raw_path": path.encode("utf-8")}
        return await self.app(scope, receive, send)


# Innermost → outermost
from services.v1.api_logger import V1APILoggerMiddleware
app.add_middleware(V1APILoggerMiddleware)
app.add_middleware(CatchAllErrorsMiddleware)
app.add_middleware(CollapseSlashesMiddleware)
app.add_middleware(
    LoggingCORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=CORS_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "Content-Disposition"],
    max_age=86400,   # browsers cache the preflight for a day → fewer OPTIONS round-trips
)


# ==================== LIFECYCLE EVENTS ====================

_dispatch_task = None


async def _dispatch_loop():
    """Optional in-process P1-4 dispatch cycle (DISPATCH_LOOP_SECONDS > 0). Prefer an external cron in prod."""
    from services.dispatch_cycle import run_dispatch_cycle
    while True:
        await asyncio.sleep(DISPATCH_LOOP_SECONDS)
        try:
            async with AsyncSessionLocal() as db:
                await run_dispatch_cycle(
                    db,
                    ttl_seconds=OFFER_TTL_SECONDS,
                    max_age_hours=REDISPATCH_MAX_AGE_HOURS,
                    batch_limit=DISPATCH_BATCH_LIMIT,
                )
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error(f"Dispatch loop iteration failed: {e}")


@app.on_event("startup")
async def startup():
    global _dispatch_task
    # Schema is owned by Alembic (`alembic upgrade head` runs before the server starts in prod).
    # create_all is a dev convenience only: it creates missing tables but never adds columns,
    # so relying on it in production silently leaves the schema behind models.py.
    if not IS_PRODUCTION:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            added = await conn.run_sync(add_missing_columns)
        if added:
            logger.info("Dev schema sync added %d column(s): %s", len(added), ", ".join(added))
    if DISPATCH_LOOP_SECONDS > 0:
        _dispatch_task = asyncio.create_task(_dispatch_loop())
    logger.info("=" * 50)
    logger.info("strapQ backend started (%s, storage=%s)", "production" if IS_PRODUCTION else "development", STORAGE_BACKEND)
    if DISPATCH_LOOP_SECONDS > 0:
        logger.info("Dispatch loop: every %ss (offer TTL %ss)", DISPATCH_LOOP_SECONDS, OFFER_TTL_SECONDS)
    logger.info("CORS allowed origins (%d):", len(cors_origins))
    for origin in cors_origins:
        logger.info("  • %s", origin)
    if CORS_ORIGIN_REGEX:
        logger.info("  • regex: %s", CORS_ORIGIN_REGEX)
    if IS_PRODUCTION and not cors_origins and not CORS_ORIGIN_REGEX:
        logger.error("CORS_ORIGINS / FRONTEND_URL are empty — every browser request from the web app will be blocked!")
    logger.info("=" * 50)

@app.on_event("shutdown")
async def shutdown():
    if _dispatch_task:
        _dispatch_task.cancel()
    from services import redis_client
    await redis_client.close()
    await engine.dispose()
    logger.info("strapQ backend shut down")


# ==================== ROUTER REGISTRATION ====================
# Routers gated with require_feature(...) belong to launch Phase 2 (logistics
# providers, storage, fleet, IoT) and return 403 feature_disabled until their
# flag is switched on (config.feature_flags).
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
from routers.notifications_api import router as push_router          # /api/push/* (web push + mobile devices)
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
from routers.notifications import router as inbox_notifications_router  # /api/notifications inbox
from routers.business import router as business_router
from routers.uploads import router as uploads_router
from routers.files import router as files_router
from routers.ai import router as ai_router
from routers.scheduler import router as scheduler_router
from routers.fleet_integration import router as fleet_integration_router
from routers.v1.dispatch import router as v1_dispatch_router
from routers.v1.stores import router as v1_stores_router
from routers.commerce import router as commerce_router
from routers.team import router as team_router
from routers.storage_listings import router as storage_listings_router
from routers.admin_storage import router as admin_storage_router
from routers.admin_team import router as admin_team_router
from routers.support import router as support_router
from routers.order_live import router as order_live_router
from routers.recipients import router as recipients_router
from routers.recipient_tracker import router as recipient_tracker_router
from routers.board import router as board_router
from routers.my_drivers import router as my_drivers_router
from routers.return_trips import router as return_trips_router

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
# Deprecated carrier-quote API (needs a logistics partner) → use /v1/shipments
app.include_router(external_router, dependencies=[Depends(require_feature("providers"))])
app.include_router(partners_router)
app.include_router(analytics_router)
app.include_router(qr_router)
app.include_router(wallet_router)
app.include_router(push_router)
app.include_router(payments_router)
app.include_router(ecommerce_router)
app.include_router(dashboard_router)
app.include_router(recommendations_router)
app.include_router(price_alerts_router, dependencies=[Depends(require_feature("storage"))])
app.include_router(health_router)
app.include_router(geocoding_router)
app.include_router(chat_router)
app.include_router(confirmation_router)
app.include_router(handover_router)
app.include_router(marketplace_router, dependencies=[Depends(require_feature("storage"))])
app.include_router(staff_router, dependencies=[Depends(require_feature("storage"))])
app.include_router(documents_router)
app.include_router(iot_router, dependencies=[Depends(require_feature("iot"))])
app.include_router(verification_router)
app.include_router(fleet_router, dependencies=[Depends(require_feature("fleet"))])
app.include_router(admin_verification_router)
app.include_router(negotiation_router)
app.include_router(settlement_router)
app.include_router(admin_dashboard_router)
app.include_router(driver_vehicle_router)
app.include_router(schedules_router, dependencies=[Depends(require_feature("providers"))])
app.include_router(inbox_notifications_router)
app.include_router(business_router)
app.include_router(uploads_router)
app.include_router(files_router)
app.include_router(ai_router)
app.include_router(scheduler_router)
app.include_router(commerce_router)
app.include_router(team_router)
app.include_router(admin_storage_router)      # admin approval before listings go live
app.include_router(admin_team_router)         # super admin manages admins; admin activity log
app.include_router(support_router)            # issue desk (users report, admins resolve)
app.include_router(order_live_router)         # live order view: driver, GPS, payment method, chat state
app.include_router(recipients_router)         # recent recipients + 'is the recipient on strapQ?'
app.include_router(recipient_tracker_router)  # /api/r/{token}: off-platform recipient tracker (last-4 unlock)
app.include_router(storage_listings_router)   # storage listings (Phase 1: list + request)
app.include_router(board_router)              # /api/driver/board: "Later" deliveries (max 5 offers)
app.include_router(my_drivers_router)         # /api/my-drivers: sender's saved drivers
app.include_router(return_trips_router)       # return trips on state corridors (4-wheelers+)

# ── V1 Public Infrastructure API ──
app.include_router(v1_shipments_router)
app.include_router(v1_tracking_router)
app.include_router(v1_rates_router)
app.include_router(v1_webhooks_router)
app.include_router(v1_storage_router, dependencies=[Depends(require_feature("storage"))])
app.include_router(v1_fleet_router, dependencies=[Depends(require_feature("fleet"))])
app.include_router(v1_accounts_router)
app.include_router(v1_stores_router)
app.include_router(v1_dispatch_router, dependencies=[Depends(require_feature("providers"))])
app.include_router(fleet_integration_router, dependencies=[Depends(require_feature("fleet"))])

