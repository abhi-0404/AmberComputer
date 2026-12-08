from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.common import new_id, utcnow


class SpecialistConflict(Base):
    """Two specialists disagreed. Kept so a person can see who said what, and how it was settled.

    claims     [{specialist, name, says, basis}] - one per specialist, in the order they were asked
    tie_break  {method, finding, sides_with, quote, page} - an independent re-check by the conductor
    resolution "resolved" (the tie-break settled it, and the decision does not depend on it)
               | "escalated" (a person must decide)
    """

    __tablename__ = "specialist_conflicts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("cfl"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    step_id: Mapped[str | None] = mapped_column(ForeignKey("job_steps.id"))
    topic: Mapped[str]                      # e.g. "Delivery date"
    subject: Mapped[str]                    # e.g. "Voltline Electrical Systems (VQ-2291)"
    claims: Mapped[list] = mapped_column(JSON, default=list)
    tie_break: Mapped[dict] = mapped_column(JSON, default=dict)
    resolution: Mapped[str] = mapped_column(default="escalated")
    outcome: Mapped[str] = mapped_column(Text, default="")  # one plain sentence for the person
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
