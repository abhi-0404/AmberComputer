from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import clock
from app.database import get_db
from app.models import (
    DeliveryRecord, Job, Project, PurchaseOrder, ScheduleActivity, Submittal, Vendor,
)
from app.schemas.project import ProjectCounts, ProjectCreate, ProjectDetailOut, ProjectOut, ProjectUpdate
from app.services.journal import log_activity

router = APIRouter(prefix="/projects", tags=["projects"])


def _get(db: Session, project_id: str) -> Project:
    p = db.get(Project, project_id)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


def _detail(db: Session, p: Project) -> ProjectDetailOut:
    jobs = db.scalar(select(func.count()).select_from(Job).where(Job.project_id == p.id)) or 0
    counts = ProjectCounts(documents=len(p.documents), vendors=len(p.vendors), submittals=len(p.submittals),
                           purchase_orders=len(p.purchase_orders), deliveries=len(p.deliveries),
                           schedule_activities=len(p.schedule), jobs=jobs)
    return ProjectDetailOut.model_validate({**ProjectOut.model_validate(p).model_dump(), "counts": counts,
                                           "created_at": p.created_at})


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return db.scalars(select(Project).order_by(Project.created_at)).all()


@router.post("", response_model=ProjectDetailOut, status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db)):
    if db.scalar(select(Project).where(Project.code == body.code)):
        raise HTTPException(409, f"A project with code '{body.code}' already exists")
    p = Project(**body.model_dump(), is_demo=False)
    db.add(p)
    db.flush()
    log_activity(db, job_id=None, action=f"Project created: {p.name}", category="system")
    db.commit()
    return _detail(db, p)


@router.get("/{project_id}", response_model=ProjectDetailOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    return _detail(db, _get(db, project_id))


@router.patch("/{project_id}", response_model=ProjectDetailOut)
def update_project(project_id: str, body: ProjectUpdate, db: Session = Depends(get_db)):
    p = _get(db, project_id)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(p, k, v)
    if p.start_date and p.target_completion_date and p.target_completion_date < p.start_date:
        raise HTTPException(422, "Target completion must be after the start date")
    log_activity(db, job_id=None, action=f"Project updated: {p.name}", category="system",
                 input_summary=", ".join(changes) or "no changes")
    db.commit()
    return _detail(db, p)


# ---------------------------------------------------------------- records (read-only views)
@router.get("/{project_id}/records")
def project_records(project_id: str, db: Session = Depends(get_db)) -> dict:
    """Vendors, submittals, purchase orders, deliveries and schedule in one call."""
    _get(db, project_id)
    today = clock.today(db)
    vendors = db.scalars(select(Vendor).where(Vendor.project_id == project_id).order_by(Vendor.name)).all()
    names = {v.id: v.name for v in vendors}
    subs = db.scalars(select(Submittal).where(Submittal.project_id == project_id).order_by(Submittal.number)).all()
    pos = db.scalars(select(PurchaseOrder).where(PurchaseOrder.project_id == project_id)
                     .order_by(PurchaseOrder.po_number)).all()
    dels = db.scalars(select(DeliveryRecord).where(DeliveryRecord.project_id == project_id)
                      .order_by(DeliveryRecord.planned_date)).all()
    acts = db.scalars(select(ScheduleActivity).where(ScheduleActivity.project_id == project_id)
                      .order_by(ScheduleActivity.start_date)).all()
    return {
        "vendors": [{"id": v.id, "name": v.name, "trade": v.trade, "contact_name": v.contact_name,
                     "contact_email": v.contact_email, "phone": v.phone, "is_demo": v.is_demo,
                     "open_submittals": sum(1 for s in subs if s.vendor_id == v.id and s.status != "approved")}
                    for v in vendors],
        "submittals": [{"id": s.id, "number": s.number, "title": s.title, "spec_section": s.spec_section,
                        "vendor": names.get(s.vendor_id), "status": s.status, "required_by": s.required_by,
                        "submitted_on": s.submitted_on, "committed_date": s.committed_date,
                        "has_document": bool(s.document_id), "document_id": s.document_id,
                        "days_overdue": (today - s.required_by).days
                        if s.status in ("not_submitted", "revise_resubmit") and s.required_by < today else 0,
                        "notes": s.notes} for s in subs],
        "purchase_orders": [{"id": p.id, "po_number": p.po_number, "description": p.description,
                             "vendor": names.get(p.vendor_id), "amount": p.amount, "currency": p.currency,
                             "status": p.status, "issued_on": p.issued_on} for p in pos],
        "deliveries": [{"id": d.id, "item": d.item, "po_number": d.purchase_order.po_number,
                        "vendor": names.get(d.purchase_order.vendor_id), "planned_date": d.planned_date,
                        "revised_date": d.revised_date, "actual_date": d.actual_date, "status": d.status,
                        "slip_days": (d.revised_date - d.planned_date).days if d.revised_date else 0,
                        "notes": d.notes} for d in dels],
        "schedule": [{"code": a.activity_code, "name": a.name, "start": a.start_date, "finish": a.finish_date,
                      "predecessors": a.predecessors, "is_critical": a.is_critical, "float_days": a.total_float_days,
                      "percent_complete": a.percent_complete} for a in acts],
    }
