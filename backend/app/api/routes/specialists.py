from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.skills import SKILLS
from app.agents.specialists import SPECIALISTS
from app.database import get_db
from app.models import AgentExecution, Job

router = APIRouter(prefix="/specialists", tags=["specialists"])


@router.get("")
def list_specialists(db: Session = Depends(get_db)) -> list[dict]:
    out = []
    for key, s in SPECIALISTS.items():
        jobs_handled = db.scalar(select(func.count(func.distinct(AgentExecution.job_id)))
                                 .where(AgentExecution.specialist == key)) or 0
        last = db.scalar(select(AgentExecution).where(AgentExecution.specialist == key)
                         .order_by(AgentExecution.started_at.desc()).limit(1))
        running = db.scalar(select(func.count()).select_from(AgentExecution)
                            .where(AgentExecution.specialist == key, AgentExecution.status == "running")) or 0
        last_job = db.get(Job, last.job_id) if last else None
        out.append({
            "key": key, "name": s.name, "purpose": s.purpose, "capabilities": s.capabilities,
            "remote": s.remote, "contract": s.contract,
            "skills": [{"key": k.key, "title": k.title} for k in SKILLS.values() if k.specialist == key],
            "status": "working" if running else "idle",
            "jobs_handled": jobs_handled,
            "last_execution": last and {
                "at": last.started_at, "job_id": last.job_id, "job_title": last_job.title if last_job else None,
                "summary": (last.output or {}).get("summary"), "confidence": last.confidence, "status": last.status,
            },
        })
    return out
