# /app/backend/routers/team.py
# Team members & custom roles (launch Phase 1, work package 1G).
#
#   GET              /api/team/permissions                 catalogue + presets
#   GET/POST         /api/team/roles                       (team:manage) — system presets seeded lazily
#   PATCH/DELETE     /api/team/roles/{id}
#   GET/POST         /api/team/members                     (team:manage) — invite by email
#   PATCH/DELETE     /api/team/members/{id}                change role / label, revoke
#   POST             /api/team/members/{id}/resend
#   GET              /api/team/invites/{token}             public preview
#   POST             /api/team/invites/{token}/accept      logged-in invitee
#   GET              /api/me/memberships                   businesses the caller can act for
#
# Members act for a business by sending `X-Act-As: <owner_id>`; see dependencies.get_actor.

import html
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, and_, or_, func, delete as sa_delete
from sqlalchemy.ext.asyncio import AsyncSession

from config import FRONTEND_URL
from database import get_db
from models import User, BusinessRole, BusinessMember
from dependencies import get_current_user, notify_user, Actor, require_permission
from services.permissions import (
    PRESETS, SEEDED_PRESETS, catalogue, validate_permissions, has_permission,
)

logger = logging.getLogger("strapq")

router = APIRouter(tags=["Team"])

ACTIVE_STATES = ("pending", "active")


# ── helpers ──

def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat() if dt else None


def _business_name(owner: User) -> str:
    return owner.business_name or owner.full_name or "a strapQ business"


def _invite_path(token: str) -> str:
    return f"/team/invite/{token}"


def _invite_link(token: str) -> str:
    base = (FRONTEND_URL or "").rstrip("/")
    return f"{base}{_invite_path(token)}" if base else _invite_path(token)


def _mask_email(email: Optional[str]) -> Optional[str]:
    if not email or "@" not in email:
        return email
    name, domain = email.split("@", 1)
    return f"{name[:2]}{'*' * max(1, len(name) - 2)}@{domain}"


def _new_token() -> str:
    return secrets.token_urlsafe(24)


async def ensure_system_roles(db: AsyncSession, owner_id: str) -> None:
    """Seed the preset roles the first time an owner opens the team area (owner has no roles yet)."""
    count = (await db.execute(
        select(func.count(BusinessRole.id)).where(BusinessRole.owner_id == owner_id)
    )).scalar() or 0
    if count:
        return
    for name in SEEDED_PRESETS:
        preset = PRESETS[name]
        db.add(BusinessRole(owner_id=owner_id, name=name, description=preset["description"],
                            permissions=list(preset["permissions"]), is_system=True))
    try:
        await db.commit()
    except Exception:  # concurrent first load seeded them already
        await db.rollback()


async def _role_for_owner(db: AsyncSession, owner_id: str, role_id: str) -> BusinessRole:
    role = (await db.execute(
        select(BusinessRole).where(and_(BusinessRole.id == role_id, BusinessRole.owner_id == owner_id))
    )).scalar_one_or_none()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    return role


async def _member_for_owner(db: AsyncSession, owner_id: str, member_id: str) -> BusinessMember:
    member = (await db.execute(
        select(BusinessMember).where(and_(BusinessMember.id == member_id, BusinessMember.owner_id == owner_id))
    )).scalar_one_or_none()
    if not member:
        raise HTTPException(status_code=404, detail="Team member not found")
    return member


def _check_grantable(actor: Actor, perms: List[str]) -> None:
    """A member with team:manage may only hand out permissions they hold themselves."""
    if actor.is_owner:
        return
    extra = [p for p in perms if not has_permission(actor.permissions, p)]
    if extra:
        raise HTTPException(status_code=403, detail=f"You can't grant permissions you don't have: {', '.join(extra)}")


def _serialize_role(role: BusinessRole, member_count: int = 0) -> dict:
    return {
        "id": role.id,
        "name": role.name,
        "description": role.description,
        "permissions": list(role.permissions or []),
        "is_system": bool(role.is_system),
        "member_count": member_count,
        "created_at": _iso(role.created_at),
    }


def _serialize_member(m: BusinessMember, role: Optional[BusinessRole], user: Optional[User]) -> dict:
    pending = m.status == "pending" and m.invite_token
    return {
        "id": m.id,
        "owner_id": m.owner_id,
        "member_user_id": m.member_user_id,
        "name": user.full_name if user else None,
        "email": user.email if user else m.invite_email,
        "phone": user.phone if user else None,
        "invite_email": m.invite_email,
        "role_id": m.role_id,
        "role": {"id": role.id, "name": role.name, "permissions": list(role.permissions or [])} if role else None,
        "status": m.status,
        "label": m.label,
        "invited_at": _iso(m.invited_at),
        "accepted_at": _iso(m.accepted_at),
        "revoked_at": _iso(m.revoked_at),
        "invite_path": _invite_path(m.invite_token) if pending else None,
        "invite_link": _invite_link(m.invite_token) if pending else None,
    }


async def _send_invite(db: AsyncSession, owner: User, member: BusinessMember, role: BusinessRole,
                       invitee: Optional[User]) -> dict:
    """In-app notification for existing accounts + best-effort email. Never raises."""
    business = _business_name(owner)
    path = _invite_path(member.invite_token)
    link = _invite_link(member.invite_token)
    notified = email_sent = False

    if invitee:
        try:
            await notify_user(invitee.id, "Team invite",
                              f"{business} invited you to join their team as {role.name}.", path, db)
            notified = True
        except Exception as e:
            logger.warning(f"team invite notification failed: {e}")

    to_email = (invitee.email if invitee else None) or member.invite_email
    if to_email:
        try:
            from notifications import send_email, email_template_wrapper
            body = email_template_wrapper(
                f"Join {html.escape(business)} on strapQ",
                f"<p>{html.escape(business)} invited you to join their team on strapQ as "
                f"<strong>{html.escape(role.name)}</strong>.</p>"
                f"<p><a href=\"{html.escape(link)}\">Accept the invite</a></p>"
                f"<p>If the button doesn't work, copy this link: {html.escape(link)}</p>",
            )
            email_sent = bool(await send_email(to_email, invitee.full_name if invitee else to_email,
                                               f"{business} invited you to strapQ", body))
        except Exception as e:
            logger.warning(f"team invite email failed: {e}")

    return {"notified": notified, "email_sent": email_sent}


# ── catalogue ──

@router.get("/api/team/permissions")
async def get_permission_catalogue(user: User = Depends(get_current_user)):
    return catalogue()


# ── roles ──

class RoleInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    description: Optional[str] = Field(None, max_length=255)
    permissions: List[str] = Field(default_factory=list)


class RoleUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=80)
    description: Optional[str] = Field(None, max_length=255)
    permissions: Optional[List[str]] = None


def _clean_perms(perms) -> List[str]:
    try:
        return validate_permissions(perms)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


async def _name_taken(db: AsyncSession, owner_id: str, name: str, exclude_id: Optional[str] = None) -> bool:
    q = select(BusinessRole.id).where(and_(
        BusinessRole.owner_id == owner_id, func.lower(BusinessRole.name) == name.lower()))
    if exclude_id:
        q = q.where(BusinessRole.id != exclude_id)
    return (await db.execute(q.limit(1))).scalar_one_or_none() is not None


@router.get("/api/team/roles")
async def list_roles(
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    owner_id = actor.owner.id
    await ensure_system_roles(db, owner_id)
    roles = (await db.execute(
        select(BusinessRole).where(BusinessRole.owner_id == owner_id)
        .order_by(BusinessRole.is_system.desc(), BusinessRole.created_at)
    )).scalars().all()
    counts = dict((await db.execute(
        select(BusinessMember.role_id, func.count(BusinessMember.id))
        .where(and_(BusinessMember.owner_id == owner_id, BusinessMember.status.in_(ACTIVE_STATES)))
        .group_by(BusinessMember.role_id)
    )).all())
    return {"roles": [_serialize_role(r, counts.get(r.id, 0)) for r in roles]}


@router.post("/api/team/roles")
async def create_role(
    data: RoleInput,
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    owner_id = actor.owner.id
    await ensure_system_roles(db, owner_id)
    name = data.name.strip()
    perms = _clean_perms(data.permissions)
    if not perms:
        raise HTTPException(status_code=422, detail="Pick at least one permission")
    _check_grantable(actor, perms)
    if await _name_taken(db, owner_id, name):
        raise HTTPException(status_code=409, detail=f"A role named '{name}' already exists")
    role = BusinessRole(owner_id=owner_id, name=name, description=data.description,
                        permissions=perms, is_system=False)
    db.add(role)
    await db.commit()
    return _serialize_role(role)


@router.patch("/api/team/roles/{role_id}")
async def update_role(
    role_id: str,
    data: RoleUpdate,
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    owner_id = actor.owner.id
    role = await _role_for_owner(db, owner_id, role_id)
    patch = data.model_dump(exclude_unset=True)
    if "name" in patch and patch["name"] is not None:
        name = patch["name"].strip()
        if await _name_taken(db, owner_id, name, exclude_id=role.id):
            raise HTTPException(status_code=409, detail=f"A role named '{name}' already exists")
        role.name = name
    if "description" in patch:
        role.description = patch["description"]
    if "permissions" in patch and patch["permissions"] is not None:
        perms = _clean_perms(patch["permissions"])
        if not perms:
            raise HTTPException(status_code=422, detail="Pick at least one permission")
        _check_grantable(actor, perms)
        if not actor.is_owner and actor.membership_id:
            mine = (await db.execute(
                select(BusinessMember.role_id).where(BusinessMember.id == actor.membership_id)
            )).scalar_one_or_none()
            if mine == role.id:
                raise HTTPException(status_code=403, detail="You can't change the permissions of your own role")
        role.permissions = perms
    await db.commit()
    return _serialize_role(role)


@router.delete("/api/team/roles/{role_id}")
async def delete_role(
    role_id: str,
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    owner_id = actor.owner.id
    role = await _role_for_owner(db, owner_id, role_id)
    in_use = (await db.execute(
        select(func.count(BusinessMember.id)).where(and_(
            BusinessMember.role_id == role.id, BusinessMember.status.in_(ACTIVE_STATES)))
    )).scalar() or 0
    if in_use:
        raise HTTPException(status_code=409,
                            detail=f"{in_use} team member(s) still use this role. Move them to another role first.")
    # Revoked memberships only keep history; drop them so the role can go.
    await db.execute(sa_delete(BusinessMember).where(and_(
        BusinessMember.role_id == role.id, BusinessMember.status == "revoked")))
    await db.delete(role)
    await db.commit()
    return {"id": role_id, "deleted": True}


# ── members ──

class MemberInvite(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    role_id: str
    label: Optional[str] = Field(None, max_length=120)


class MemberUpdate(BaseModel):
    role_id: Optional[str] = None
    label: Optional[str] = Field(None, max_length=120)


@router.get("/api/team/members")
async def list_members(
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    owner_id = actor.owner.id
    await ensure_system_roles(db, owner_id)
    rows = (await db.execute(
        select(BusinessMember, BusinessRole, User)
        .join(BusinessRole, BusinessRole.id == BusinessMember.role_id)
        .outerjoin(User, User.id == BusinessMember.member_user_id)
        .where(BusinessMember.owner_id == owner_id)
        .order_by(BusinessMember.invited_at.desc())
    )).all()
    order = {"active": 0, "pending": 1, "revoked": 2}
    members = [_serialize_member(m, r, u) for m, r, u in rows]
    members.sort(key=lambda x: order.get(x["status"], 3))
    return {"members": members, "owner": {"id": actor.owner.id, "name": actor.owner.full_name,
                                          "email": actor.owner.email, "business_name": _business_name(actor.owner)}}


@router.post("/api/team/members")
async def invite_member(
    data: MemberInvite,
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    owner = actor.owner
    email = data.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    if email == (owner.email or "").lower():
        raise HTTPException(status_code=400, detail="You can't invite yourself — you already own this account")
    role = await _role_for_owner(db, owner.id, data.role_id)
    _check_grantable(actor, list(role.permissions or []))

    invitee = (await db.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()

    conds = [func.lower(BusinessMember.invite_email) == email]
    if invitee:
        conds.append(BusinessMember.member_user_id == invitee.id)
    existing = (await db.execute(
        select(BusinessMember).where(and_(BusinessMember.owner_id == owner.id, or_(*conds)))
        .order_by(BusinessMember.invited_at.desc())
    )).scalars().all()
    for m in existing:
        if m.status == "active":
            raise HTTPException(status_code=409, detail="This person is already on your team")
        if m.status == "pending":
            raise HTTPException(status_code=409, detail="This person already has a pending invite — use Resend")

    # Re-invite a revoked member by reusing their row (one row per owner+user).
    member = next((m for m in existing if invitee and m.member_user_id == invitee.id), None) \
        or (existing[0] if existing else None)
    if member:
        member.role_id = role.id
        member.invite_email = email
        member.invite_token = _new_token()
        member.status = "pending"
        member.label = data.label
        member.invited_by = actor.user.id
        member.invited_at = _now()
        member.accepted_at = None
        member.revoked_at = None
    else:
        member = BusinessMember(owner_id=owner.id, role_id=role.id, invite_email=email,
                                invite_token=_new_token(), status="pending", label=data.label,
                                invited_by=actor.user.id, invited_at=_now())
        db.add(member)
    await db.commit()

    delivery = await _send_invite(db, owner, member, role, invitee)
    payload = _serialize_member(member, role, None)
    payload.update(delivery)
    payload["existing_account"] = invitee is not None
    return payload


@router.patch("/api/team/members/{member_id}")
async def update_member(
    member_id: str,
    data: MemberUpdate,
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    owner_id = actor.owner.id
    member = await _member_for_owner(db, owner_id, member_id)
    if actor.membership_id and member.id == actor.membership_id:
        raise HTTPException(status_code=403, detail="You can't change your own membership")
    if member.status == "revoked":
        raise HTTPException(status_code=409, detail="This member was removed. Invite them again instead.")
    patch = data.model_dump(exclude_unset=True)
    role = None
    if patch.get("role_id"):
        role = await _role_for_owner(db, owner_id, patch["role_id"])
        _check_grantable(actor, list(role.permissions or []))
        member.role_id = role.id
    if "label" in patch:
        member.label = patch["label"]
    await db.commit()
    role = role or await _role_for_owner(db, owner_id, member.role_id)
    user = None
    if member.member_user_id:
        user = (await db.execute(select(User).where(User.id == member.member_user_id))).scalar_one_or_none()
    return _serialize_member(member, role, user)


@router.delete("/api/team/members/{member_id}")
async def revoke_member(
    member_id: str,
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    member = await _member_for_owner(db, actor.owner.id, member_id)
    if actor.membership_id and member.id == actor.membership_id:
        raise HTTPException(status_code=403, detail="You can't remove yourself")
    member.status = "revoked"
    member.revoked_at = _now()
    member.invite_token = None  # kill any shared invite link
    await db.commit()
    if member.member_user_id:
        try:
            await notify_user(member.member_user_id, "Team access removed",
                              f"Your access to {_business_name(actor.owner)} was removed.", "/dashboard", db)
        except Exception as e:
            logger.warning(f"team revoke notification failed: {e}")
    return {"id": member.id, "status": "revoked"}


@router.post("/api/team/members/{member_id}/resend")
async def resend_invite(
    member_id: str,
    actor: Actor = Depends(require_permission("team:manage")),
    db: AsyncSession = Depends(get_db),
):
    owner = actor.owner
    member = await _member_for_owner(db, owner.id, member_id)
    if member.status != "pending":
        raise HTTPException(status_code=409, detail="Only pending invites can be resent")
    if not member.invite_token:
        member.invite_token = _new_token()
    member.invited_at = _now()
    await db.commit()
    role = await _role_for_owner(db, owner.id, member.role_id)
    invitee = None
    if member.invite_email:
        invitee = (await db.execute(
            select(User).where(func.lower(User.email) == member.invite_email.lower())
        )).scalar_one_or_none()
    delivery = await _send_invite(db, owner, member, role, invitee)
    payload = _serialize_member(member, role, None)
    payload.update(delivery)
    return payload


# ── invites (invitee side) ──

async def _member_by_token(db: AsyncSession, token: str):
    row = (await db.execute(
        select(BusinessMember, BusinessRole, User)
        .join(BusinessRole, BusinessRole.id == BusinessMember.role_id)
        .join(User, User.id == BusinessMember.owner_id)
        .where(BusinessMember.invite_token == token)
    )).first() if token else None
    if not row:
        raise HTTPException(status_code=404, detail="This invite link is invalid or has been cancelled")
    return row


@router.get("/api/team/invites/{token}")
async def preview_invite(token: str, db: AsyncSession = Depends(get_db)):
    """Public: what the invite is for (no auth — the token is the secret)."""
    member, role, owner = await _member_by_token(db, token)
    return {
        "business_name": _business_name(owner),
        "owner_name": owner.full_name,
        "business_logo_url": owner.business_logo_url,
        "role": {"name": role.name, "description": role.description, "permissions": list(role.permissions or [])},
        "status": member.status,
        "label": member.label,
        "email_hint": _mask_email(member.invite_email),
    }


@router.post("/api/team/invites/{token}/accept")
async def accept_invite(
    token: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    member, role, owner = await _member_by_token(db, token)
    if member.status == "active":
        if member.member_user_id == user.id:
            return {"owner_id": owner.id, "business_name": _business_name(owner), "role": role.name,
                    "membership_id": member.id, "status": "active", "message": "You're already on this team"}
        raise HTTPException(status_code=409, detail="This invite has already been used")
    if member.status != "pending":
        raise HTTPException(status_code=410, detail="This invite is no longer valid")
    if user.id == owner.id:
        raise HTTPException(status_code=400, detail="You can't join your own business as a team member")
    if member.invite_email and (user.email or "").lower() != member.invite_email.lower():
        raise HTTPException(status_code=403,
                            detail=f"This invite was sent to {_mask_email(member.invite_email)}. "
                                   f"Log in with that email to accept it.")

    # One membership row per (owner, user): retire any older (revoked) row for this user.
    others = (await db.execute(
        select(BusinessMember).where(and_(
            BusinessMember.owner_id == owner.id, BusinessMember.member_user_id == user.id,
            BusinessMember.id != member.id))
    )).scalars().all()
    for other in others:
        if other.status == "active":
            raise HTTPException(status_code=409, detail="You're already on this team")
        other.member_user_id = None
    if others:
        await db.flush()

    member.member_user_id = user.id
    member.status = "active"
    member.accepted_at = _now()
    await db.commit()

    try:
        await notify_user(owner.id, "Team invite accepted",
                          f"{user.full_name} joined your team as {role.name}.", "/team", db)
    except Exception as e:
        logger.warning(f"team accept notification failed: {e}")

    return {"owner_id": owner.id, "business_name": _business_name(owner), "role": role.name,
            "permissions": list(role.permissions or []), "membership_id": member.id, "status": "active"}


# ── memberships (for the business switcher) ──

@router.get("/api/me/memberships")
async def my_memberships(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = (await db.execute(
        select(BusinessMember, BusinessRole, User)
        .join(BusinessRole, BusinessRole.id == BusinessMember.role_id)
        .join(User, User.id == BusinessMember.owner_id)
        .where(and_(BusinessMember.member_user_id == user.id, BusinessMember.status == "active"))
        .order_by(BusinessMember.accepted_at)
    )).all()
    return [{
        "owner_id": owner.id,
        "business_name": _business_name(owner),
        "owner_name": owner.full_name,
        "business_logo_url": owner.business_logo_url,
        "role": role.name,
        "role_id": role.id,
        "permissions": list(role.permissions or []),
        "membership_id": m.id,
        "label": m.label,
    } for m, role, owner in rows]

