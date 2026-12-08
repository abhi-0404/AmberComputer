"""Creating approval requests (the decision endpoints arrive in Phase 3).

Idempotent: the same proposal (same idempotency key) never creates two requests,
so re-running a step after a restart cannot duplicate approvals.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ApprovalRequest, Job, JobStep
from app.models.common import utcnow
from app.services.journal import add_event, log_activity
from app.services.notify import notify
from app.services.approvers import view as approvers_view
from app.simulation.clock import current_day


def request_approval(db: Session, job: Job, step: JobStep, proposal: dict) -> tuple[ApprovalRequest, bool]:
    """Returns (approval, created_now)."""
    existing = db.scalar(select(ApprovalRequest).where(ApprovalRequest.idempotency_key == proposal["idempotency_key"]))
    if existing:
        return existing, False
    a = ApprovalRequest(job_id=job.id, step_id=step.id, project_id=job.project_id,
                        created_sim_day=current_day(db), **proposal)
    db.add(a)
    db.flush()
    from app.services.approvers import assign  # the PM, or the delegate while the PM is on leave
    assign(db, a)
    add_event(db, job.id, "approval_requested", f"Amber needs your approval: {a.title}.", step.id, {"approval_id": a.id})
    log_activity(db, job_id=job.id, step_id=step.id, action_id=a.id, action=f"Requested approval: {a.title}",
                 category="approval", specialist=step.specialist, approval_status="pending", status="waiting")
    notify(db, kind="approval", title="Approval needed", body=a.title, job_id=job.id, user_id=job.created_by)
    return a, True


class DecisionError(Exception):
    """A decision the server refuses (already decided, missing confirmation, ...)."""


def decide(db: Session, approval_id: str, decision: str, *, note: str | None, confirm_irreversible: bool,
           user_id: str) -> tuple[ApprovalRequest, str | None]:
    """Record a human decision. Returns (approval, job_id_to_continue_or_None).

    The server - not the browser - enforces the rules:
      * only a PENDING request can be decided (no double-approve, no flip-flopping)
      * an IRREVERSIBLE action needs confirm_irreversible=True
      * approving does not execute anything here: the job's own step re-checks
        the database and performs the action, once, with its idempotency key.
    """
    a = db.get(ApprovalRequest, approval_id)
    if a is None:
        raise LookupError("Approval request not found")
    if decision not in ("approve", "reject"):
        raise DecisionError("Decision must be 'approve' or 'reject'")
    if a.status != "pending":
        raise DecisionError(f"This request was already {a.status}. Decisions cannot be changed.")
    if decision == "approve" and a.is_irreversible and not confirm_irreversible:
        raise DecisionError("This action cannot be undone. Please confirm explicitly that you want Amber to do it.")

    a.status = "approved" if decision == "approve" else "rejected"
    a.decided_by, a.decided_at, a.decision_note = user_id, utcnow(), (note or None)
    verb = "approved" if decision == "approve" else "rejected"
    add_event(db, a.job_id, f"approval_{verb}", f"You {verb}: {a.title}." + (f" Note: {note}" if note else ""),
              a.step_id, {"approval_id": a.id})
    log_activity(db, job_id=a.job_id, step_id=a.step_id, action_id=a.id, action=f"User {verb}: {a.title}",
                 category="approval", approval_status=a.status, input_summary=note)

    job = db.get(Job, a.job_id)
    still_pending = db.scalar(select(func.count()).select_from(ApprovalRequest).where(
        ApprovalRequest.job_id == a.job_id, ApprovalRequest.status == "pending")) or 0
    if still_pending == 0 and job.status == "waiting_approval":
        job.status = "in_progress"
        job.status_message = "All approvals are decided. Amber is continuing."
        return a, job.id
    if still_pending:
        job.status_message = f"Waiting for your decision on {still_pending} more approval(s)."
    return a, None


# ---------------------------------------------------------------- shared by the REST API and the MCP server
def approval_view(db: Session, a: ApprovalRequest) -> dict:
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
        **approvers_view(db, a),
    }


def decide_and_continue(db: Session, approval_id: str, decision: str, *, note: str | None,
                        confirm_irreversible: bool, user_id: str) -> tuple[dict, bool]:
    """Record the decision, then let the job continue (the job performs the approved action itself, once).
    Returns (approval view, job_resumed). Raises LookupError / DecisionError like `decide`."""
    from app.workers import worker  # avoid an import cycle

    a, continue_job = decide(db, approval_id, decision, note=note,
                             confirm_irreversible=confirm_irreversible, user_id=user_id)
    db.commit()
    if continue_job:
        worker.submit(continue_job)
    db.refresh(a)
    return approval_view(db, a), bool(continue_job)
