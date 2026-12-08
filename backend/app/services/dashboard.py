"""Builds the Overview Dashboard payload from database records."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ActivityLog, ApprovalRequest, Job
from app.services.alerts import compute_project_alerts

ACTIVE_STATUSES = ("planning", "in_progress", "waiting_approval", "waiting_response", "waiting_input", "paused", "blocked")


def build_dashboard(db: Session, project_id: str) -> dict:
    def count(stmt) -> int:  # noqa: ANN001
        return db.scalar(stmt) or 0

    alerts = compute_project_alerts(db, project_id)

    active_jobs = db.scalars(
        select(Job).where(Job.project_id == project_id, Job.status.in_(ACTIVE_STATUSES))
        .order_by(Job.updated_at.desc()).limit(5)
    ).all()

    recent = db.scalars(
        select(ActivityLog).join(Job, ActivityLog.job_id == Job.id, isouter=True)
        .where((Job.project_id == project_id) | (ActivityLog.job_id.is_(None)))
        .order_by(ActivityLog.timestamp.desc()).limit(8)
    ).all()

    return {
        "summary": {
            "active_jobs": count(select(func.count()).select_from(Job).where(
                Job.project_id == project_id, Job.status.in_(ACTIVE_STATUSES))),
            "completed_jobs": count(select(func.count()).select_from(Job).where(
                Job.project_id == project_id, Job.status == "completed")),
            "pending_approvals": count(select(func.count()).select_from(ApprovalRequest).where(
                ApprovalRequest.project_id == project_id, ApprovalRequest.status == "pending")),
            "project_risks": sum(1 for a in alerts if a["severity"] in ("high", "medium")),
        },
        "active_jobs": [
            {"id": j.id, "title": j.title, "status": j.status, "progress": j.progress,
             "status_message": j.status_message, "updated_at": j.updated_at, "is_demo": j.is_demo}
            for j in active_jobs
        ],
        "recent_activity": [
            {"id": a.id, "timestamp": a.timestamp, "job_id": a.job_id, "action": a.action,
             "category": a.category, "status": a.status, "is_simulated": a.is_simulated}
            for a in recent
        ],
        "alerts": alerts,
    }
