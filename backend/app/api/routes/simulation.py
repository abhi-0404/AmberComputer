"""Demo-mode controls for the simulated outside world. Disabled when DEMO_MODE=false."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import ExternalResponse, Job, Vendor
from app.services.journal import log_activity
from app.simulation import service
from app.simulation.clock import get_clock
from app.tools import TOOLS, faults
from app.workers import worker

router = APIRouter(prefix="/simulation", tags=["simulation"])


def demo_only() -> None:
    if not get_settings().demo_mode:
        raise HTTPException(403, "Simulation controls are only available in demo mode")


def _continue(db: Session, job_ids: list[str]) -> list[str]:
    """Put jobs that were waiting for a reply back on the queue."""
    resumed = []
    for jid in job_ids:
        job = db.get(Job, jid)
        if job and job.status == "waiting_response":
            job.status = "in_progress"
            job.status_message = "New information arrived. Amber is checking it."
            resumed.append(jid)
    db.commit()
    for jid in resumed:
        worker.submit(jid)
    return resumed


@router.get("", dependencies=[Depends(demo_only)])
def status(db: Session = Depends(get_db)) -> dict:
    waits = db.scalars(select(ExternalResponse).where(ExternalResponse.status == "waiting")).all()
    day = get_clock(db).day
    db.commit()
    return {
        "day": day,
        "waiting": [{"id": w.id, "job_id": w.job_id, "waiting_for": w.waiting_for,
                     "vendor": (db.get(Vendor, w.vendor_id).name if w.vendor_id else None),
                     "waiting_days": day - w.created_sim_day,
                     "reply_expected": w.reply_due_day is not None} for w in waits],
        "injected_faults": faults.pending(),
    }


class Advance(BaseModel):
    days: int = Field(1, ge=1, le=14)


@router.post("/advance", dependencies=[Depends(demo_only)])
def advance(body: Advance, db: Session = Depends(get_db)) -> dict:
    happened, job_ids = service.advance(db, body.days)
    log_activity(db, job_id=None, action=f"Simulation: advanced time by {body.days} day(s)", category="system",
                 status="info", output_summary=" | ".join(happened), is_simulated=True)
    return {"day": get_clock(db).day, "happened": happened, "resumed_jobs": _continue(db, job_ids)}


@router.post("/responses/{ext_id}/reply", dependencies=[Depends(demo_only)])
def reply_now(ext_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        summary, job_id = service.force_reply(db, ext_id)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    return {"happened": [summary], "resumed_jobs": _continue(db, [job_id])}


DEMO_JOBS = [
    "Find all submittals that are more than seven days overdue, identify the responsible vendors, prepare "
    "follow-up emails, and identify schedule risks.",
    "Review the switchgear procurement package, compare supplier quotations, check the technical specifications, "
    "identify missing information, and prepare a purchase recommendation.",
    "Review the project schedule, identify activities affected by delayed equipment deliveries, analyse "
    "dependencies, and prepare a recovery recommendation.",
]


@router.post("/demo-jobs", dependencies=[Depends(demo_only)], status_code=201)
def start_demo_jobs(db: Session = Depends(get_db)) -> dict:
    """Start the three demonstration jobs through the REAL engine (nothing pre-recorded)."""
    from app.models import Job

    ids = []
    for text in DEMO_JOBS:
        job = Job(project_id="prj_alpha", title=text[:70], instruction=text, created_by="usr_demo",
                  status="planning", is_demo=True, status_message="Amber is about to read your request.")
        db.add(job)
        db.flush()
        ids.append(job.id)
    log_activity(db, job_id=None, action="Started the 3 demonstration jobs", category="system", is_simulated=True)
    db.commit()
    for jid in ids:
        worker.submit(jid)
    return {"job_ids": ids}


class Fault(BaseModel):
    tool_name: str
    after: int = Field(0, ge=0, le=10)  # successful calls before the failure


@router.post("/faults", dependencies=[Depends(demo_only)])
def inject_fault(body: Fault, db: Session = Depends(get_db)) -> dict:
    if body.tool_name not in TOOLS:
        raise HTTPException(404, f"Unknown tool '{body.tool_name}'")
    faults.inject(body.tool_name, after=body.after)
    which = "next" if body.after == 0 else f"call number {body.after + 1} of"
    log_activity(db, job_id=None, action=f"Simulation: the {which} '{body.tool_name}' will fail once",
                 category="system", status="info", is_simulated=True)
    db.commit()
    return {"injected_faults": faults.pending()}
