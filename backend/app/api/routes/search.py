"""Global search (top bar): documents, jobs, vendors and submittals in one call."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Job, ProjectDocument, Submittal, Vendor

router = APIRouter(tags=["search"])


def _snippet(text: str, term: str, width: int = 90) -> str:
    i = text.lower().find(term.lower())
    if i < 0:
        return text[:width]
    start = max(0, i - width // 3)
    return ("…" if start else "") + text[start:start + width].replace("\n", " ") + "…"


@router.get("/search")
def search(q: str = Query(min_length=2, max_length=100), project_id: str | None = None,
           db: Session = Depends(get_db)) -> dict:
    like = f"%{q}%"

    def scoped(stmt, model):  # noqa: ANN001
        return stmt.where(model.project_id == project_id) if project_id else stmt

    docs = db.scalars(scoped(select(ProjectDocument).where(or_(
        ProjectDocument.title.ilike(like), ProjectDocument.filename.ilike(like),
        ProjectDocument.content_text.ilike(like))), ProjectDocument).limit(6)).all()
    jobs = db.scalars(scoped(select(Job).where(or_(Job.title.ilike(like), Job.instruction.ilike(like))), Job)
                      .order_by(Job.updated_at.desc()).limit(5)).all()
    vendors = db.scalars(scoped(select(Vendor).where(or_(Vendor.name.ilike(like), Vendor.trade.ilike(like),
                                                         Vendor.contact_name.ilike(like))), Vendor).limit(5)).all()
    subs = db.scalars(scoped(select(Submittal).where(or_(Submittal.number.ilike(like), Submittal.title.ilike(like))),
                             Submittal).limit(5)).all()
    return {
        "query": q,
        "documents": [{"id": d.id, "title": d.title, "filename": d.filename, "project_id": d.project_id,
                       "snippet": _snippet(d.content_text, q)} for d in docs],
        "jobs": [{"id": j.id, "title": j.title, "status": j.status} for j in jobs],
        "vendors": [{"id": v.id, "name": v.name, "trade": v.trade, "project_id": v.project_id} for v in vendors],
        "submittals": [{"id": s.id, "number": s.number, "title": s.title, "status": s.status,
                        "project_id": s.project_id} for s in subs],
    }
