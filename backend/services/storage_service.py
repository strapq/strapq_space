# /app/backend/services/storage_service.py
# File storage — Cloudflare R2 (S3-compatible) in production, local disk fallback in development.
#
# Two access classes:
#   PRIVATE (identity / compliance docs): stored in R2_PRIVATE_BUCKET. The DB stores a reference
#       of the form "private:<key>" — never a URL. Readable only via short-lived presigned URLs
#       generated on demand for the owner or an admin (see resolve_url).
#   PUBLIC (logos, vehicle/asset photos, videos): stored in R2_PUBLIC_BUCKET and served from
#       R2_PUBLIC_BASE_URL. The DB stores the full public URL.
#
# Object keys: "<user_id>/<category>/<cam|up>_<uuid><ext>" — the leading user_id is used for
# ownership checks; the cam_/up_ prefix records at upload time whether the file came from the
# in-app live camera or a file picker (camera-only KYC / storage photos are checked against it).

import asyncio
import mimetypes
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Optional

import jwt

from config import (
    SECRET_KEY, ALGORITHM, API_PUBLIC_URL, logger,
    STORAGE_BACKEND, LOCAL_STORAGE_DIR, PRIVATE_URL_TTL_SECONDS,
    R2_ENDPOINT_URL, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY,
    R2_PRIVATE_BUCKET, R2_PUBLIC_BUCKET, R2_PUBLIC_BASE_URL,
)

PRIVATE_PREFIX = "private:"

# ── Access classes ──
PRIVATE_CATEGORIES = {
    "nin", "licences", "cac", "selfies", "certifications", "documents",
    "vehicle_papers", "proof_of_address", "insurance", "operating_licence",
}
PUBLIC_CATEGORIES = {"photos", "logos", "vehicles", "assets", "videos"}
ALL_CATEGORIES = PRIVATE_CATEGORIES | PUBLIC_CATEGORIES

_EXT_BY_TYPE = {
    "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif",
    "application/pdf": ".pdf", "video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov",
}


def is_private_category(category: str) -> bool:
    return category in PRIVATE_CATEGORIES


def is_private_ref(value: Optional[str]) -> bool:
    return bool(value) and value.startswith(PRIVATE_PREFIX)


def key_from_ref(value: str) -> Optional[str]:
    """Extract the object key from a stored reference (private ref or public URL we issued)."""
    if not value:
        return None
    if value.startswith(PRIVATE_PREFIX):
        return value[len(PRIVATE_PREFIX):]
    for base in filter(None, [R2_PUBLIC_BASE_URL, f"{API_PUBLIC_URL}/api/files/public"]):
        if value.startswith(base + "/"):
            return value[len(base) + 1:]
    return None


def owner_id_from_ref(value: str) -> Optional[str]:
    key = key_from_ref(value)
    return key.split("/", 1)[0] if key else None


CAPTURE_SOURCES = ("camera", "upload")
_CAPTURE_PREFIX = {"camera": "cam_", "upload": "up_"}
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")


def build_key(user_id: str, category: str, filename: str = "", content_type: str = "",
              capture: str = "upload") -> str:
    ext = ""
    if filename and "." in filename:
        ext = "." + filename.rsplit(".", 1)[1].lower()[:5]
    if not ext or not ext[1:].isalnum():
        ext = _EXT_BY_TYPE.get(content_type) or mimetypes.guess_extension(content_type or "") or ""
    prefix = _CAPTURE_PREFIX.get(capture, "up_")
    return f"{user_id}/{category}/{prefix}{uuid.uuid4().hex}{ext}"


def capture_source(value: Optional[str]) -> Optional[str]:
    """'camera' | 'upload' as recorded in the object key at upload time (None = not our file)."""
    key = key_from_ref(value or "")
    if not key:
        return None
    name = key.rsplit("/", 1)[-1]
    if name.startswith("cam_"):
        return "camera"
    return "upload"


def category_of(value: Optional[str]) -> Optional[str]:
    key = key_from_ref(value or "")
    parts = key.split("/") if key else []
    return parts[1] if len(parts) >= 3 else None


def is_image_ref(value: Optional[str]) -> bool:
    key = key_from_ref(value or "") or ""
    return key.lower().endswith(IMAGE_EXTS)


def _ref_for(key: str, private: bool) -> str:
    """The value persisted in the DB for a stored object."""
    if private:
        return PRIVATE_PREFIX + key
    if STORAGE_BACKEND == "r2":
        return f"{R2_PUBLIC_BASE_URL}/{key}"
    return f"{API_PUBLIC_URL}/api/files/public/{key}"


# ── Signed tokens (local backend only) ──

def _make_token(purpose: str, key: str, ttl_seconds: int, **extra) -> str:
    payload = {
        "purpose": purpose, "key": key,
        "exp": datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds), **extra,
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str, purpose: str) -> dict:
    """Decode a local-storage token. Raises jwt.InvalidTokenError on failure."""
    payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    if payload.get("purpose") != purpose:
        raise jwt.InvalidTokenError("wrong token purpose")
    return payload


def local_path(key: str, private: bool):
    """Resolve a key to a path inside LOCAL_STORAGE_DIR, refusing path traversal."""
    root = (LOCAL_STORAGE_DIR / ("private" if private else "public")).resolve()
    path = (root / key).resolve()
    if root not in path.parents:
        raise ValueError("invalid key")
    return path


# ── R2 client ──

@lru_cache(maxsize=1)
def _s3():
    import boto3
    from botocore.config import Config
    return boto3.client(
        "s3",
        endpoint_url=R2_ENDPOINT_URL,
        aws_access_key_id=R2_ACCESS_KEY_ID,
        aws_secret_access_key=R2_SECRET_ACCESS_KEY,
        region_name="auto",
        config=Config(signature_version="s3v4", retries={"max_attempts": 3}),
    )


def _bucket(private: bool) -> str:
    return R2_PRIVATE_BUCKET if private else R2_PUBLIC_BUCKET


class StorageError(Exception):
    """A storage failure with a code we can show / act on (no secrets)."""

    def __init__(self, code: str, message: str, status: int = 503):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


_R2_HINTS = {
    "NoSuchBucket": "the bucket name in R2_PUBLIC_BUCKET / R2_PRIVATE_BUCKET doesn't exist",
    "AccessDenied": "the R2 API token can't write to this bucket (give it Object Read & Write)",
    "InvalidAccessKeyId": "R2_ACCESS_KEY_ID is wrong (use the S3 Access Key ID, not the API token)",
    "SignatureDoesNotMatch": "R2_SECRET_ACCESS_KEY is wrong, or R2_ENDPOINT_URL includes a bucket path",
    "InvalidArgument": "R2 rejected the request parameters",
    "EntityTooLarge": "the file is too large",
    "Unauthorized": "the R2 credentials are not valid",
}


def classify_storage_error(e: Exception) -> StorageError:
    """Turn boto/botocore errors into StorageError(code, message)."""
    if isinstance(e, StorageError):
        return e
    code, name = None, type(e).__name__
    resp = getattr(e, "response", None)
    if isinstance(resp, dict):
        code = (resp.get("Error") or {}).get("Code")
    if code:
        hint = _R2_HINTS.get(code, "R2 returned an error")
        return StorageError(code, f"Storage error ({code}): {hint}")
    if name in ("EndpointConnectionError", "ConnectTimeoutError", "ReadTimeoutError", "ConnectionClosedError"):
        return StorageError("Unreachable", "Storage is unreachable (check R2_ACCOUNT_ID / R2_ENDPOINT_URL)")
    if name in ("NoCredentialsError", "PartialCredentialsError"):
        return StorageError("NoCredentials", "Storage credentials are missing (R2_ACCESS_KEY_ID / R2_SECRET_ACCESS_KEY)")
    if isinstance(e, (PermissionError, OSError)):
        return StorageError("DiskError", "The server could not write the file to disk")
    return StorageError(name, "Storage failed unexpectedly")


async def check_buckets() -> dict:
    """Health probe: can we reach both buckets? Returns per-bucket 'ok' or an error code."""
    if STORAGE_BACKEND != "r2":
        return {"backend": STORAGE_BACKEND, "public": "local", "private": "local"}
    out = {"backend": "r2", "endpoint_host": (R2_ENDPOINT_URL or "").split("://")[-1],
           "public_base_url_set": bool(R2_PUBLIC_BASE_URL)}
    for label, private in (("public", False), ("private", True)):
        bucket = _bucket(private)
        if not bucket:
            out[label] = "missing bucket name"
            continue
        try:
            await asyncio.to_thread(_s3().head_bucket, Bucket=bucket)
            out[label] = "ok"
        except Exception as e:  # noqa: BLE001
            out[label] = classify_storage_error(e).code
    return out


# ── Public API ──

async def upload_bytes(
    data: bytes, user_id: str, category: str, filename: str = "", content_type: str = "application/octet-stream",
    capture: str = "upload",
) -> dict:
    """Store a file server-side. Returns {url, ref, key, access, bytes, content_type, capture}."""
    private = is_private_category(category)
    key = build_key(user_id, category, filename, content_type, capture)

    try:
        if STORAGE_BACKEND == "r2":
            if not (_bucket(private) and R2_ENDPOINT_URL and R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY):
                raise StorageError("NotConfigured", "Storage is not configured (set the R2_* variables)")
            await asyncio.to_thread(
                _s3().put_object,
                Bucket=_bucket(private), Key=key, Body=data, ContentType=content_type,
                CacheControl="private, no-store" if private else "public, max-age=31536000, immutable",
            )
        else:
            path = local_path(key, private)
            path.parent.mkdir(parents=True, exist_ok=True)
            await asyncio.to_thread(path.write_bytes, data)
    except Exception as e:  # noqa: BLE001
        err = classify_storage_error(e)
        logger.error("storage upload failed [%s] bucket=%s key=%s: %r", err.code,
                     _bucket(private) if STORAGE_BACKEND == "r2" else "local", key, e)
        raise err from e

    ref = _ref_for(key, private)
    return {
        "ref": ref,
        "url": resolve_url(ref),       # viewable URL (signed + short-lived if private)
        "key": key,
        "access": "private" if private else "public",
        "bytes": len(data),
        "content_type": content_type,
        "capture": capture_source(ref),
    }


def presign_upload(user_id: str, category: str, filename: str, content_type: str, ttl_seconds: int = 900,
                   capture: str = "upload") -> dict:
    """Direct browser upload: client PUTs the raw file to `upload_url` with the given headers."""
    private = is_private_category(category)
    key = build_key(user_id, category, filename, content_type, capture)

    if STORAGE_BACKEND == "r2":
        upload_url = _s3().generate_presigned_url(
            "put_object",
            Params={"Bucket": _bucket(private), "Key": key, "ContentType": content_type},
            ExpiresIn=ttl_seconds,
        )
    else:
        token = _make_token("upload", key, ttl_seconds, private=private, content_type=content_type)
        upload_url = f"{API_PUBLIC_URL}/api/files/upload/{token}"

    return {
        "upload_url": upload_url,
        "method": "PUT",
        "headers": {"Content-Type": content_type},
        "ref": _ref_for(key, private),
        "key": key,
        "access": "private" if private else "public",
        "expires_in_seconds": ttl_seconds,
    }


def resolve_url(ref: Optional[str], ttl_seconds: int = PRIVATE_URL_TTL_SECONDS, download: bool = False) -> Optional[str]:
    """Turn a stored reference into a URL the browser can load.

    Public URLs (and legacy external URLs) are returned unchanged. Private refs get a
    short-lived signed URL. Callers MUST check authorisation before resolving private refs.
    """
    if not ref:
        return None
    if not is_private_ref(ref):
        return ref
    key = key_from_ref(ref)
    try:
        if STORAGE_BACKEND == "r2":
            params = {"Bucket": R2_PRIVATE_BUCKET, "Key": key}
            if download:
                params["ResponseContentDisposition"] = f'attachment; filename="{key.rsplit("/", 1)[-1]}"'
            return _s3().generate_presigned_url("get_object", Params=params, ExpiresIn=ttl_seconds)
        token = _make_token("read", key, ttl_seconds, download=download)
        return f"{API_PUBLIC_URL}/api/files/private?token={token}"
    except Exception as e:  # never let a signing error break a page render
        logger.error("Failed to sign URL for %s: %s", key, e)
        return None


async def delete_ref(ref: str) -> bool:
    key = key_from_ref(ref)
    if not key:
        return False
    private = is_private_ref(ref)
    try:
        if STORAGE_BACKEND == "r2":
            await asyncio.to_thread(_s3().delete_object, Bucket=_bucket(private), Key=key)
        else:
            path = local_path(key, private)
            if path.exists():
                path.unlink()
        return True
    except Exception as e:
        logger.error("Delete failed for %s: %s", key, e)
        return False


async def exists(ref: str) -> bool:
    """Check that an object referenced by `ref` actually exists (used after direct uploads)."""
    key = key_from_ref(ref)
    if not key:
        return False
    private = is_private_ref(ref)
    if STORAGE_BACKEND == "r2":
        try:
            await asyncio.to_thread(_s3().head_object, Bucket=_bucket(private), Key=key)
            return True
        except Exception:
            return False
    return local_path(key, private).exists()


def can_access(ref: str, user) -> bool:
    """Owner or admin may read a private file."""
    if not is_private_ref(ref):
        return True
    return "admin" in (user.roles or []) or owner_id_from_ref(ref) == user.id
