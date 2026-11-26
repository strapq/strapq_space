# /app/backend/routers/support.py
# Issue desk: users report problems; strapQ admins triage, reply, resolve and close them.
#
# Users (any signed-in account):
#   POST /api/support/issues                     {category, subject, description, order_id?, attachments?}
#   GET  /api/support/issues                     my issues
#   GET  /api/support/issues/{id}                one issue + the conversation (no internal notes)
#   POST /api/support/issues/{id}/messages       {body}   (reopens a resolved / waiting issue)
#   POST /api/support/issues/{id}/close          I'm satisfied
#
# Admins:
#   GET   /api/admin/issues?status=&assigned=me|unassigned&category=&priority=&q=
#   GET   /api/admin/issues/{id}                 incl. internal notes, reporter, order
#   PATCH /api/admin/issues/{id}                 {status?, priority?, assigned_to? ("me" | id | ""), resolution?}
#   POST  /api/admin/issues/{id}/messages        {body, internal?}
#
# Every admin action is written to the admin activity log; the reporter is notified (in-app + email)
# of public replies and status changes.

import html
import logging
import secrets
from datetime import datetime, timezone
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from dependencies import get_current_user, require_admin, is_admin, notify_user
from models import Order, SupportIssue, SupportIssueMessage, User
from services.audit import record

logger = logging.getLogger("strapq")
router = APIRouter(tags=["Support"])

CATEGORIES = {
    "delivery": "Delivery / rider", "payment": "Payment", "wallet": "Wallet & payouts",
    "verification": "Verification", "storage": "Storage", "account": "Account & login",
    "safety": "Safety / fraud", "other": "Something else",
}
STATUSES = ("open", "in_progress", "waiting_on_user", "resolved", "closed")
PRIORITIES = ("low", "normal", "high", "urgent")
ACTIVE = ("open", "in_progress", "waiting_on_user")


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat() if dt else None


def _reference() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "ISS-" + "".join(secrets.choice(alphabet) for _ in range(6))


def _issue_out(i: SupportIssue, *, reporter: Optional[User] = None, assignee: Optional[User] = None,
               admin_view: bool = False) -> dict:
    d = {
        "id": i.id, "reference": i.reference, "category": i.category,
        "category_label": CATEGORIES.get(i.category, i.category),
        "subject": i.subject, "description": i.description, "status": i.status, "priority": i.priority,
        "order_id": i.order_id, "attachments": i.attachments or [], "resolution": i.resolution,
        "created_at": _iso(i.created_at), "updated_at": _iso(i.updated_at),
        "last_activity_at": _iso(i.last_activity_at), "resolved_at": _iso(i.resolved_at),
        "closed_at": _iso(i.closed_at),
    }
    if admin_view:
        d["assigned_to"] = ({"id": assignee.id, "name": assignee.full_name, "email": assignee.email}
                            if assignee else None)
        d["reporter"] = ({"id": reporter.id, "name": reporter.full_name, "email": reporter.email,
                          "phone": reporter.phone, "role": reporter.active_role,
                          "business_name": reporter.business_name,
                          "verification_status": reporter.verification_status} if reporter else None)
    return d


def _message_out(m: SupportIssueMessage, author: Optional[User]) -> dict:
    return {"id": m.id, "body": m.body, "from_admin": bool(m.from_admin), "internal": bool(m.internal),
            "author": ("strapQ support" if m.from_admin else (author.full_name if author else "You")),
            "author_id": m.author_id, "attachments": m.attachments or [], "created_at": _iso(m.created_at)}


async def _email(user: Optional[User], subject: str, body_html: str) -> None:
    if not user or not user.email:
        return
    try:
        from notifications import send_email, email_template_wrapper
        await send_email(user.email, user.full_name or "", subject, email_template_wrapper(subject, body_html))
    except Exception as e:  # noqa: BLE001 — best-effort
        logger.warning(f"support email failed: {e}")


def _clean_attachments(items: Optional[List[str]]) -> list[str]:
    return [str(a).strip()[:500] for a in (items or []) if str(a or "").strip()][:5]


# ── users ──

class IssueCreate(BaseModel):
    category: str = Field("other", max_length=30)
    subject: str = Field(..., min_length=4, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    order_id: Optional[str] = Field(None, max_length=36)
    attachments: Optional[List[str]] = None


class MessageIn(BaseModel):
    body: str = Field(..., min_length=1, max_length=5000)
    attachments: Optional[List[str]] = None


@router.get("/api/support/categories")
async def support_categories():
    return {"categories": [{"value": k, "label": v} for k, v in CATEGORIES.items()]}


@router.post("/api/support/issues")
async def create_issue(body: IssueCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if body.category not in CATEGORIES:
        raise HTTPException(status_code=422, detail=f"category must be one of {list(CATEGORIES)}")
    if body.order_id:
        order = await db.get(Order, body.order_id)
        if not order or user.id not in (order.merchant_id, order.assigned_driver_id):
            raise HTTPException(status_code=404, detail="Order not found on your account")
    open_count = (await db.execute(select(func.count(SupportIssue.id)).where(and_(
        SupportIssue.reporter_id == user.id, SupportIssue.status.in_(ACTIVE))))).scalar_one()
    if open_count >= 20:
        raise HTTPException(status_code=429, detail="You have too many open issues — reply on an existing one.")
    issue = SupportIssue(
        reference=_reference(), reporter_id=user.id, order_id=body.order_id, category=body.category,
        subject=body.subject.strip(), description=body.description.strip(),
        priority="high" if body.category == "safety" else "normal", status="open",
        attachments=_clean_attachments(body.attachments), last_activity_at=_now(),
    )
    db.add(issue)
    await db.commit()
    await notify_user(user.id, f"We got your report ({issue.reference})",
                      "Our team will look into it and reply here.", f"/support?issue={issue.id}", db)
    return _issue_out(issue)


@router.get("/api/support/issues")
async def my_issues(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(SupportIssue).where(SupportIssue.reporter_id == user.id)
                             .order_by(SupportIssue.last_activity_at.desc()).limit(100))).scalars().all()
    return {"issues": [_issue_out(i) for i in rows]}


async def _my_issue(db, user, issue_id) -> SupportIssue:
    i = await db.get(SupportIssue, issue_id)
    if not i or i.reporter_id != user.id:
        raise HTTPException(status_code=404, detail="Issue not found")
    return i


async def _messages(db, issue_id: str, include_internal: bool) -> list[dict]:
    q = select(SupportIssueMessage, User).outerjoin(User, User.id == SupportIssueMessage.author_id) \
        .where(SupportIssueMessage.issue_id == issue_id)
    if not include_internal:
        q = q.where(or_(SupportIssueMessage.internal.is_(False), SupportIssueMessage.internal.is_(None)))
    rows = (await db.execute(q.order_by(SupportIssueMessage.created_at))).all()
    return [_message_out(m, u) for m, u in rows]


@router.get("/api/support/issues/{issue_id}")
async def get_my_issue(issue_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    i = await _my_issue(db, user, issue_id)
    return {**_issue_out(i), "messages": await _messages(db, i.id, include_internal=False)}


@router.post("/api/support/issues/{issue_id}/messages")
async def reply_my_issue(issue_id: str, body: MessageIn, user: User = Depends(get_current_user),
                         db: AsyncSession = Depends(get_db)):
    i = await _my_issue(db, user, issue_id)
    if i.status == "closed":
        raise HTTPException(status_code=409, detail="This issue is closed — open a new one.")
    db.add(SupportIssueMessage(issue_id=i.id, author_id=user.id, from_admin=False, internal=False,
                               body=body.body.strip(), attachments=_clean_attachments(body.attachments)))
    if i.status in ("waiting_on_user", "resolved"):
        i.status = "open"            # the user replied — back in the admins' queue
        i.resolved_at = None
    i.last_activity_at = _now()
    await db.commit()
    if i.assigned_to:
        await notify_user(i.assigned_to, f"{i.reference}: new reply", body.body[:120], f"/admin/issues?id={i.id}", db)
    return {**_issue_out(i), "messages": await _messages(db, i.id, include_internal=False)}


@router.post("/api/support/issues/{issue_id}/close")
async def close_my_issue(issue_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    i = await _my_issue(db, user, issue_id)
    if i.status != "closed":
        i.status, i.closed_at, i.last_activity_at = "closed", _now(), _now()
        await db.commit()
    return _issue_out(i)


# ── admins ──

@router.get("/api/admin/issues")
async def admin_issues(
    status: Optional[str] = Query(None, description="open|in_progress|waiting_on_user|resolved|closed|active"),
    assigned: Optional[str] = Query(None, description="me | unassigned"),
    category: Optional[str] = None,
    priority: Optional[str] = None,
    q: Optional[str] = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    conds = []
    if status == "active":
        conds.append(SupportIssue.status.in_(ACTIVE))
    elif status:
        conds.append(SupportIssue.status == status)
    if assigned == "me":
        conds.append(SupportIssue.assigned_to == admin.id)
    elif assigned == "unassigned":
        conds.append(SupportIssue.assigned_to.is_(None))
    if category:
        conds.append(SupportIssue.category == category)
    if priority:
        conds.append(SupportIssue.priority == priority)
    if q:
        like = f"%{q.strip()}%"
        conds.append(or_(SupportIssue.reference.ilike(like), SupportIssue.subject.ilike(like)))
    query = select(SupportIssue)
    if conds:
        query = query.where(and_(*conds))
    rows = (await db.execute(query.order_by(SupportIssue.last_activity_at.desc()).limit(limit))).scalars().all()
    people = {}
    ids = {i.reporter_id for i in rows} | {i.assigned_to for i in rows if i.assigned_to}
    if ids:
        people = {u.id: u for u in (await db.execute(select(User).where(User.id.in_(ids)))).scalars().all()}
    counts = dict((await db.execute(select(SupportIssue.status, func.count(SupportIssue.id))
                                    .group_by(SupportIssue.status))).all())
    return {"issues": [_issue_out(i, reporter=people.get(i.reporter_id), assignee=people.get(i.assigned_to),
                                  admin_view=True) for i in rows],
            "counts": {s: counts.get(s, 0) for s in STATUSES}}


async def _admin_issue(db, issue_id) -> SupportIssue:
    i = await db.get(SupportIssue, issue_id)
    if not i:
        raise HTTPException(status_code=404, detail="Issue not found")
    return i


async def _admin_detail(db, i: SupportIssue) -> dict:
    reporter = await db.get(User, i.reporter_id)
    assignee = await db.get(User, i.assigned_to) if i.assigned_to else None
    order = await db.get(Order, i.order_id) if i.order_id else None
    return {
        **_issue_out(i, reporter=reporter, assignee=assignee, admin_view=True),
        "order": ({"id": order.id, "tracking_code": order.tracking_code, "status": order.status,
                   "delivery_fee": order.delivery_fee, "assigned_driver_id": order.assigned_driver_id}
                  if order else None),
        "messages": await _messages(db, i.id, include_internal=True),
    }


@router.get("/api/admin/issues/{issue_id}")
async def admin_issue(issue_id: str, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    return await _admin_detail(db, await _admin_issue(db, issue_id))


class IssueUpdate(BaseModel):
    status: Optional[str] = None
    priority: Optional[str] = None
    assigned_to: Optional[str] = None          # "me", an admin's id, or "" to unassign
    resolution: Optional[str] = Field(None, max_length=5000)


@router.patch("/api/admin/issues/{issue_id}")
async def admin_update_issue(issue_id: str, body: IssueUpdate, request: Request,
                             admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    i = await _admin_issue(db, issue_id)
    changes = {}
    if body.priority is not None:
        if body.priority not in PRIORITIES:
            raise HTTPException(status_code=422, detail=f"priority must be one of {list(PRIORITIES)}")
        changes["priority"] = (i.priority, body.priority)
        i.priority = body.priority
    if body.assigned_to is not None:
        new = admin.id if body.assigned_to == "me" else (body.assigned_to or None)
        if new:
            who = await db.get(User, new)
            if not who or not is_admin(who):
                raise HTTPException(status_code=422, detail="Assign to a strapQ admin")
        changes["assigned_to"] = (i.assigned_to, new)
        i.assigned_to = new
    if body.resolution is not None:
        i.resolution = body.resolution.strip() or None
    status_changed = False
    if body.status is not None and body.status != i.status:
        if body.status not in STATUSES:
            raise HTTPException(status_code=422, detail=f"status must be one of {list(STATUSES)}")
        if body.status in ("resolved", "closed") and not (i.resolution or "").strip():
            raise HTTPException(status_code=422, detail="Write the resolution before resolving or closing.")
        changes["status"] = (i.status, body.status)
        i.status = body.status
        status_changed = True
        if body.status == "resolved":
            i.resolved_at = _now()
        if body.status == "closed":
            i.closed_at = _now()
        if body.status in ACTIVE:
            i.resolved_at = i.closed_at = None
        if i.assigned_to is None and body.status == "in_progress":
            i.assigned_to = admin.id
    i.last_activity_at = _now()
    record(db, admin, "issue.update", target_type="issue", target_id=i.id,
           summary=f"{admin.email} updated {i.reference}: " + ", ".join(f"{k} {a}→{b}" for k, (a, b) in changes.items()),
           meta={k: list(v) for k, v in changes.items()}, request=request)
    await db.commit()
    if status_changed:
        reporter = await db.get(User, i.reporter_id)
        label = {"in_progress": "is being worked on", "waiting_on_user": "needs your reply",
                 "resolved": "was resolved", "closed": "was closed", "open": "was reopened"}[i.status]
        text = f"{i.subject}" + (f" — {i.resolution}" if i.status in ("resolved", "closed") and i.resolution else "")
        await notify_user(i.reporter_id, f"Your issue {i.reference} {label}", text[:200], f"/support?issue={i.id}", db)
        if i.status in ("resolved", "waiting_on_user"):
            await _email(reporter, f"[{i.reference}] Your issue {label}",
                         f"<p>{html.escape(text)}</p><p>Open strapQ → Help &amp; support to reply.</p>")
    return await _admin_detail(db, i)


class AdminMessageIn(MessageIn):
    internal: bool = False


@router.post("/api/admin/issues/{issue_id}/messages")
async def admin_reply(issue_id: str, body: AdminMessageIn, request: Request,
                      admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    i = await _admin_issue(db, issue_id)
    db.add(SupportIssueMessage(issue_id=i.id, author_id=admin.id, from_admin=True, internal=body.internal,
                               body=body.body.strip(), attachments=_clean_attachments(body.attachments)))
    if not body.internal and i.status == "open":
        i.status = "in_progress"
    if i.assigned_to is None:
        i.assigned_to = admin.id
    i.last_activity_at = _now()
    record(db, admin, "issue.note" if body.internal else "issue.reply", target_type="issue", target_id=i.id,
           summary=f"{admin.email} {'added a note to' if body.internal else 'replied on'} {i.reference}",
           request=request)
    await db.commit()
    if not body.internal:
        reporter = await db.get(User, i.reporter_id)
        await notify_user(i.reporter_id, f"strapQ support replied ({i.reference})", body.body[:150],
                          f"/support?issue={i.id}", db)
        await _email(reporter, f"[{i.reference}] strapQ support replied",
                     f"<p>{html.escape(body.body[:2000])}</p><p>Reply in strapQ → Help &amp; support.</p>")
    return await _admin_detail(db, i)
