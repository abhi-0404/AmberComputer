"""Audit trail and user notifications."""
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.common import new_id, utcnow


class ActivityLog(Base):
    """Every action Amber takes is written here - the audit log."""

    __tablename__ = "activity_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id"), index=True)
    step_id: Mapped[str | None]
    action_id: Mapped[str | None]  # id of the tool/agent execution or approval
    action: Mapped[str]  # plain-language description
    category: Mapped[str] = mapped_column(default="info")  # plan|search|read|tool|agent|verify|approval|error|system
    tool_name: Mapped[str | None]
    specialist: Mapped[str | None]
    input_summary: Mapped[str | None] = mapped_column(Text)
    output_summary: Mapped[str | None] = mapped_column(Text)
    verification_result: Mapped[str | None]
    approval_status: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="success")  # success|failed|waiting|info
    error_details: Mapped[str | None] = mapped_column(Text)
    is_simulated: Mapped[bool] = mapped_column(default=False)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: new_id("ntf"))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id"))
    kind: Mapped[str] = mapped_column(default="info")  # info|approval|alert|completed
    title: Mapped[str]
    body: Mapped[str] = mapped_column(Text, default="")
    is_read: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
