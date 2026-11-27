"""Human approvals and things Amber is waiting on from the outside world."""
from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.common import new_id, utcnow


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("apr"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    step_id: Mapped[str | None] = mapped_column(ForeignKey("job_steps.id"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    action_type: Mapped[str]  # send_email|place_purchase_order|update_record|contract_commitment
    title: Mapped[str]
    description: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)  # why Amber wants to do this
    target: Mapped[str]  # recipient / record
    proposed_changes: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    is_irreversible: Mapped[bool] = mapped_column(default=True)
    # pending|approved|rejected|executed|failed
    status: Mapped[str] = mapped_column(default="pending")
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    decided_by: Mapped[str | None]
    decided_at: Mapped[datetime | None]
    decision_note: Mapped[str | None] = mapped_column(Text)
    executed_at: Mapped[datetime | None]
    created_sim_day: Mapped[int] = mapped_column(default=0)  # simulated day it was requested
    reminders_sent: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class ExternalResponse(Base):
    """Something Amber waits for: a vendor reply, an approver, a delivery update."""

    __tablename__ = "external_responses"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("ext"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    step_id: Mapped[str | None] = mapped_column(ForeignKey("job_steps.id"))
    approval_id: Mapped[str | None] = mapped_column(ForeignKey("approval_requests.id"))
    vendor_id: Mapped[str | None] = mapped_column(ForeignKey("vendors.id"))
    source: Mapped[str]  # vendor_email|delivery_update|approver
    waiting_for: Mapped[str] = mapped_column(Text)  # plain-language description
    status: Mapped[str] = mapped_column(default="waiting")  # waiting|received|timed_out
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    is_simulated: Mapped[bool] = mapped_column(default=True)
    # Simulated clock: when it started waiting, when the (simulated) reply is due,
    # and when Amber stops waiting. reply_due_day=None means "never replies".
    created_sim_day: Mapped[int] = mapped_column(default=0)
    reply_due_day: Mapped[int | None]
    timeout_day: Mapped[int | None]
    received_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class SimulationClock(Base):
    """Demo-mode clock. 'Day N' = N simulated days since the demo started.
    Lets you test multi-day jobs (late replies, waiting approvers) in seconds."""

    __tablename__ = "simulation_clock"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    day: Mapped[int] = mapped_column(default=0)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
