"""Pydantic schemas = the shape of JSON the API sends back and accepts.

They are separate from database models so we control exactly what leaves the
server (e.g. we never send internal file paths).
"""
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectOut(ORM):
    id: str
    name: str
    code: str
    description: str
    location: str
    status: str
    start_date: date | None
    target_completion_date: date | None
    is_demo: bool


class ProjectCounts(BaseModel):
    documents: int
    vendors: int
    submittals: int
    purchase_orders: int
    deliveries: int
    schedule_activities: int
    jobs: int = 0


class ProjectDetailOut(ProjectOut):
    counts: ProjectCounts
    created_at: datetime


ProjectStatus = Literal["planning", "active", "on_hold", "completed"]


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=20)
    description: str = Field(default="", max_length=2000)
    location: str = Field(default="", max_length=200)
    status: ProjectStatus = "planning"
    start_date: date | None = None
    target_completion_date: date | None = None

    @field_validator("code")
    @classmethod
    def code_format(cls, v: str) -> str:
        v = v.strip().upper()
        if not v.replace("-", "").isalnum():
            raise ValueError("Code may only contain letters, numbers and dashes")
        return v

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.start_date and self.target_completion_date and self.target_completion_date < self.start_date:
            raise ValueError("Target completion must be after the start date")
        return self


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    status: ProjectStatus | None = None
    start_date: date | None = None
    target_completion_date: date | None = None
