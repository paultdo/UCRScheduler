from pydantic import BaseModel, Field
from app.schemas.section import SectionSchema
from typing import Annotated, Literal

class ScheduleRequestSchema(BaseModel):
    courses: list[str] = Field(min_length=1, max_length=8)
    term_code: str = Field(pattern=r"^\d{6}$")
    primary: Literal["earliest_end_time", "latest_start_time", "highest_professor_rating"]
    secondary: list[Literal["fewest_gaps", "fewest_days", "highest_professor_rating"]] = Field(default_factory=list)
    limit: int = Field(default=20, ge=1, le=100)
    open_only: bool = True
    include_waitlist: bool = False
    refresh_data: bool = False
    use_rmp: bool = True
    professor_ratings: dict[Annotated[str, Field(min_length=1, max_length=200)], Annotated[float, Field(ge=1, le=5, allow_inf_nan=False)]] = Field(default_factory=dict, max_length=200)

class ScheduleResponseSchema(BaseModel):
    schedules: list[list[list[SectionSchema]]]
    instructors: list[str] = Field(default_factory=list)
    professor_details: dict[str, dict] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
