from datetime import date

from pydantic import BaseModel, Field, field_validator


class JobCreate(BaseModel):
    instruction: str = Field(min_length=10, max_length=4000)
    project_id: str
    deadline: date | None = None
    attachment_ids: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("instruction")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 10:
            raise ValueError("Please describe the job in at least a few words.")
        return v
