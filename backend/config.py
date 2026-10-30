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
FRONTEND_URL = os.environ.get('FRONTEND_URL', '')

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

def get_cors_origins() -> list[str]:
    """Build the full CORS origins list from env + local dev defaults."""
    if CORS_ORIGINS_ENV:
        origins = [o.strip() for o in CORS_ORIGINS_ENV.split(',') if o.strip()]
    else:
        origins = []
    # Always include local dev origins (safe — they only work on localhost)
    for origin in LOCAL_DEV_ORIGINS:
        if origin not in origins:
            origins.append(origin)
    # Also include FRONTEND_URL if set
    if FRONTEND_URL and FRONTEND_URL not in origins:
        origins.append(FRONTEND_URL)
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
R2_ACCOUNT_ID = os.environ.get('R2_ACCOUNT_ID', '')
R2_ACCESS_KEY_ID = os.environ.get('R2_ACCESS_KEY_ID', '')
R2_SECRET_ACCESS_KEY = os.environ.get('R2_SECRET_ACCESS_KEY', '')
R2_PRIVATE_BUCKET = os.environ.get('R2_PRIVATE_BUCKET', '')
R2_PUBLIC_BUCKET = os.environ.get('R2_PUBLIC_BUCKET', '')
R2_PUBLIC_BASE_URL = os.environ.get('R2_PUBLIC_BASE_URL', '').rstrip('/')
R2_ENDPOINT_URL = os.environ.get(
    'R2_ENDPOINT_URL',
    f"https://{R2_ACCOUNT_ID}.r2.cloudflarestorage.com" if R2_ACCOUNT_ID else '',
)
R2_CONFIGURED = all([R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY,
                     R2_PRIVATE_BUCKET, R2_PUBLIC_BUCKET, R2_PUBLIC_BASE_URL])

# Storage backend: "r2" or "local". Defaults to r2 when configured, otherwise local (dev only).
STORAGE_BACKEND = os.environ.get('STORAGE_BACKEND', 'r2' if R2_CONFIGURED else 'local').lower()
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
REQUIRE_DELIVERY_CODE = os.environ.get('REQUIRE_DELIVERY_CODE', 'false').strip().lower() in ('1', 'true', 'yes')
DELIVERY_CODE_TTL_HOURS = int(os.environ.get('DELIVERY_CODE_TTL_HOURS', '72'))
DELIVERY_CODE_MAX_ATTEMPTS = 5
