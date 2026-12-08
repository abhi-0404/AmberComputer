"""Project alerts computed from real project records (never hard-coded).

Rules:
- Submittal overdue  : required_by < today and not yet submitted/approved.
- Missing document   : submittal marked submitted/under review but no document filed.
- Delayed delivery   : delivery record with a revised date later than planned.
- Upcoming deadline  : submittal due within the next 7 days.
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import clock
from app.models import ApprovalRequest, DeliveryRecord, Submittal

OPEN_SUBMITTAL = {"not_submitted", "revise_resubmit"}


def compute_project_alerts(db: Session, project_id: str) -> list[dict]:
    today = clock.today(db)
    alerts: list[dict] = []

    for s in db.scalars(select(Submittal).where(Submittal.project_id == project_id)):
        vendor = s.vendor.name if s.vendor else "Unknown vendor"
        if s.status in OPEN_SUBMITTAL and s.required_by < today:
            days = (today - s.required_by).days
            alerts.append({
                "kind": "overdue_submittal",
                "severity": "high" if days > 7 else "medium",
                "title": f"{s.number} is {days} days overdue",
                "detail": f"{s.title} - waiting on {vendor}.",
                "source": {"type": "submittal", "id": s.id, "ref": s.number},
            })
        elif s.status in OPEN_SUBMITTAL and 0 <= (s.required_by - today).days <= 7:
            alerts.append({
                "kind": "upcoming_deadline",
                "severity": "low",
                "title": f"{s.number} due in {(s.required_by - today).days} days",
                "detail": f"{s.title} - {vendor}.",
                "source": {"type": "submittal", "id": s.id, "ref": s.number},
            })
        if s.status in {"submitted", "under_review", "revise_resubmit"} and not s.document_id:
            alerts.append({
                "kind": "missing_document",
                "severity": "medium",
                "title": f"{s.number} has no document on file",
                "detail": f"{s.title} - the submitted file is not in the document register.",
                "source": {"type": "submittal", "id": s.id, "ref": s.number},
            })

    for d in db.scalars(select(DeliveryRecord).where(DeliveryRecord.project_id == project_id)):
        if d.revised_date and d.revised_date > d.planned_date and d.status != "delivered":
            slip = (d.revised_date - d.planned_date).days
            alerts.append({
                "kind": "delayed_delivery",
                "severity": "high" if slip >= 14 else "medium",
                "title": f"{d.item} delayed {slip} days",
                "detail": f"{d.purchase_order.po_number} - {d.purchase_order.vendor.name}.",
                "source": {"type": "delivery", "id": d.id, "ref": d.purchase_order.po_number},
            })

    pending = db.scalars(
        select(ApprovalRequest).where(
            ApprovalRequest.project_id == project_id, ApprovalRequest.status == "pending"
        )
    ).all()
    for a in pending:
        alerts.append({
            "kind": "approval_required",
            "severity": "medium",
            "title": "Approval needed",
            "detail": a.title,
            "source": {"type": "approval", "id": a.id, "ref": a.id},
        })

    order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda a: order[a["severity"]])
    return alerts
