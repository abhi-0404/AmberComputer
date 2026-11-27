from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ActivityLog, ApprovalRequest, Job, Notification
from app.services.job_views import activity_row

router = APIRouter(tags=["activity"])


@router.get("/activity")
def list_activity(job_id: str | None = None, category: str | None = None, specialist: str | None = None,
                  status: str | None = None, q: str | None = None,
                  limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                  db: Session = Depends(get_db)) -> dict:
    stmt = select(ActivityLog)
    if job_id:
        stmt = stmt.where(ActivityLog.job_id == job_id)
    if category:
        stmt = stmt.where(ActivityLog.category == category)
    if specialist:
        stmt = stmt.where(ActivityLog.specialist == specialist)
    if status:
        stmt = stmt.where(ActivityLog.status == status)
    if q:
        stmt = stmt.where(ActivityLog.action.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(ActivityLog.id.desc()).offset(offset).limit(limit)).all()
    titles = {j.id: j.title for j in db.scalars(select(Job).where(Job.id.in_({r.job_id for r in rows if r.job_id})))}
    return {"total": total, "items": [{**activity_row(r), "job_title": titles.get(r.job_id)} for r in rows]}


@router.get("/notifications")
def list_notifications(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Notification).order_by(Notification.created_at.desc()).limit(30)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.is_read.is_(False))) or 0
    pending = db.scalar(select(func.count()).select_from(ApprovalRequest)
                        .where(ApprovalRequest.status == "pending")) or 0
    return {"unread": unread, "pending_approvals": pending, "items": [{"id": n.id, "kind": n.kind, "title": n.title, "body": n.body,
                                         "job_id": n.job_id, "is_read": n.is_read, "created_at": n.created_at}
                                        for n in rows]}


@router.post("/notifications/read-all")
def read_all(db: Session = Depends(get_db)) -> dict:
    for n in db.scalars(select(Notification).where(Notification.is_read.is_(False))):
        n.is_read = True
    db.commit()
    return {"ok": True}
