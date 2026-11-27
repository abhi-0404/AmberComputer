"""ADAPT: change the plan when new facts arrive.

After each completed step the engine asks: "does what we just learned mean the
plan should change?" If so, a new step is inserted right after the current one
and the change is recorded in plain language - the plan is never silently edited.
"""
from sqlalchemy.orm import Session

from app.agents.skills import SKILLS
from app.agents.types import SpecialistResult
from app.models import Job, JobStep
from app.services.journal import add_event, log_activity


def _insert_after(db: Session, job: Job, after: JobStep, skill_key: str, title: str, reason: str,
                  params: dict | None = None) -> JobStep:
    skill = SKILLS[skill_key]
    for s in job.steps:
        if s.order_index > after.order_index:
            s.order_index += 1
    new = JobStep(plan_id=after.plan_id, order_index=after.order_index + 1, title=title,
                  description=skill.description, skill=skill_key,
                  params={**(params or {}), "added_by_amber": reason}, specialist=skill.specialist,
                  tools=list(skill.tools))
    job.steps.append(new)
    db.flush()
    add_event(db, job.id, "plan_updated", f"Amber added a step to the plan: '{title}' - {reason}", new.id,
              {"reason": reason})
    log_activity(db, job_id=job.id, step_id=new.id, action=f"Adapted the plan: added '{title}'", category="plan",
                 output_summary=reason)
    return new


def adapt_plan(db: Session, job: Job, step: JobStep, result: SpecialistResult) -> None:
    skills_in_plan = {s.skill for s in job.steps}

    # Vendor replies contain dates -> keep the records current (with approval)
    if (step.skill == "track_vendor_replies" and result.data.get("record_updates")
            and "update_project_records" not in skills_in_plan):
        _insert_after(db, job, step, "update_project_records", "Update project records",
                      "vendor replies contain new dates that should be recorded.")

    # Delivery dates changed -> the earlier schedule analysis is out of date
    if step.skill == "update_project_records" and result.data.get("delivery_changed"):
        did_schedule = any(s.skill == "analyse_schedule_impact" and s.status == "completed" for s in job.steps)
        already = any(s.skill == "analyse_schedule_impact" and (s.params or {}).get("recheck") for s in job.steps)
        if did_schedule and not already:
            _insert_after(db, job, step, "analyse_schedule_impact", "Re-check schedule impact with new delivery dates",
                          "a vendor changed a delivery date, so the earlier schedule check is out of date.",
                          {"recheck": True})
