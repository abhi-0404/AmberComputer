"""Job Journey: the story of a job in plain language, built ONLY from records.

Every timeline entry comes from a JobStep row and the JobEvents linked to it -
nothing here is decorative or hard-coded progress.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.specialists import SPECIALISTS
from app.models import (
    AgentExecution, ApprovalRequest, ExternalResponse, Job, JobEvent, SavedJobState, SpecialistConflict,
)
from app.simulation.clock import current_day

# skill -> (done wording, future wording, "what Amber will do" sentence)
WORDING = {
    "search_project_records": ("Searched project records", "Search project records",
                               "Amber will look through project documents for anything related."),
    "check_technical_specs": ("Checked the technical specification", "Check the technical specification",
                              "Amber will read the specification and list its requirements."),
    "find_overdue_submittals": ("Found the overdue submittals", "Find overdue submittals",
                                "Amber will compare every submittal's due date with today."),
    "check_missing_documents": ("Checked for missing documents", "Check for missing documents",
                                "Amber will look for submitted items with no file on record."),
    "review_delivery_status": ("Checked equipment deliveries", "Check equipment deliveries",
                               "Amber will compare planned and revised delivery dates."),
    "compare_quotations": ("Compared supplier quotations", "Compare supplier quotations",
                           "Amber will check each quotation against the requirements and budget."),
    "identify_responsible_vendors": ("Identified the responsible vendors", "Identify responsible vendors",
                                     "Amber will match each issue to a vendor and find their contact."),
    "analyse_schedule_impact": ("Checked the construction schedule impact", "Check construction schedule impact",
                                "Amber will work out which activities move because of late deliveries."),
    "assess_risks": ("Assessed the project risks", "Assess project risks",
                     "Amber will rank the risks it found by likelihood and impact."),
    "check_lead_times": ("Checked delivery dates with two specialists", "Check delivery dates",
                         "Amber will ask two independent specialists when each offer would arrive, and settle "
                         "any disagreement - or ask you."),
    "draft_purchase_order": ("Drafted the purchase order", "Draft the purchase order",
                             "Amber will prepare the order for the recommended offer and ask for your approval."),
    "purchase_recommendation": ("Prepared a purchase recommendation", "Prepare a purchase recommendation",
                                "Amber will recommend a supplier that meets the specification."),
    "recovery_plan": ("Prepared recovery options", "Prepare recovery options",
                      "Amber will suggest ways to win back lost time, for you to decide on."),
    "draft_vendor_emails": ("Prepared vendor emails", "Prepare vendor emails",
                            "Amber will write a follow-up email for each vendor."),
    "send_approved_emails": ("Contacted the vendors", "Contact vendors",
                             "After you approve, Amber will send the emails you approved - and only those."),
    "track_vendor_replies": ("Tracked vendor replies", "Track vendor replies",
                             "Amber will wait for replies and record what each vendor says."),
    "update_project_records": ("Updated project records", "Update project records",
                               "If you approve, Amber will record the new dates in the tracker."),
    "final_report": ("Prepared the final report", "Prepare final report",
                     "Amber will summarise results, decisions and open items with evidence."),
}

NOW_TEXT = {
    "in_progress": "Amber is working on this right now.",
    "waiting_approval": "Waiting for your approval.",
    "waiting_response": "Waiting for a reply from outside.",
    "waiting_input": "Amber asked you a question and is waiting for your answer.",
    "failed": "This step ran into a problem.",
}


def build_journey(db: Session, job: Job) -> dict:
    steps = sorted(job.steps, key=lambda s: s.order_index)
    events = db.scalars(select(JobEvent).where(JobEvent.job_id == job.id).order_by(JobEvent.id)).all()
    by_step: dict[str, list[JobEvent]] = {}
    for e in events:
        if e.step_id:
            by_step.setdefault(e.step_id, []).append(e)
    plan_ev = next((e for e in events if e.event_type == "plan_created"), None)
    consulted: dict[str, list] = {}  # step -> the remote specialists Amber asked during it
    for a in db.scalars(select(AgentExecution).where(AgentExecution.job_id == job.id).order_by(AgentExecution.started_at)):
        spec = SPECIALISTS.get(a.specialist)
        if spec is not None and spec.remote and a.step_id:
            consulted.setdefault(a.step_id, []).append({
                "key": a.specialist, "name": spec.name, "status": a.status,
                "transport": (a.input_data or {}).get("transport"), "contract": (a.input_data or {}).get("contract"),
                "answer": (a.output or {}).get("summary")})
    day = current_day(db)

    timeline = [{
        "key": "understood", "kind": "understood",
        "title": "Amber understood your request" if plan_ev else "Amber is reading your request",
        "status": "completed" if plan_ev else "in_progress",
        "description": plan_ev.message if plan_ev else "Amber is working out what needs to be done.",
        "specialist": None, "at": plan_ev.created_at if plan_ev else job.created_at, "notes": [],
        "is_current": not plan_ev, "added_by_amber": None,
    }]
    for s in steps:
        past, future, will = WORDING.get(s.skill, (s.title, s.title, s.description))
        if s.params and s.params.get("recheck"):
            past, future = "Re-checked the schedule with new delivery dates", s.title
        notable = [e for e in by_step.get(s.id, []) if e.event_type in (
            "vendor_replied", "vendor_no_reply", "approval_requested", "approval_approved", "approval_rejected",
            "approval_reminder", "step_retry", "step_failed", "conflict_found", "specialists_disagreed")]
        if s.status == "completed":
            title, desc = past, s.result_summary or ""
        elif s.status == "upcoming":
            title, desc = future, will
        else:
            title, desc = future, s.result_summary or NOW_TEXT.get(s.status, "")
        timeline.append({
            "key": s.id, "kind": "step", "title": title, "status": s.status, "description": desc,
            "specialist": SPECIALISTS[s.specialist].name if s.specialist else "Amber",
            "at": s.completed_at or s.started_at, "notes": [{"message": e.message, "at": e.created_at,
                                                             "type": e.event_type} for e in notable[-4:]],
            "is_current": s.id == job.current_step_id and s.status != "completed",
            "added_by_amber": (s.params or {}).get("added_by_amber"),
            "skill": s.skill, "checked": _checked(s), "consulted": consulted.get(s.id, []),
        })

    # --- What is Amber doing now?
    pending = db.scalars(select(ApprovalRequest).where(ApprovalRequest.job_id == job.id,
                                                       ApprovalRequest.status == "pending")).all()
    waits = db.scalars(select(ExternalResponse).where(ExternalResponse.job_id == job.id,
                                                      ExternalResponse.status == "waiting")).all()
    now = {
        "status": job.status, "headline": _headline(job, len(pending), len(waits)), "detail": job.status_message,
        "approvals": [{"id": a.id, "title": a.title, "waiting_days": day - a.created_sim_day} for a in pending],
        "waiting_for": [{"id": w.id, "text": w.waiting_for, "waiting_days": day - w.created_sim_day,
                         "is_simulated": w.is_simulated} for w in waits],
    }

    # --- What happens next? (expected, not guaranteed)
    upcoming = [s for s in steps if s.status != "completed"]
    nxt = []
    for s in upcoming[:4]:
        will = WORDING.get(s.skill, (None, None, s.description))[2]
        nxt.append({"title": WORDING.get(s.skill, (None, s.title))[1], "text": will,
                    "condition": ("Only after your approval." if s.skill in ("send_approved_emails", "update_project_records",
                                                                             "draft_purchase_order") else
                                  "Depends on vendor replies." if s.skill == "track_vendor_replies" else None)})

    cp = db.scalar(select(SavedJobState).where(SavedJobState.job_id == job.id).order_by(SavedJobState.id.desc()).limit(1))
    done = sum(s.status == "completed" for s in steps)
    return {
        "job": {"id": job.id, "title": job.title, "instruction": job.instruction, "status": job.status,
                "project_name": job.project.name, "progress": job.progress, "is_demo": job.is_demo,
                "steps_total": len(steps), "steps_completed": done, "created_at": job.created_at,
                "completed_at": job.completed_at},
        "plan": {"understanding": job.plans[-1].understanding, "objectives": job.plans[-1].objectives,
                 "constraints": job.plans[-1].constraints, "planner": job.plans[-1].planner} if job.plans else None,
        "timeline": timeline, "now": now, "next": nxt,
        "conflicts": [_conflict(c, steps) for c in db.scalars(
            select(SpecialistConflict).where(SpecialistConflict.job_id == job.id).order_by(SpecialistConflict.created_at))],
        "saved": {
            "saved_at": cp.saved_at if cp else None, "execution_state": cp.execution_state if cp else job.status,
            "next_action": cp.next_action if cp else "", "can_resume": job.status in ("paused", "failed"),
            "will_continue_automatically": job.status in ("waiting_approval", "waiting_response", "waiting_input"),
        },
        "simulated_day": day,
    }


def _checked(s) -> dict | None:
    """How Amber checked this step's output (the verifier's verdict, in short)."""
    v = (s.result_data or {}).get("verification")
    if not v:
        return None
    return {"status": v["status"], "summary": v["summary"], "checks": len(v["checks"]),
            "failed": [c["check"] for c in v["checks"] if not c["passed"]]}


def _conflict(c: SpecialistConflict, steps) -> dict:
    """Who said what, how Amber re-checked it, and how it was settled."""
    return {"id": c.id, "topic": c.topic, "subject": c.subject, "claims": c.claims, "tie_break": c.tie_break,
            "resolution": c.resolution, "outcome": c.outcome, "created_at": c.created_at,
            "step_title": next((s.title for s in steps if s.id == c.step_id), None)}


def _headline(job: Job, n_approvals: int, n_waits: int) -> str:
    return {
        "planning": "Amber is reading your request and planning the work.",
        "in_progress": job.status_message or "Amber is working.",
        "waiting_approval": f"Amber is waiting for your approval ({n_approvals} item{'s' if n_approvals != 1 else ''}).",
        "waiting_response": f"Amber is waiting for {n_waits} vendor repl{'y' if n_waits == 1 else 'ies'}.",
        "waiting_input": "Amber was not sure enough to continue, so it asked you a question.",
        "paused": "You paused this job. Nothing will happen until you resume it.",
        "failed": "Amber ran into a problem and stopped safely. You can retry.",
        "completed": "Amber has finished this job. The final report is ready.",
    }.get(job.status, job.status_message)
