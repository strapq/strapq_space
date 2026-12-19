# /app/backend/config.py
# Centralized configuration — reads from environment, fails fast if critical vars are missing.

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv(Path(__file__).parent / '.env')

# ====== Logging ======
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("strapq")

# ====== Environment ======
# "development" enables conveniences (create_all on startup, local file storage fallback).
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'development').lower()
IS_PRODUCTION = ENVIRONMENT == 'production'

# ====== JWT ======
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    if IS_PRODUCTION:
        raise RuntimeError("SECRET_KEY must be set when ENVIRONMENT=production")
    # Allow fallback ONLY in dev; print a loud warning
    SECRET_KEY = 'strapq-dev-secret-key-CHANGE-ME'
    logger.warning("=" * 60)
    logger.warning("⚠️  SECRET_KEY not set — using insecure dev default!")
    logger.warning("   Set SECRET_KEY in .env before deploying to production.")
    logger.warning("=" * 60)

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

# ====== Paystack ======
PAYSTACK_SECRET_KEY = os.environ.get('PAYSTACK_SECRET_KEY', '')
# Bank for Paystack Dedicated Virtual Accounts: wema-bank | titan-paystack (live), test-bank (test keys)
PAYSTACK_DVA_BANK = os.environ.get('PAYSTACK_DVA_BANK', 'wema-bank')
PAYSTACK_PUBLIC_KEY = os.environ.get('PAYSTACK_PUBLIC_KEY', '')
if IS_PRODUCTION and not PAYSTACK_SECRET_KEY:
    # Without it every webhook signature check is meaningless and payouts fail
    raise RuntimeError("PAYSTACK_SECRET_KEY must be set when ENVIRONMENT=production")

# ====== VAPID (Push Notifications) ======
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', '')
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', '')
VAPID_SUBJECT = os.environ.get('VAPID_SUBJECT', 'mailto:admin@strapq.com')

# ====== CORS ======
CORS_ORIGINS_ENV = os.environ.get('CORS_ORIGINS', '')
FRONTEND_URL = os.environ.get('FRONTEND_URL', '').strip().strip('"\'').rstrip('/')
# Optional regex for extra origins, e.g. Vercel preview deploys:
#   CORS_ORIGIN_REGEX=https://strapq(-[a-z0-9-]+)?\.vercel\.app
CORS_ORIGIN_REGEX = os.environ.get('CORS_ORIGIN_REGEX', '').strip().strip('"\'') or None

LOCAL_DEV_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:8001",
    "http://127.0.0.1:8001",
]


def normalize_origin(value: str) -> str:
    """Browsers send Origin as scheme://host[:port] — no path, no trailing slash, lower-case.
    Env values are often pasted as 'https://app.vercel.app/' or with quotes; an exact-match
    allow-list then rejects every preflight with HTTP 400 'Disallowed CORS origin'."""
    from urllib.parse import urlsplit
    v = (value or "").strip().strip('"\'').strip()
    if not v:
        return ""
    if "://" not in v:
        v = "https://" + v
    parts = urlsplit(v)
    if not parts.netloc:
        return ""
    return f"{parts.scheme.lower()}://{parts.netloc.lower()}"


def get_cors_origins() -> list[str]:
    """Build the full CORS origins list from env + local dev defaults (normalised, de-duplicated).
    The www / apex counterpart of each custom domain is added too (strapq.com <-> www.strapq.com)."""
    raw = [o for o in CORS_ORIGINS_ENV.replace(";", ",").split(",")]
    if FRONTEND_URL:
        raw.append(FRONTEND_URL)
    origins: list[str] = []

    def _add(o: str):
        if o and o != "https://*" and o not in origins:
            origins.append(o)

    for item in raw:
        o = normalize_origin(item)
        if not o:
            continue
        _add(o)
        scheme, host = o.split("://", 1)
        # www <-> apex for custom domains (not for *.vercel.app / *.onrender.com / localhost)
        if not any(host.endswith(s) for s in (".vercel.app", ".onrender.com", "localhost")) and ":" not in host:
            _add(f"{scheme}://{host[4:]}" if host.startswith("www.") else f"{scheme}://www.{host}")
    # Local dev origins only outside production (a credentialed CORS allow-list
    # should never trust localhost on a live deploy)
    if not IS_PRODUCTION:
        for origin in LOCAL_DEV_ORIGINS:
            _add(origin)
    return origins

# ====== Environment ======
# (ENVIRONMENT / IS_PRODUCTION are defined at the top of this file.)

# Public base URL of this API (used to build links to locally-stored files in dev)
API_PUBLIC_URL = os.environ.get('API_PUBLIC_URL', 'http://localhost:8001').rstrip('/')

# ====== File storage: Cloudflare R2 (S3-compatible) ======
# Two buckets:
#   R2_PRIVATE_BUCKET — identity/compliance docs (NIN, licences, CAC, selfies). Never public;
#                       read only via short-lived presigned URLs.
#   R2_PUBLIC_BUCKET  — logos, vehicle/asset photos, videos. Served from R2_PUBLIC_BASE_URL
#                       (custom domain such as https://cdn.strapq.com or the bucket's r2.dev URL).
def _clean_env(name: str) -> str:
    """Env values pasted into dashboards often carry spaces, quotes or a trailing slash."""
    return (os.environ.get(name) or '').strip().strip('"\'').strip()


def _r2_endpoint(account_id: str, endpoint: str) -> str:
    """The S3 API endpoint WITHOUT a bucket path. Cloudflare's dashboard shows
    'https://<account>.r2.cloudflarestorage.com/<bucket>' — the '/<bucket>' part breaks every
    upload (wrong path / signature), so it is dropped. R2_ACCOUNT_ID pasted as a URL works too."""
    from urllib.parse import urlsplit
    if endpoint:
        parts = urlsplit(endpoint if "://" in endpoint else "https://" + endpoint)
        return f"{parts.scheme}://{parts.netloc}" if parts.netloc else ''
    if account_id:
        acct = account_id
        if "://" in acct or "." in acct:
            acct = urlsplit(acct if "://" in acct else "https://" + acct).netloc.split(".")[0]
        return f"https://{acct}.r2.cloudflarestorage.com"
    return ''


R2_ACCOUNT_ID = _clean_env('R2_ACCOUNT_ID')
R2_ACCESS_KEY_ID = _clean_env('R2_ACCESS_KEY_ID')
R2_SECRET_ACCESS_KEY = _clean_env('R2_SECRET_ACCESS_KEY')
R2_PRIVATE_BUCKET = _clean_env('R2_PRIVATE_BUCKET').strip('/')
R2_PUBLIC_BUCKET = _clean_env('R2_PUBLIC_BUCKET').strip('/')
R2_PUBLIC_BASE_URL = _clean_env('R2_PUBLIC_BASE_URL').rstrip('/')
R2_ENDPOINT_URL = _r2_endpoint(R2_ACCOUNT_ID, _clean_env('R2_ENDPOINT_URL'))
R2_CONFIGURED = all([R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY,
                     R2_PRIVATE_BUCKET, R2_PUBLIC_BUCKET, R2_PUBLIC_BASE_URL])

# Storage backend: "r2" or "local". Defaults to r2 when configured, otherwise local (dev only).
STORAGE_BACKEND = (_clean_env('STORAGE_BACKEND') or ('r2' if R2_CONFIGURED else 'local')).lower()
LOCAL_STORAGE_DIR = Path(os.environ.get('LOCAL_STORAGE_DIR', str(Path(__file__).parent / 'local_uploads')))
PRIVATE_URL_TTL_SECONDS = int(os.environ.get('PRIVATE_URL_TTL_SECONDS', '600'))  # 10 minutes

if IS_PRODUCTION and STORAGE_BACKEND != 'r2':
    # Local disk is ephemeral on most hosts and would serve identity documents unprotected
    raise RuntimeError("ENVIRONMENT=production requires R2 storage (set the R2_* variables)")

# ====== AI / LiteLLM (Phase 4 — placeholder) ======
LITELLM_MODEL = os.environ.get('LITELLM_MODEL', 'gemini/gemini-2.0-flash')
LITELLM_API_KEY = os.environ.get('LITELLM_API_KEY', '')
AI_CACHE_TTL_SECONDS = int(os.environ.get('AI_CACHE_TTL_SECONDS', '3600'))

# ====== Delivery handover (pickup count + recipient code) ======
# When true: accepting a job → 'matched'; only the pickup handover moves it to
# 'in_transit'; and the carrier can only mark 'delivered' by entering the
# recipient's code (POST /api/orders/{id}/deliver). Keep false until the driver
# app ships the code-entry screen.
# Default ON in production (the web + mobile driver apps both have the code-entry step), off for local dev.
REQUIRE_DELIVERY_CODE = os.environ.get('REQUIRE_DELIVERY_CODE', 'true' if IS_PRODUCTION else 'false').strip().lower() in ('1', 'true', 'yes')
DELIVERY_CODE_TTL_HOURS = int(os.environ.get('DELIVERY_CODE_TTL_HOURS', '72'))
DELIVERY_CODE_MAX_ATTEMPTS = 5

# ====== Dispatch cycle (P1-4: stale offer expiry + re-dispatch) ======
# Driver offers left unanswered this long are expired and the slot is refilled.
OFFER_TTL_SECONDS = int(os.environ.get('OFFER_TTL_SECONDS', '300'))
# Only delivery orders created within this window are re-dispatched.
REDISPATCH_MAX_AGE_HOURS = int(os.environ.get('REDISPATCH_MAX_AGE_HOURS', '24'))
# Max orders topped up per cycle (keeps one cycle bounded).
DISPATCH_BATCH_LIMIT = int(os.environ.get('DISPATCH_BATCH_LIMIT', '100'))
# Shared secret for POST /api/scheduler/dispatch-cycle (X-Scheduler-Secret header).
# Unset = endpoint disabled.
SCHEDULER_SECRET = os.environ.get('SCHEDULER_SECRET', '')
# Optional in-process loop (seconds between cycles). 0 = off; use an external cron instead.
DISPATCH_LOOP_SECONDS = int(os.environ.get('DISPATCH_LOOP_SECONDS', '0'))

# ====== Driver search (services/matching.py) ======
# Expanding-radius search around the pickup, in km: the nearest ring with drivers wins;
# wider rings are only searched when the inner ones can't fill the offer slots.
# Default 100 m → 500 m → 1 → 2 → 5 → 10 → 25 → 50 km (50 km is the furthest a driver is offered a job).
def _radius_tiers(raw: str) -> list[float]:
    tiers = sorted({float(x) for x in raw.replace(" ", "").split(",") if x and float(x) > 0})
    if not tiers:
        raise RuntimeError("MATCH_RADIUS_TIERS_KM must list at least one radius in km, e.g. 0.1,0.5,1,5")
    return tiers


MATCH_RADIUS_TIERS_KM = _radius_tiers(os.environ.get('MATCH_RADIUS_TIERS_KM', '0.1,0.5,1,2,5,10,25,50'))
# Drivers whose last GPS fix is older than this are not matched (their position is unreliable).
MATCH_LOCATION_STALE_MINUTES = int(os.environ.get('MATCH_LOCATION_STALE_MINUTES', '30'))

# ====== Negotiation & multi-order drivers ======
# A counter-offer left unanswered this long expires (the offer TTL is paused while negotiating).
NEGOTIATION_TTL_MINUTES = int(os.environ.get('NEGOTIATION_TTL_MINUTES', '10'))
NEGOTIATION_MAX_ROUNDS = 3
# Each side (sender and driver) may send at most this many counter-offers on one negotiation.
# The driver's opening price ("my offer") is not a counter.
NEGOTIATION_MAX_COUNTERS = 2
# "Later" deliveries on the board: at most this many drivers can have a live offer at once.
BOARD_MAX_OFFERS = 5
# Negotiations on "Later" deliveries stay open this long (no driver is waiting at the pickup).
BOARD_NEGOTIATION_TTL_HOURS = 48
# Hard ceiling on accepted-but-unfinished orders a driver may carry at once.
MAX_DRIVER_ACTIVE_ORDERS = 5


# ====== Launch phases (feature flags) ======
# Phase 1 ships businesses, individuals and independent drivers. Everything that
# depends on logistics providers is behind these flags (default off) — the UI
# hides it and the backend rejects writes with 403 feature_disabled.
def _flag(name: str, default: str = 'false') -> bool:
    return os.environ.get(name, default).strip().lower() in ('1', 'true', 'yes')


PROVIDERS_ENABLED = _flag('PROVIDERS_ENABLED')   # logistics companies: listings, carrier pricing, roster
STORAGE_ENABLED = _flag('STORAGE_ENABLED')       # warehouse / cold-storage booking
FLEET_ENABLED = _flag('FLEET_ENABLED')           # fleet management, managed drivers, asset map
IOT_ENABLED = _flag('IOT_ENABLED')               # IoT / telematics ingestion

# Storage listings (Phase 1): storage owners list space for free; businesses send
# requests; the owner accepts (subscription rules below). Payment for the space
# itself happens off-platform. Independent of STORAGE_ENABLED (full booking flow).
STORAGE_LISTINGS_ENABLED = _flag('STORAGE_LISTINGS_ENABLED', 'true')
# Renters pay rent through strapQ (wallet) plus this service fee; owners receive the full rent.
STORAGE_RENTER_FEE_RATE = float(os.environ.get('STORAGE_RENTER_FEE_RATE', '0.03'))
# Legacy owner-side monthly subscription per listing (off: strapQ earns the renter fee instead)
STORAGE_OWNER_SUBSCRIPTION_ENABLED = _flag('STORAGE_OWNER_SUBSCRIPTION_ENABLED', 'false')
STORAGE_MIN_PHOTOS = int(os.environ.get('STORAGE_MIN_PHOTOS', '5'))
# Monthly subscription per listing, charged from the owner's wallet when accepting a
# customer request after the first customer (or once the free month ends).
STORAGE_SUB_FEE_LARGE = float(os.environ.get('STORAGE_SUB_FEE_LARGE', '5000'))   # warehouse, cold storage, fulfilment centre
STORAGE_SUB_FEE_SMALL = float(os.environ.get('STORAGE_SUB_FEE_SMALL', '2000'))   # mini store, mini storage
STORAGE_SUB_PERIOD_DAYS = int(os.environ.get('STORAGE_SUB_PERIOD_DAYS', '30'))
STORAGE_FREE_PERIOD_DAYS = int(os.environ.get('STORAGE_FREE_PERIOD_DAYS', '30'))  # after the first customer

# Independent drivers need at least this much in their wallet to accept a job
# (and the 2% commission must not exceed the balance).
DRIVER_MIN_WALLET_BALANCE = float(os.environ.get('DRIVER_MIN_WALLET_BALANCE', '100'))


# #toggle WhatsApp: OFF until WhatsApp notification sending is implemented and working.
# Turn it on by setting WHATSAPP_ENABLED=true in the environment (no code change needed).
# While off: no WhatsApp notification channel, no WhatsApp preference/number fields in the
# UI, and no "send to recipient on WhatsApp" buttons (frontend reads features.whatsapp).
WHATSAPP_ENABLED = _flag('WHATSAPP_ENABLED', 'false')  # #toggle


# Everyone except individuals (personal accounts) must pass KYC before transacting:
# businesses before sending deliveries, drivers before receiving jobs, storage owners
# before their listing is approved.
REQUIRE_BUSINESS_VERIFICATION = _flag('REQUIRE_BUSINESS_VERIFICATION', 'true')


def feature_flags() -> dict:
    return {
        "providers": PROVIDERS_ENABLED,
        "storage": STORAGE_ENABLED,
        "fleet": FLEET_ENABLED,
        "iot": IOT_ENABLED,
        "storage_listings": STORAGE_LISTINGS_ENABLED,
        "whatsapp": WHATSAPP_ENABLED,
    }


# ====== Deployment sanity ======
# A Postgres (e.g. Supabase) database without ENVIRONMENT=production usually means a
# misconfigured deploy: dev secret key, create_all instead of Alembic, local disk storage.
_DB_URL = os.environ.get('DATABASE_URL', '')
if not IS_PRODUCTION and _DB_URL and 'sqlite' not in _DB_URL:
    logger.warning(
        "DATABASE_URL points at a server database but ENVIRONMENT is '%s'. "
        "Set ENVIRONMENT=production on live deploys (enforces SECRET_KEY, Paystack, R2, no localhost CORS).",
        ENVIRONMENT,
    )

# Password reset links (minutes until the emailed link expires)
PASSWORD_RESET_TTL_MINUTES = int(os.environ.get('PASSWORD_RESET_TTL_MINUTES', '60'))

# ====== Data protection ======
# NIN / licence / bank account numbers are encrypted at rest (services/field_crypto.py).
# Fail at boot rather than at the first KYC submission.
if IS_PRODUCTION and not os.environ.get('FIELD_ENCRYPTION_KEY', '').strip():
    raise RuntimeError(
        "FIELD_ENCRYPTION_KEY must be set when ENVIRONMENT=production. Generate one with: "
        "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
    )
