"""Which jobs are waiting for something that no longer exists? (They would otherwise wait forever.)

Used on startup (worker.recover) and on every scheduler tick, so one rule decides "stuck".
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ApprovalRequest, ClarificationRequest, ExternalResponse, Job


def _open(db: Session, model, job_id: str, status: str) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.job_id == job_id, model.status == status)) or 0


def stuck_jobs(db: Session) -> list[Job]:
    out = []
    for job in db.scalars(select(Job).where(Job.status.in_(("waiting_approval", "waiting_response", "waiting_input")))):
        waiting_for = {"waiting_approval": (ApprovalRequest, "pending"), "waiting_response": (ExternalResponse, "waiting"),
                       "waiting_input": (ClarificationRequest, "pending")}[job.status]
        if not _open(db, waiting_for[0], job.id, waiting_for[1]):
            out.append(job)
    return out
