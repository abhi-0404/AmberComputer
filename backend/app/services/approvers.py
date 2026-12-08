"""Who decides an approval? The project manager - or, while they are on leave, their delegate.

assign(db, approval)      called when Amber requests an approval
start_leave(db, days)     a (simulated) absence begins: pending approvals are handed to the delegate
Every hand-over is written to the Activity Log and the job's history, so nobody wonders where it went.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ApprovalRequest, ApproverAbsence, User
from app.services.journal import add_event, log_activity
from app.simulation.clock import current_day

PM = "usr_demo"
DELEGATE = "usr_deputy"


def _name(db: Session, user_id: str) -> str:
    u = db.get(User, user_id)
    return u.name if u else user_id


def absence(db: Session, user_id: str, day: int) -> ApproverAbsence | None:
    return db.scalars(select(ApproverAbsence).where(ApproverAbsence.user_id == user_id,
                                                    ApproverAbsence.from_day <= day, ApproverAbsence.until_day > day)
                      .order_by(ApproverAbsence.created_at.desc())).first()


def approver_for(db: Session, day: int | None = None) -> tuple[str, str | None]:
    """(user id, reason if it is not the usual approver)."""
    day = current_day(db) if day is None else day
    away = absence(db, PM, day)
    if away is None:
        return PM, None
    return away.delegate_id, (f"{_name(db, PM)} is on leave until day {away.until_day}; "
                              f"{_name(db, away.delegate_id)} is the delegate.")


def assign(db: Session, a: ApprovalRequest) -> None:
    a.assigned_to, a.assigned_reason = approver_for(db)
    if a.assigned_reason:
        log_activity(db, job_id=a.job_id, step_id=a.step_id, action_id=a.id, category="approval", status="info",
                     action=f"Sent to delegate {_name(db, a.assigned_to)}: {a.title}", output_summary=a.assigned_reason)


def start_leave(db: Session, days: int, user_id: str = PM, delegate_id: str = DELEGATE) -> list[str]:
    from app.seed.history import ensure_world_data

    ensure_world_data(db)  # the delegate exists
    day = current_day(db)
    db.add(ApproverAbsence(user_id=user_id, delegate_id=delegate_id, from_day=day, until_day=day + days))
    db.flush()
    _, reason = approver_for(db, day)
    happened = [f"{_name(db, user_id)} is on leave for {days} day(s). Approvals go to the delegate, "
                f"{_name(db, delegate_id)}."]
    for a in db.scalars(select(ApprovalRequest).where(ApprovalRequest.status == "pending",
                                                      ApprovalRequest.assigned_to.in_((user_id, None)))):
        a.assigned_to, a.assigned_reason = delegate_id, reason
        log_activity(db, job_id=a.job_id, step_id=a.step_id, action_id=a.id, category="approval", status="info",
                     action=f"Handed to delegate {_name(db, delegate_id)}: {a.title}", output_summary=reason)
        add_event(db, a.job_id, "approval_reassigned", f"'{a.title}' now waits for {_name(db, delegate_id)} ({reason})",
                  a.step_id, {"approval_id": a.id, "assigned_to": delegate_id})
    return happened


def view(db: Session, a: ApprovalRequest) -> dict:
    who = db.get(User, a.assigned_to) if a.assigned_to else None
    return {"assigned_to": {"id": who.id, "name": who.name, "role": who.role} if who else None,
            "assigned_reason": a.assigned_reason}
