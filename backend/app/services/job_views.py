"""Turns job records into the JSON the screens need (one place, so every screen agrees)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.specialists import SPECIALISTS
from app.models import (
    ActivityLog, AgentExecution, ApprovalRequest, ExternalResponse, Job, JobEvent, SavedJobState, ToolExecution,
)


def job_summary(job: Job) -> dict:
    steps = job.steps
    return {
        "id": job.id, "title": job.title, "instruction": job.instruction, "status": job.status,
        "status_message": job.status_message, "progress": job.progress,
        "project_id": job.project_id, "project_name": job.project.name if job.project else None,
        "created_at": job.created_at, "updated_at": job.updated_at, "completed_at": job.completed_at,
        "deadline": job.deadline, "is_demo": job.is_demo,
        "steps_total": len(steps), "steps_completed": sum(s.status == "completed" for s in steps),
        "current_step": next((s.title for s in steps if s.id == job.current_step_id), None),
    }


def job_detail(db: Session, job: Job) -> dict:
    plan = next((p for p in job.plans if p.is_active), None)
    agent_execs = db.scalars(select(AgentExecution).where(AgentExecution.job_id == job.id)
                             .order_by(AgentExecution.started_at)).all()
    tools = db.scalars(select(ToolExecution).where(ToolExecution.job_id == job.id)
                       .order_by(ToolExecution.started_at)).all()
    activity = db.scalars(select(ActivityLog).where(ActivityLog.job_id == job.id).order_by(ActivityLog.id)).all()
    events = db.scalars(select(JobEvent).where(JobEvent.job_id == job.id).order_by(JobEvent.id)).all()
    approvals = db.scalars(select(ApprovalRequest).where(ApprovalRequest.job_id == job.id)).all()
    waits = db.scalars(select(ExternalResponse).where(ExternalResponse.job_id == job.id)).all()
    checkpoint = db.scalar(select(SavedJobState).where(SavedJobState.job_id == job.id)
                           .order_by(SavedJobState.id.desc()).limit(1))

    return {
        **job_summary(job),
        "final_report": job.final_report,
        "plan": plan and {
            "understanding": plan.understanding, "objectives": plan.objectives, "constraints": plan.constraints,
            "missing_information": plan.missing_information, "planner": plan.planner, "created_at": plan.created_at,
            # "ai" = an AI model planned (and may run the agent loop); "rules" = the offline keyword planner
            "mode": "ai" if plan.planner.startswith("ai:") else "rules",
        },
        "steps": [{
            "id": s.id, "order": s.order_index + 1, "title": s.title, "description": s.description, "skill": s.skill,
            "specialist": s.specialist,
            "specialist_name": SPECIALISTS[s.specialist].name if s.specialist else "Amber",
            "status": s.status, "started_at": s.started_at, "completed_at": s.completed_at,
            "result_summary": s.result_summary, "result": s.result_data or {}, "evidence": s.evidence or [],
            "attempts": s.attempt_count, "error": s.error, "tools": s.tools,
            "added_by_amber": (s.params or {}).get("added_by_amber"),
        } for s in job.steps],
        "agent_executions": [{
            "id": a.id, "step_id": a.step_id, "specialist": a.specialist,
            "specialist_name": SPECIALISTS[a.specialist].name if a.specialist in SPECIALISTS else a.specialist,
            "reason_selected": a.reason_selected, "input_summary": a.input_summary, "input_data": a.input_data,
            "output": a.output, "confidence": a.confidence, "status": a.status,
            "started_at": a.started_at, "finished_at": a.finished_at,
        } for a in agent_execs],
        "tool_executions": [{
            "id": t.id, "step_id": t.step_id, "tool_name": t.tool_name, "status": t.status, "input": t.input,
            "output": {k: v for k, v in (t.output or {}).items() if not k.startswith("_")},
            "summary": (t.output or {}).get("_summary"), "is_external": t.is_external,
            "is_simulated": t.is_simulated, "idempotency_key": t.idempotency_key, "attempt": t.attempt,
            "error": t.error, "started_at": t.started_at, "finished_at": t.finished_at,
        } for t in tools],
        "activity": [activity_row(a) for a in activity],
        "events": [{"id": e.id, "type": e.event_type, "message": e.message, "step_id": e.step_id,
                    "data": e.data, "created_at": e.created_at} for e in events],
        "approvals": [{"id": a.id, "title": a.title, "status": a.status, "target": a.target,
                       "action_type": a.action_type, "step_id": a.step_id, "created_at": a.created_at}
                      for a in approvals],
        "waiting_for": [{"id": w.id, "waiting_for": w.waiting_for, "status": w.status, "source": w.source,
                         "is_simulated": w.is_simulated, "created_at": w.created_at} for w in waits],
        "checkpoint": checkpoint and {"saved_at": checkpoint.saved_at, "execution_state": checkpoint.execution_state,
                                      "next_action": checkpoint.next_action, "can_resume": checkpoint.can_resume},
    }


def activity_row(a: ActivityLog) -> dict:
    return {"id": a.id, "timestamp": a.timestamp, "job_id": a.job_id, "step_id": a.step_id,
            "action_id": a.action_id, "action": a.action, "category": a.category, "tool_name": a.tool_name,
            "specialist": a.specialist, "input_summary": a.input_summary, "output_summary": a.output_summary,
            "verification_result": a.verification_result, "approval_status": a.approval_status,
            "status": a.status, "error_details": a.error_details, "is_simulated": a.is_simulated}
