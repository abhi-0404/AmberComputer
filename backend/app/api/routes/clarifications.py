"""Questions Amber asked because it was not sure enough (Phase 5). Answer one to let the job continue."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ClarificationRequest
from app.services.clarifications import AnswerError, answer_and_continue, view

router = APIRouter(prefix="/clarifications", tags=["clarifications"])


@router.get("")
def list_questions(status: str = "all", job_id: str | None = None, db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(ClarificationRequest).order_by(ClarificationRequest.created_at.desc())
    if status != "all":
        if status not in ("pending", "answered"):
            raise HTTPException(400, f"Unknown filter '{status}'")
        stmt = stmt.where(ClarificationRequest.status == status)
    if job_id:
        stmt = stmt.where(ClarificationRequest.job_id == job_id)
    return [view(q, db) for q in db.scalars(stmt)]


class Answer(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)
    proceed: bool = True


@router.post("/{question_id}/answer")
def answer_question(question_id: str, body: Answer, db: Session = Depends(get_db)) -> dict:
    try:
        v, resumed = answer_and_continue(db, question_id, body.answer, body.proceed, user_id="usr_demo")
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except AnswerError as e:
        raise HTTPException(409, str(e)) from e
    return {**v, "job_resumed": resumed}
