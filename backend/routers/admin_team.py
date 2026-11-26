# /app/backend/routers/admin_team.py
# strapQ platform admins + the admin activity log.
#
#   GET    /api/admin/me                    who am I (is_super_admin)
#   GET    /api/admin/admins                list admins                         (super admin)
#   POST   /api/admin/admins   {email}      make an existing account an admin   (super admin)
#   DELETE /api/admin/admins/{user_id}      remove an admin                     (super admin)
#   GET    /api/admin/audit-log             activity log (filter: action, actor_id, target_id)  (any admin)
#
# The super admin is created once on the server (python manage_admin.py bootstrap-super …).

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import require_admin, require_super_admin, is_super_admin, notify_user
from models import AdminAuditLog, User
from services.audit import record

router = APIRouter(tags=["Admin — Team & audit"])


def _admin_row(u: User) -> dict:
    return {"id": u.id, "email": u.email, "full_name": u.full_name, "phone": u.phone,
            "is_super_admin": is_super_admin(u),
            "created_at": u.created_at.isoformat() if getattr(u, "created_at", None) else None}


@router.get("/api/admin/me")
async def admin_me(admin: User = Depends(require_admin)):
    return {**_admin_row(admin), "permissions": {"manage_admins": is_super_admin(admin)}}


@router.get("/api/admin/admins")
async def list_admins(admin: User = Depends(require_super_admin), db: AsyncSession = Depends(get_db)):
    users = (await db.execute(select(User).order_by(User.created_at))).scalars().all()
    return {"admins": [_admin_row(u) for u in users if "admin" in (u.roles or [])]}


class AddAdmin(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)


@router.post("/api/admin/admins")
async def add_admin(body: AddAdmin, request: Request, admin: User = Depends(require_super_admin),
                    db: AsyncSession = Depends(get_db)):
    target = (await db.execute(select(User).where(func.lower(User.email) == body.email.strip().lower()))).scalars().first()
    if not target:
        raise HTTPException(status_code=404, detail="No strapQ account with that email. Ask them to sign up first.")
    roles = list(target.roles or [])
    if "admin" in roles:
        raise HTTPException(status_code=409, detail=f"{target.email} is already an admin")
    target.roles = roles + ["admin"]
    record(db, admin, "admin.add", target_type="user", target_id=target.id,
           summary=f"{admin.email} made {target.email} an admin", request=request)
    await db.commit()
    await notify_user(target.id, "You're a strapQ admin",
                      "You now have access to the strapQ admin console. Log out and in again to open it.",
                      "/admin", db)
    return _admin_row(target)


@router.delete("/api/admin/admins/{user_id}")
async def remove_admin(user_id: str, request: Request, admin: User = Depends(require_super_admin),
                       db: AsyncSession = Depends(get_db)):
    target = await db.get(User, user_id)
    if not target or "admin" not in (target.roles or []):
        raise HTTPException(status_code=404, detail="Admin not found")
    if is_super_admin(target):
        raise HTTPException(status_code=400, detail="The super admin can't be removed (transfer the seat on the server first)")
    target.roles = [r for r in target.roles if r != "admin"]
    if target.active_role == "admin":
        target.active_role = target.roles[0] if target.roles else "basic"
    record(db, admin, "admin.remove", target_type="user", target_id=target.id,
           summary=f"{admin.email} removed admin access from {target.email}", request=request)
    await db.commit()
    return {"id": target.id, "removed": True}


@router.get("/api/admin/audit-log")
async def audit_log(
    action: Optional[str] = Query(None, description="exact action, or a prefix ending in '.' e.g. 'kyc.'"),
    actor_id: Optional[str] = None,
    target_id: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    conds = []
    if action:
        conds.append(AdminAuditLog.action.like(f"{action}%") if action.endswith(".") else AdminAuditLog.action == action)
    if actor_id:
        conds.append(AdminAuditLog.actor_id == actor_id)
    if target_id:
        conds.append(AdminAuditLog.target_id == target_id)
    q = select(AdminAuditLog)
    cq = select(func.count(AdminAuditLog.id))
    if conds:
        q, cq = q.where(and_(*conds)), cq.where(and_(*conds))
    total = (await db.execute(cq)).scalar_one()
    rows = (await db.execute(q.order_by(AdminAuditLog.created_at.desc()).offset(offset).limit(limit))).scalars().all()
    return {"total": total, "entries": [{
        "id": e.id, "action": e.action, "actor_id": e.actor_id, "actor_email": e.actor_email,
        "target_type": e.target_type, "target_id": e.target_id, "summary": e.summary, "meta": e.meta,
        "ip": e.ip, "created_at": e.created_at.isoformat() if e.created_at else None,
    } for e in rows]}

