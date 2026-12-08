"""Contracts for the remote specialists.

A contract = a name, a VERSION, the input shape and the output shape. Both sides check it:
  * the caller (Amber's conductor) sends `{"version": "1.0", "input": {...}}`
  * the service refuses a version it does not speak, and validates the input and its own output
So a change on one side can never silently break the other (T4-06).

Two specialists share ONE contract ("lead_time_estimate"), on purpose: when two independent methods
answer the same question in the same shape, the conductor can compare them directly.
"""
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class LeadTimeIn(BaseModel):
    """What a lead-time estimator needs to know about one bid."""
    model_config = ConfigDict(extra="forbid")

    vendor: str = Field(description="Supplier name")
    reference: str = Field(description="Quotation reference, e.g. VQ-2291")
    order_date: date = Field(description="The day the purchase order would be placed")
    lead_time_weeks: float = Field(gt=0, le=520, description="Lead time the supplier quoted, in weeks")
    lead_time_quote: str = Field("", max_length=500, description="The bid's own words about the lead time")
    vendor_slip_days: list[int] = Field(default_factory=list, max_length=200,
                                        description="How many days this supplier's past deliveries slipped")
    approval_days: int = Field(0, ge=0, le=365, description="Days assumed for drawing approval, if the lead time "
                                                            "only starts after approval")


class LeadTimeOut(BaseModel):
    """An estimate is a RANGE, never one confident date."""
    model_config = ConfigDict(extra="forbid")

    earliest: date
    likely: date
    latest: date
    method: str = Field(description="How the estimate was made, in one sentence")
    basis: list[str] = Field(default_factory=list, description="Each assumption the estimate rests on")


@dataclass(frozen=True)
class RemoteContract:
    name: str          # the specialist's key, e.g. "leadtime_quick"
    contract: str      # the shared contract name, e.g. "lead_time_estimate"
    version: str
    title: str         # shown to people
    purpose: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]

    @property
    def label(self) -> str:
        return f"{self.contract}@{self.version}"

    def describe(self) -> dict:
        return {"name": self.name, "contract": self.contract, "version": self.version, "title": self.title,
                "purpose": self.purpose, "input_schema": self.input_model.model_json_schema(),
                "output_schema": self.output_model.model_json_schema()}


REMOTE_CONTRACTS: dict[str, RemoteContract] = {c.name: c for c in [
    RemoteContract("leadtime_quick", "lead_time_estimate", "1.0", "Lead-Time Estimator",
                   "Fast delivery-date estimate from the quoted lead time. Deliberately simple and sometimes "
                   "wrong: it counts from the order date and ignores conditions in the bid and the supplier's "
                   "track record.", LeadTimeIn, LeadTimeOut),
    RemoteContract("leadtime_history", "lead_time_estimate", "1.0", "Delivery History Analyst",
                   "Independent delivery-date estimate: reads when the lead time starts (e.g. after drawing "
                   "approval) and adds how late this supplier's past deliveries were.", LeadTimeIn, LeadTimeOut),
]}
