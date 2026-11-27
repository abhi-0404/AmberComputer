import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.models import Job, JobEvent, Project, ProjectDocument
from app.schemas.job import JobCreate
from app.services.job_views import job_detail, job_summary
from app.services.journey import build_journey
from app.services.journal import add_event, log_activity, save_checkpoint
from app.workers import worker

router = APIRouter(prefix="/jobs", tags=["jobs"])
STREAM_SECONDS = 15  # each SSE connection lasts this long, then the browser reconnects

FILTERS = {
    "in_progress": ("planning", "in_progress"),
    "waiting_approval": ("waiting_approval",),
    "waiting_response": ("waiting_response",),
    "waiting": ("waiting_approval", "waiting_response"),
    "paused": ("paused",),
    "failed": ("failed", "blocked"),
    "completed": ("completed",),
}


def _get(db: Session, job_id: str) -> Job:
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


@router.post("", status_code=201)
def create_job(body: JobCreate, db: Session = Depends(get_db)) -> dict:
    project = db.get(Project, body.project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    # attachments must be real documents of THIS project (never trust ids from the browser blindly)
    found = set(db.scalars(select(ProjectDocument.id).where(ProjectDocument.id.in_(body.attachment_ids),
                                                            ProjectDocument.project_id == project.id)))
    if missing := [i for i in body.attachment_ids if i not in found]:
        raise HTTPException(422, f"Attachment(s) not found in this project: {', '.join(missing)}")
    job = Job(project_id=project.id, title=body.instruction[:70], instruction=body.instruction,
              deadline=body.deadline, created_by="usr_demo", status="planning", is_demo=project.is_demo,
              attachment_ids=body.attachment_ids, status_message="Amber is about to read your request.")
    db.add(job)
    db.flush()
    log_activity(db, job_id=job.id, action="Job created from your instruction", category="system",
                 input_summary=body.instruction)
    db.commit()
    worker.submit(job.id)  # runs in the background - this request returns now
    return job_summary(job)


@router.get("")
def list_jobs(status: str | None = None, project_id: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(Job).order_by(Job.updated_at.desc())
    if project_id:
        stmt = stmt.where(Job.project_id == project_id)
    if status and status != "all":
        if status not in FILTERS:
            raise HTTPException(400, f"Unknown filter '{status}'")
        stmt = stmt.where(Job.status.in_(FILTERS[status]))
    return [job_summary(j) for j in db.scalars(stmt)]


@router.get("/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db)) -> dict:
    return job_detail(db, _get(db, job_id))


@router.get("/{job_id}/journey")
def get_journey(job_id: str, db: Session = Depends(get_db)) -> dict:
    data = build_journey(db, _get(db, job_id))
    db.commit()  # the simulation clock row may have been created
    return data


@router.post("/{job_id}/pause")
def pause_job(job_id: str, db: Session = Depends(get_db)) -> dict:
    job = _get(db, job_id)
    if job.status not in ("planning", "in_progress", "waiting_approval", "waiting_response"):
        raise HTTPException(409, f"A job that is '{job.status}' cannot be paused.")
    job.status = "paused"
    job.status_message = "Paused by you. Amber will finish its current action, then wait."
    add_event(db, job.id, "pause_requested", "You paused the job.")
    log_activity(db, job_id=job.id, action="Job paused by user", category="system")
    save_checkpoint(db, job, "Waiting for you to resume")
    db.commit()
    return job_summary(job)


@router.post("/{job_id}/resume")
def resume_job(job_id: str, db: Session = Depends(get_db)) -> dict:
    job = _get(db, job_id)
    if job.status == "completed":
        raise HTTPException(409, "This job is already completed.")
    if job.status in ("planning", "in_progress"):
        return job_summary(job)  # already running
    retried = [s for s in job.steps if s.status == "failed"]
    for s in retried:
        s.status, s.error = "upcoming", None
    job.status = "in_progress"
    job.status_message = "Amber is continuing from your saved progress."
    add_event(db, job.id, "job_resumed",
              "Amber is retrying the failed step." if retried else "Amber is continuing from your saved progress.")
    log_activity(db, job_id=job.id, action="Job resumed by user", category="system")
    db.commit()
    worker.submit(job.id)
    return job_summary(job)


@router.get("/{job_id}/stream")
async def stream_job(job_id: str, request: Request, after: int = 0) -> StreamingResponse:
    """Server-Sent Events: pushes each new JobEvent to the browser as it is saved.
    Reading from the database (not memory) means it also works after a restart."""
    with SessionLocal() as db:
        _get(db, job_id)

    # When the browser reconnects it sends the last id it saw - resume from there.
    header_id = request.headers.get("last-event-id", "")
    start_after = int(header_id) if header_id.isdigit() else after

    async def events():
        last = start_after
        yield "retry: 1000\n\n"
        # End each stream after ~15 s. EventSource reconnects automatically (and
        # resumes via Last-Event-ID). A stream that stays open forever would stop
        # the server from shutting down or reloading.
        for _ in range(STREAM_SECONDS):
            if await request.is_disconnected():
                return
            with SessionLocal() as db:
                new = db.scalars(select(JobEvent).where(JobEvent.job_id == job_id, JobEvent.id > last)
                                 .order_by(JobEvent.id)).all()
                job = db.get(Job, job_id)
                for e in new:
                    last = e.id
                    payload = {"id": e.id, "type": e.event_type, "message": e.message, "step_id": e.step_id,
                               "created_at": e.created_at, "job_status": job.status, "progress": job.progress}
                    yield f"id: {e.id}\ndata: {json.dumps(jsonable_encoder(payload))}\n\n"
            if not new:
                yield ": keep-alive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
