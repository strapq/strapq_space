# /app/backend/services/v1/envelope.py
# Standardised response envelope for all /v1/* endpoints.
# Every public API response follows the same shape — success or error.

import uuid
from datetime import datetime, timezone
from typing import Any, Optional


def _request_id() -> str:
    return f"req_{uuid.uuid4().hex[:12]}"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def success(
    data: Any,
    *,
    pagination: Optional[dict] = None,
    status_code: int = 200,
) -> dict:
    """
    Wrap a successful result in the standard envelope.

    Returns:
        {
            "ok": true,
            "data": <data>,
            "meta": { "request_id": "...", "timestamp": "..." }
        }
    """
    meta = {
        "request_id": _request_id(),
        "timestamp": _now_iso(),
    }
    if pagination:
        meta["pagination"] = pagination

    return {"ok": True, "data": data, "meta": meta}


def error(
    code: str,
    message: str,
    *,
    details: Optional[dict] = None,
    http_status: int = 400,
) -> dict:
    """
    Build an error envelope.  Caller should raise HTTPException with this body.

    Returns:
        {
            "ok": false,
            "error": { "code": "...", "message": "...", "details": {...} },
            "meta": { "request_id": "...", "timestamp": "..." }
        }
    """
    err: dict = {"code": code, "message": message}
    if details:
        err["details"] = details

    return {
        "ok": False,
        "error": err,
        "meta": {
            "request_id": _request_id(),
            "timestamp": _now_iso(),
        },
    }


def paginated_list(
    items: list,
    total: int,
    page: int,
    per_page: int,
) -> dict:
    """Convenience wrapper for paginated list responses."""
    return success(
        items,
        pagination={
            "total": total,
            "page": page,
            "per_page": per_page,
            "has_more": (page * per_page) < total,
        },
    )
