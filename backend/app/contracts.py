"""The shared result format ("envelope") every MCP tool returns.

Why one shape for everything: another agent (Amber) can handle any of our
answers the same way - read `result`, check `evidence`, look at `confidence`,
and stop to ask a person whenever `needs_human` is true. Agents can chain
tools without special-casing each one.

Phase 3 makes evidence stricter (page + quote, checked against the source).
Phase 5 replaces the provisional confidence with one computed from evidence.
"""
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvidenceRef(BaseModel):
    """Where a claim comes from. `page`/`row`/`quote` are filled in from Phase 3 onwards."""
    model_config = ConfigDict(extra="allow")  # keep any extra detail a specialist recorded

    type: str = Field(description="What kind of source: document, submittal, purchase_order, email, ...")
    id: str = Field("", description="Record or document id (empty for sources without one)")
    label: str = Field(description="Human-readable description of the source")
    source: str | None = Field(None, description="File or system it came from")
    page: int | None = Field(None, description="Page number inside a document, when known")
    row: str | None = Field(None, description="Row or cell inside a spreadsheet, when known")
    quote: str | None = Field(None, description="The exact text that supports the claim, when known")


class AgentEnvelope(BaseModel):
    ok: bool = Field(description="False only when the request itself could not be done")
    message: str = Field(description="One plain-English sentence saying what happened or what is needed")
    result: dict[str, Any] = Field(default_factory=dict, description="The tool-specific answer")
    evidence: list[EvidenceRef] = Field(default_factory=list, description="Sources supporting the result")
    confidence: float | None = Field(None, ge=0, le=1,
                                     description="0-1 for answers; null for actions (e.g. submitting a job)")
    needs_human: bool = Field(False, description="True = a person must decide or answer before work continues")
    job_id: str | None = Field(None, description="The job this is about, if any")
    trace_id: str = Field(description="Id for this call, to find it in Amber Computer's activity log")
