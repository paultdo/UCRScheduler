from pydantic import BaseModel, Field
from app.schemas.section import SectionSchema
from typing import Literal

class ScheduleRequestSchema(BaseModel):
    courses: list[str] = Field(min_length=1, max_length=8)
    term_code: str = Field(pattern=r"^\d{6}$")
    primary: Literal["earliest_end_time", "latest_start_time"]
    secondary: list[Literal["fewest_gaps", "fewest_days"]] = Field(default_factory=list)
    limit: int = Field(default=20, ge=1, le=100)

class ScheduleResponseSchema(BaseModel):
    schedules: list[list[list[SectionSchema]]]
