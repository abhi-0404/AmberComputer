"""Creating jobs - shared by the REST API (the web app) and the MCP server (Amber).

One function, so both doors into Amber follow exactly the same rules.
Raises LookupError (something doesn't exist) or ValueError (bad input); each
caller turns those into its own kind of error (HTTP 404/422, MCP tool error).
"""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Job, Project, ProjectDocument
from app.services.journal import log_activity


def create_job(db: Session, *, instruction: str, project_id: str, deadline: date | None = None,
               attachment_ids: list[str] | tuple = (), created_by: str = "usr_demo",
               source: str = "your instruction") -> Job:
    from app.workers import worker  # imported here to avoid an import cycle (worker -> engine -> services)

    instruction = (instruction or "").strip()
    if len(instruction) < 10:
        raise ValueError("Please describe the job in at least a few words (10 or more characters).")
    if len(instruction) > 4000:
        raise ValueError("The instruction is too long (maximum 4000 characters).")
    attachment_ids = list(attachment_ids)
    if len(attachment_ids) > 10:
        raise ValueError("At most 10 attachments per job.")
    project = db.get(Project, project_id)
    if not project:
        raise LookupError(f"Project not found: '{project_id}'. Use list_projects to see valid ids.")
    # attachments must be real documents of THIS project (never trust ids from a client blindly)
    found = set(db.scalars(select(ProjectDocument.id).where(ProjectDocument.id.in_(attachment_ids),
                                                            ProjectDocument.project_id == project.id)))
    if missing := [i for i in attachment_ids if i not in found]:
        raise ValueError(f"Attachment(s) not found in this project: {', '.join(missing)}")

    job = Job(project_id=project.id, title=instruction[:70], instruction=instruction, deadline=deadline,
              created_by=created_by, status="planning", is_demo=project.is_demo, attachment_ids=attachment_ids,
              status_message="Amber is about to read your request.")
    db.add(job)
    db.flush()
    log_activity(db, job_id=job.id, action=f"Job created from {source}", category="system",
                 input_summary=instruction)
    db.commit()
    worker.submit(job.id)  # runs in the background - the caller returns now
    return job
