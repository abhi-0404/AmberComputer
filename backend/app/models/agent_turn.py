"""One iteration of the agent loop (Phase 2).

Why a table: the loop's memory must survive a restart. Each time the model asks
for something, one AgentTurn row is saved together with the result (in the same
commit). After a crash the loop reloads these rows, rebuilds the conversation and
asks the model only for the NEXT turn - finished tool calls are never repeated.
"""
from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.common import new_id, utcnow


class AgentTurn(Base):
    __tablename__ = "agent_turns"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("trn"))
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True)
    step_id: Mapped[str] = mapped_column(ForeignKey("job_steps.id"), index=True)
    index: Mapped[int]  # 0, 1, 2 ... within the step
    # tool (ran) | error (tool failed - error sent back to the model) | refused (not allowed)
    # | approval (outside action - waiting for a person) | finish (the model's answer)
    kind: Mapped[str]
    tool_name: Mapped[str] = mapped_column(default="")
    args: Mapped[dict] = mapped_column(JSON, default=dict)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)  # provider data that must be sent back (e.g. Gemini signature)
    observation: Mapped[dict | None] = mapped_column(JSON)  # what the model is told; None = still waiting
    approval_key: Mapped[str | None]  # idempotency key of the approval this turn waits for
    tool_execution_id: Mapped[str | None]
    note: Mapped[str] = mapped_column(Text, default="")  # plain-language line for the activity log
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
