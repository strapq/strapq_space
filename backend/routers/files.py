# /app/backend/routers/files.py
# Serves files for the LOCAL storage backend (development / no-R2 fallback).
# In production with R2 these routes are unused: public files come from R2_PUBLIC_BASE_URL
# and private files from R2 presigned URLs.

import mimetypes

import jwt
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from config import STORAGE_BACKEND
from services import storage_service as storage

router = APIRouter(tags=["Files"])

MAX_DIRECT_UPLOAD = 50 * 1024 * 1024


def _require_local():
    if STORAGE_BACKEND != "local":
        raise HTTPException(status_code=404, detail="Not found")


def _serve(key: str, private: bool, download: bool = False):
    try:
        path = storage.local_path(key, private)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid file key")
    if not path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    headers = {"Cache-Control": "private, no-store" if private else "public, max-age=86400"}
    return FileResponse(path, media_type=media_type, headers=headers,
                        filename=path.name if download else None)


@router.get("/api/files/public/{key:path}")
async def serve_public_file(key: str):
    _require_local()
    return _serve(key, private=False)


@router.get("/api/files/private")
async def serve_private_file(token: str):
    _require_local()
    try:
        payload = storage.verify_token(token, "read")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=403, detail="Link expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=403, detail="Invalid link")
    return _serve(payload["key"], private=True, download=bool(payload.get("download")))


@router.put("/api/files/upload/{token}")
async def direct_upload(token: str, request: Request):
    """Local equivalent of an R2 presigned PUT."""
    _require_local()
    try:
        payload = storage.verify_token(token, "upload")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=403, detail="Invalid or expired upload link")

    content_type = request.headers.get("content-type", "").split(";")[0].strip()
    if payload.get("content_type") and content_type != payload["content_type"]:
        raise HTTPException(status_code=400, detail="Content-Type does not match the signed upload")

    body = await request.body()
    if len(body) > MAX_DIRECT_UPLOAD:
        raise HTTPException(status_code=413, detail="File too large")

    path = storage.local_path(payload["key"], bool(payload.get("private")))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body)
    return {"status": "success"}
