# /app/backend/routers/uploads.py
# File upload endpoints — Cloudflare R2 (local-disk fallback in development).
#
# Response contract (all upload endpoints):
#   url          → the value to PERSIST (public URL, or "private:<key>" for private docs)
#   preview_url  → a URL the browser can display right now (short-lived signed URL for private docs)
#   key, access, bytes, content_type
#   public_id    → alias of `url`, kept for backward compatibility with older clients
#
# Access control:
#   PUBLIC categories  (anyone can view URL): photos, logos, vehicles, assets, videos
#   PRIVATE categories (signed URL, owner/admin only): nin, licences, cac, selfies, certifications,
#                       documents, vehicle_papers, proof_of_address, insurance, operating_licence

from typing import Optional
import logging

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form, Query
from pydantic import BaseModel

from dependencies import get_current_user
from models import User
from services import storage_service as storage

logger = logging.getLogger("strapq")

router = APIRouter(tags=["Uploads"])

# ── Size limits ──
MAX_IMAGE_SIZE = 5 * 1024 * 1024       # 5 MB
MAX_DOCUMENT_SIZE = 10 * 1024 * 1024    # 10 MB
MAX_VIDEO_SIZE = 50 * 1024 * 1024       # 50 MB

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ALLOWED_DOCUMENT_TYPES = {"application/pdf", "image/jpeg", "image/png", "image/webp"}
ALLOWED_VIDEO_TYPES = {"video/mp4", "video/webm", "video/quicktime"}

VALID_IMAGE_CATEGORIES = {"photos", "logos", "vehicles", "selfies", "assets", "nin", "licences",
                          "vehicle_papers", "proof_of_address", "cac", "insurance", "operating_licence"}
VALID_DOCUMENT_CATEGORIES = {"documents", "nin", "licences", "cac", "certifications",
                             "vehicle_papers", "proof_of_address", "insurance", "operating_licence"}
VALID_VIDEO_CATEGORIES = {"videos", "assets"}

KIND_RULES = {
    "image": (ALLOWED_IMAGE_TYPES, VALID_IMAGE_CATEGORIES, MAX_IMAGE_SIZE),
    "document": (ALLOWED_DOCUMENT_TYPES, VALID_DOCUMENT_CATEGORIES, MAX_DOCUMENT_SIZE),
    "video": (ALLOWED_VIDEO_TYPES, VALID_VIDEO_CATEGORIES, MAX_VIDEO_SIZE),
}


_EXT_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp",
              "gif": "image/gif", "pdf": "application/pdf", "mp4": "video/mp4", "webm": "video/webm",
              "mov": "video/quicktime"}


def _normalize_type(content_type: Optional[str], filename: Optional[str], kind: str) -> str:
    """Phones sometimes send 'image/jpg', 'image/pjpeg' or an empty/octet-stream type for camera
    shots — use a canonical type (falling back to the file extension) so valid photos aren't refused."""
    ct = (content_type or "").split(";")[0].strip().lower()
    ct = {"image/jpg": "image/jpeg", "image/pjpeg": "image/jpeg", "image/x-png": "image/png"}.get(ct, ct)
    if not ct or ct == "application/octet-stream":
        ext = (filename or "").rsplit(".", 1)[-1].lower() if "." in (filename or "") else ""
        ct = _EXT_TYPES.get(ext, ct or "application/octet-stream")
    if ct in ("image/heic", "image/heif"):
        raise HTTPException(400, "HEIC photos aren't supported — the app converts photos to JPG; please update "
                                 "the page and try again, or set your camera to 'Most compatible'")
    return ct


def _validate(kind: str, content_type: str, category: str, size: Optional[int] = None):
    types, categories, max_size = KIND_RULES[kind]
    if content_type not in types:
        raise HTTPException(400, f"Invalid file type: {content_type}. Allowed: {', '.join(sorted(types))}")
    if category not in categories:
        raise HTTPException(400, f"Invalid category. Must be one of: {', '.join(sorted(categories))}")
    if size is not None and size > max_size:
        raise HTTPException(400, f"File too large. Maximum size: {max_size // (1024 * 1024)} MB")


def _response(result: dict) -> dict:
    return {
        "status": "success",
        "url": result["ref"],
        "public_id": result["ref"],
        "preview_url": result["url"],
        "key": result["key"],
        "access": result["access"],
        "bytes": result["bytes"],
        "content_type": result["content_type"],
    }


def _capture(value: Optional[str]) -> str:
    value = (value or "upload").strip().lower()
    if value not in storage.CAPTURE_SOURCES:
        raise HTTPException(400, "capture must be 'camera' (in-app live camera) or 'upload'")
    return value


async def _handle_upload(kind: str, file: UploadFile, category: str, user: User, capture: str = "upload") -> dict:
    content_type = _normalize_type(file.content_type, file.filename, kind)
    capture = _capture(capture)
    if capture == "camera" and content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(400, "Camera captures must be images")
    _validate(kind, content_type, category)
    contents = await file.read()
    if not contents:
        raise HTTPException(400, "The file is empty — take the photo again or pick another file")
    _validate(kind, content_type, category, len(contents))
    try:
        result = await storage.upload_bytes(
            contents, user_id=user.id, category=category,
            filename=file.filename or kind, content_type=content_type, capture=capture,
        )
        return {**_response(result), "capture": result.get("capture")}
    except storage.StorageError as e:
        # Logged with the bucket + error code in storage_service. 503 (not 500): it's the storage
        # provider / configuration, and the message says which.
        raise HTTPException(status_code=e.status, detail=f"Upload failed: {e.message}")
    except Exception:
        logger.exception("%s upload failed for user %s", kind, user.id)
        raise HTTPException(status_code=502, detail="Upload failed. Please try again.")


@router.post("/api/uploads/image")
async def upload_image_endpoint(
    file: UploadFile = File(...),
    category: str = Form(default="photos"),
    capture: str = Form(default="upload"),
    user: User = Depends(get_current_user),
):
    """Upload an image (JPEG, PNG, WebP, GIF). Max 5 MB.
    `capture=camera` marks a photo taken with the in-app live camera (required for camera-only
    KYC documents, selfies and storage photos)."""
    return await _handle_upload("image", file, category, user, capture)


@router.post("/api/uploads/document")
async def upload_document_endpoint(
    file: UploadFile = File(...),
    category: str = Form(default="documents"),
    capture: str = Form(default="upload"),
    user: User = Depends(get_current_user),
):
    """Upload a document (PDF, JPEG, PNG, WebP). Max 10 MB. NIN, licences, CAC, vehicle papers, etc."""
    return await _handle_upload("document", file, category, user, capture)


@router.post("/api/uploads/video")
async def upload_video_endpoint(
    file: UploadFile = File(...),
    category: str = Form(default="videos"),
    user: User = Depends(get_current_user),
):
    """Upload a video (MP4, WebM, MOV). Max 50 MB. Public (asset walkthroughs)."""
    return await _handle_upload("video", file, category, user)


class PresignRequest(BaseModel):
    category: str = "photos"
    filename: str = "file"
    content_type: str
    size: Optional[int] = None
    capture: Optional[str] = "upload"


@router.post("/api/uploads/presigned")
async def get_presigned_upload(body: PresignRequest, user: User = Depends(get_current_user)):
    """
    Direct browser → storage upload (best for large files).

    1. Call this with the file's name, content type and size.
    2. `PUT` the raw file bytes to `upload_url` with the returned `headers`.
    3. Persist the returned `url` (e.g. send it with your profile/verification update).
    """
    kind = ("video" if body.content_type in ALLOWED_VIDEO_TYPES
            else "image" if body.category in VALID_IMAGE_CATEGORIES and body.content_type in ALLOWED_IMAGE_TYPES
            else "document")
    _validate(kind, body.content_type, body.category, body.size)
    capture = _capture(body.capture)
    if capture == "camera" and body.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(400, "Camera captures must be images")
    params = storage.presign_upload(user.id, body.category, body.filename, body.content_type, capture=capture)
    return {"status": "success", **params, "url": params["ref"], "public_id": params["ref"]}


# ==================== SIGNED URL ACCESS (FOR PRIVATE FILES) ====================

@router.post("/api/uploads/signed-url")
async def get_signed_access_url(
    public_id: str = Query(..., description="The stored file reference (the `url` returned at upload)"),
    download: bool = Query(default=False),
    user: User = Depends(get_current_user),
):
    """Get a short-lived URL to view a private file. Owners and admins only."""
    if not storage.can_access(public_id, user):
        raise HTTPException(status_code=403, detail="You can only access your own private files")
    url = storage.resolve_url(public_id, download=download)
    if not url:
        raise HTTPException(status_code=500, detail="Failed to generate access URL")
    return {"status": "success", "signed_url": url, "expires_in_seconds": storage.PRIVATE_URL_TTL_SECONDS}


@router.delete("/api/uploads")
async def delete_upload(
    public_id: str = Query(..., description="The stored file reference"),
    user: User = Depends(get_current_user),
):
    """Delete one of your uploaded files."""
    if storage.owner_id_from_ref(public_id) != user.id:
        raise HTTPException(status_code=403, detail="You can only delete your own uploads")
    if not await storage.delete_ref(public_id):
        raise HTTPException(status_code=500, detail="Delete failed")
    return {"status": "success", "result": "ok"}
