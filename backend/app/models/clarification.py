from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.common import new_id, utcnow


class ClarificationRequest(Base):
    """Amber was not sure enough about a step, so it stopped and asked a person.

    The step's work is kept (step.result_data); the answer lets the job continue from exactly
    there without redoing it.

    reasons  [{signal, effect, detail}] - why the confidence was low (from app/agents/confidence.py)
    status   "pending" | "answered"
    proceed  True = continue with the answer as an assumption; False = stop (the job is paused)
    """

    __tablename__ = "clarification_requests"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("clr"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    step_id: Mapped[str] = mapped_column(ForeignKey("job_steps.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    confidence: Mapped[float]
    threshold: Mapped[float]
    status: Mapped[str] = mapped_column(default="pending", index=True)
    answer: Mapped[str | None] = mapped_column(Text)
    proceed: Mapped[bool | None] = mapped_column(Boolean)
    answered_by: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    answered_at: Mapped[datetime | None]
