# /app/backend/services/audit.py
# Admin activity log: who did what, to whom, when (NDPA accountability + internal investigations).
# Call record() in the same transaction as the action it describes; it never commits on its own.

from __future__ import annotations

from typing import Optional

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from models import AdminAuditLog, User


def _ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()[:64]
    return (request.client.host if request.client else None)


def record(db: AsyncSession, actor: Optional[User], action: str, *, target_type: Optional[str] = None,
           target_id: Optional[str] = None, summary: Optional[str] = None, meta: Optional[dict] = None,
           request: Optional[Request] = None) -> AdminAuditLog:
    entry = AdminAuditLog(
        actor_id=actor.id if actor else None,
        actor_email=actor.email if actor else None,
        action=action,
        target_type=target_type,
        target_id=target_id,
        summary=(summary or "")[:500] or None,
        meta=meta or None,
        ip=_ip(request),
    )
    db.add(entry)
    return entry

