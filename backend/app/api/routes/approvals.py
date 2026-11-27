from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApprovalRequest, Job, JobStep
from app.services.approvals import DecisionError, decide
from app.workers import worker

router = APIRouter(prefix="/approvals", tags=["approvals"])

FILTERS = {"pending": ("pending",), "approved": ("approved", "executed"), "rejected": ("rejected",)}


def _view(db: Session, a: ApprovalRequest) -> dict:
    job = db.get(Job, a.job_id)
    step = db.get(JobStep, a.step_id) if a.step_id else None
    return {
        "id": a.id, "job_id": a.job_id, "job_title": job.title if job else None,
        "project_id": a.project_id, "project_name": job.project.name if job else None,
        "step_title": step.title if step else None, "action_type": a.action_type, "title": a.title,
        "description": a.description, "reason": a.reason, "target": a.target,
        "proposed_changes": a.proposed_changes, "evidence": a.evidence, "is_irreversible": a.is_irreversible,
        "status": a.status, "decided_by": a.decided_by, "decided_at": a.decided_at, "decision_note": a.decision_note,
        "executed_at": a.executed_at, "created_at": a.created_at, "is_demo": job.is_demo if job else False,
    }


@router.get("")
def list_approvals(status: str = "all", project_id: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc())
    if status != "all":
        if status not in FILTERS:
            raise HTTPException(400, f"Unknown filter '{status}'")
        stmt = stmt.where(ApprovalRequest.status.in_(FILTERS[status]))
    if project_id:
        stmt = stmt.where(ApprovalRequest.project_id == project_id)
    return [_view(db, a) for a in db.scalars(stmt)]


@router.get("/{approval_id}")
def get_approval(approval_id: str, db: Session = Depends(get_db)) -> dict:
    a = db.get(ApprovalRequest, approval_id)
    if not a:
        raise HTTPException(404, "Approval request not found")
    return _view(db, a)


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=1000)
    confirm_irreversible: bool = False


@router.post("/{approval_id}/decision")
def decide_approval(approval_id: str, body: Decision, db: Session = Depends(get_db)) -> dict:
    try:
        a, continue_job = decide(db, approval_id, body.decision, note=body.note,
                                 confirm_irreversible=body.confirm_irreversible, user_id="usr_demo")
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except DecisionError as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    if continue_job:
        worker.submit(continue_job)  # the job itself performs the approved action
    return {**_view(db, a), "job_resumed": bool(continue_job)}
