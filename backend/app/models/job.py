"""Everything about a job Amber is working on.

Job ──< JobPlan ──< JobStep ──< AgentExecution
                            └─< ToolExecution
Job ──< JobEvent        (timeline of what happened, in plain language)
Job ──< SavedJobState   (checkpoints used to resume after a restart)
"""
from datetime import date, datetime

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.common import new_id, utcnow

JOB_STATUSES = (
    "planning", "in_progress", "waiting_approval", "waiting_response", "waiting_input",
    "paused", "failed", "blocked", "completed",
)
STEP_STATUSES = (
    "upcoming", "in_progress", "completed", "waiting_approval",
    "waiting_response", "waiting_input", "failed", "blocked",
)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("job"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"))
    title: Mapped[str]
    instruction: Mapped[str] = mapped_column(Text)  # original user words - never modified
    status: Mapped[str] = mapped_column(default="planning")
    progress: Mapped[int] = mapped_column(default=0)  # 0-100
    deadline: Mapped[date | None]
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    current_step_id: Mapped[str | None]
    status_message: Mapped[str] = mapped_column(Text, default="")  # "What is Amber doing now?"
    final_report: Mapped[str | None] = mapped_column(Text)
    attachment_ids: Mapped[list] = mapped_column(JSON, default=list)  # ProjectDocument ids attached on New Job
    is_demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None]

    project = relationship("Project")
    plans: Mapped[list["JobPlan"]] = relationship(back_populates="job", cascade="all, delete-orphan")
    steps: Mapped[list["JobStep"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="JobStep.order_index"
    )


class JobPlan(Base):
    __tablename__ = "job_plans"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("pln"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"))
    version: Mapped[int] = mapped_column(default=1)
    is_active: Mapped[bool] = mapped_column(default=True)
    understanding: Mapped[str] = mapped_column(Text, default="")  # how Amber read the request
    objectives: Mapped[list] = mapped_column(JSON, default=list)
    constraints: Mapped[list] = mapped_column(JSON, default=list)
    missing_information: Mapped[list] = mapped_column(JSON, default=list)
    planner: Mapped[str] = mapped_column(default="demo")  # which LLM/planner produced it
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    job: Mapped[Job] = relationship(back_populates="plans")


class JobStep(Base):
    __tablename__ = "job_steps"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("stp"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"))
    plan_id: Mapped[str] = mapped_column(ForeignKey("job_plans.id"))
    order_index: Mapped[int]
    title: Mapped[str]
    description: Mapped[str] = mapped_column(Text, default="")
    skill: Mapped[str]  # capability key from app/agents/skills.py - lets a step be re-run after restart
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    specialist: Mapped[str | None]  # e.g. "document", "procurement"; None = Amber itself
    tools: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(default="upcoming")
    started_at: Mapped[datetime | None]
    completed_at: Mapped[datetime | None]
    result_summary: Mapped[str | None] = mapped_column(Text)
    result_data: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    attempt_count: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(Text)

    job: Mapped[Job] = relationship(back_populates="steps")


class AgentExecution(Base):
    """One call to a specialist agent and its structured answer."""

    __tablename__ = "agent_executions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("agx"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"))
    step_id: Mapped[str | None] = mapped_column(ForeignKey("job_steps.id"))
    specialist: Mapped[str]
    reason_selected: Mapped[str] = mapped_column(Text, default="")
    input_summary: Mapped[str] = mapped_column(Text, default="")
    input_data: Mapped[dict] = mapped_column(JSON, default=dict)
    # status, findings, evidence, assumptions, missing_information, confidence, recommendations
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    confidence: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(default="running")  # running|completed|failed
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None]


class ToolExecution(Base):
    """One tool call. External actions carry a unique idempotency key so they
    can never run twice, even after a crash and retry."""

    __tablename__ = "tool_executions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("tool"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"))
    step_id: Mapped[str | None] = mapped_column(ForeignKey("job_steps.id"))
    agent_execution_id: Mapped[str | None] = mapped_column(ForeignKey("agent_executions.id"))
    tool_name: Mapped[str]
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)
    is_external: Mapped[bool] = mapped_column(default=False)
    is_simulated: Mapped[bool] = mapped_column(default=True)
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="running")  # running|success|failed|skipped_duplicate
    error: Mapped[str | None] = mapped_column(Text)
    attempt: Mapped[int] = mapped_column(default=1)
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None]


class JobEvent(Base):
    """Append-only history of a job. The Job Journey screen is built from these."""

    __tablename__ = "job_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    step_id: Mapped[str | None]
    event_type: Mapped[str]  # job_created|plan_created|step_started|step_completed|approval_requested|...
    message: Mapped[str] = mapped_column(Text)  # plain-language sentence for humans
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class SavedJobState(Base):
    """Checkpoint written after every meaningful change."""

    __tablename__ = "saved_job_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    step_id: Mapped[str | None]
    execution_state: Mapped[str]  # mirrors job status at save time
    next_action: Mapped[str] = mapped_column(Text, default="")
    can_resume: Mapped[bool] = mapped_column(default=True)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    saved_at: Mapped[datetime] = mapped_column(default=utcnow)
