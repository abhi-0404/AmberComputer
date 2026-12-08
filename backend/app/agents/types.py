"""Shared data shapes for the agent layer."""
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from app.models import Job, JobStep
    from app.tools import ToolRunner


@dataclass
class SpecialistResult:
    """What every specialist must return - the structured contract from the spec."""

    # completed | partial (done, with gaps) | waiting_approval | waiting_response | failed
    # (waiting_input is set by the engine when it asks a person - never by a specialist)
    status: str = "completed"
    summary: str = ""
    findings: list[dict] = field(default_factory=list)  # each: {"label", "detail", ...}
    evidence: list[dict] = field(default_factory=list)  # each: {"type", "id", "label", "source"}
    assumptions: list[str] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    # 0..1, COMPUTED by the engine (app/agents/confidence.py) after verification - specialists never set it
    confidence: float | None = None
    confidence_reasons: list[dict] = field(default_factory=list)  # each: {"signal", "effect", "detail"}
    recommendations: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)  # disagreements Amber must surface
    data: dict[str, Any] = field(default_factory=dict)  # machine-readable payload for later steps

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StepContext:
    """Everything a specialist receives for one step."""

    db: "Session"
    job: "Job"
    step: "JobStep"
    params: dict
    prior: dict[str, dict]  # skill key -> earlier step's result `data`
    tools: "ToolRunner"
    llm: Any = None  # an LLMProvider when a real AI model is configured and allowed; None = rules only

    @property
    def project_id(self) -> str:
        return self.job.project_id
