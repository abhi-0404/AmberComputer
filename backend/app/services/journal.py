"""The journal: the ONLY way the engine records what happened.

- add_event()       -> JobEvent      : plain-language timeline (Job Journey, live updates)
- log_activity()    -> ActivityLog   : detailed audit trail (Activity Log screen)
- save_checkpoint() -> SavedJobState : "Your progress has been saved. Amber can continue from here."

Keeping all three here means every part of the engine logs consistently.
"""
from sqlalchemy.orm import Session

from app.models import ActivityLog, Job, JobEvent, SavedJobState
from app.models.common import utcnow


def add_event(db: Session, job_id: str, event_type: str, message: str,
              step_id: str | None = None, data: dict | None = None) -> JobEvent:
    ev = JobEvent(job_id=job_id, step_id=step_id, event_type=event_type, message=message, data=data or {})
    db.add(ev)
    db.flush()
    return ev


def log_activity(db: Session, *, job_id: str | None, action: str, category: str = "info",
                 step_id: str | None = None, action_id: str | None = None, tool_name: str | None = None,
                 specialist: str | None = None, input_summary: str | None = None,
                 output_summary: str | None = None, verification_result: str | None = None,
                 approval_status: str | None = None, status: str = "success",
                 error_details: str | None = None, is_simulated: bool = False) -> ActivityLog:
    entry = ActivityLog(
        job_id=job_id, step_id=step_id, action_id=action_id, action=action, category=category,
        tool_name=tool_name, specialist=specialist, input_summary=input_summary,
        output_summary=output_summary, verification_result=verification_result,
        approval_status=approval_status, status=status, error_details=error_details,
        is_simulated=is_simulated,
    )
    db.add(entry)
    db.flush()
    return entry


def save_checkpoint(db: Session, job: Job, next_action: str, can_resume: bool = True) -> SavedJobState:
    """Snapshot of where the job is. Step results themselves live on JobStep rows,
    so resuming only needs to know which steps are not yet completed."""
    job.updated_at = utcnow()
    cp = SavedJobState(
        job_id=job.id,
        step_id=job.current_step_id,
        execution_state=job.status,
        next_action=next_action,
        can_resume=can_resume,
        state={
            "progress": job.progress,
            "steps": [{"id": s.id, "status": s.status, "attempts": s.attempt_count} for s in job.steps],
        },
    )
    db.add(cp)
    db.flush()
    return cp
