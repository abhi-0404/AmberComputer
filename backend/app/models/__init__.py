"""Importing this package registers every table with SQLAlchemy's Base."""
from app.models.activity import ActivityLog, Notification
from app.models.approval import ApprovalRequest, ExternalResponse, SimulationClock
from app.models.job import (
    AgentExecution, Job, JobEvent, JobPlan, JobStep, SavedJobState, ToolExecution,
)
from app.models.project import (
    DeliveryRecord, EmailMessage, Project, ProjectDocument, PurchaseOrder,
    Quotation, ScheduleActivity, Submittal, Vendor,
)
from app.models.user import AppSetting, User

__all__ = [
    "AppSetting",
    "ActivityLog", "AgentExecution", "ApprovalRequest", "DeliveryRecord", "EmailMessage",
    "ExternalResponse", "Job", "JobEvent", "JobPlan", "JobStep", "Notification", "Project",
    "ProjectDocument", "PurchaseOrder", "Quotation", "SavedJobState", "ScheduleActivity", "SimulationClock",
    "Submittal", "ToolExecution", "User", "Vendor",
]
