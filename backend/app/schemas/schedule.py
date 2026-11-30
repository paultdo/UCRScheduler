from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.ingestion.utils import normalize_course_code

Term = Annotated[str, Field(pattern=r"^\d{6}$")]
Crn = Annotated[str, Field(pattern=r"^\d{4,6}$")]
Minute = Annotated[int, Field(ge=0, le=1440)]
Weight = Annotated[float, Field(ge=0, le=3)]
MAX_COURSES = 12


def normalize_codes(values: list[str]) -> list[str]:
    return list(dict.fromkeys(normalize_course_code(v) for v in values))


class BusyBlock(BaseModel):
    day: int = Field(ge=0, le=6)
    start: Minute
    end: Minute

    @model_validator(mode="after")
    def ordered(self):
        if self.end <= self.start:
            raise ValueError("A busy block must end after it starts")
        return self


class CourseChoice(BaseModel):
    code: str
    required: bool = True
    reserved_ok: bool = False
    locked: list[Crn] = Field(default_factory=list, max_length=40)
    enrolled: list[Crn] = Field(default_factory=list, max_length=10)
    banned: list[Crn] = Field(default_factory=list, max_length=200)

    _normalize = field_validator("code")(normalize_course_code)


class Preferences(BaseModel):
    seats: Literal["open", "waitlist", "any"] = "open"
    earliest: Minute | None = None
    latest: Minute | None = None
    days_off: list[Annotated[int, Field(ge=0, le=6)]] = Field(default_factory=list, max_length=7)
    blocks: list[BusyBlock] = Field(default_factory=list, max_length=60)
    min_break: int = Field(default=0, ge=0, le=60)
    lunch: bool = False
    delivery: Literal["any", "in_person", "online"] = "any"
    avoid_final_conflicts: bool = True
    optional_count: int | None = Field(default=None, ge=0, le=MAX_COURSES)
    min_units: float | None = Field(default=None, ge=0, le=40)
    max_units: float | None = Field(default=None, ge=0, le=40)


class Weights(BaseModel):
    late_start: Weight = 1
    early_end: Weight = 1
    few_gaps: Weight = 1
    few_days: Weight = 1
    professors: Weight = 1
    seats: Weight = 1
    finals: Weight = 0.5


class ScheduleRequest(BaseModel):
    term: Term
    courses: list[CourseChoice] = Field(min_length=1, max_length=MAX_COURSES)
    preferences: Preferences = Field(default_factory=Preferences)
    weights: Weights = Field(default_factory=Weights)
    limit: int = Field(default=60, ge=1, le=200)
    use_rmp: bool = True
    professor_ratings: dict[
        Annotated[str, Field(min_length=1, max_length=200)],
        Annotated[float, Field(ge=1, le=5, allow_inf_nan=False)],
    ] = Field(default_factory=dict, max_length=300)

    @field_validator("courses")
    @classmethod
    def unique(cls, courses):
        if len({c.code for c in courses}) != len(courses):
            raise ValueError("Each course can be listed once")
        return courses


class CoursesRequest(BaseModel):
    term: Term
    codes: list[str] = Field(min_length=1, max_length=MAX_COURSES)
    refresh: bool = False
    use_rmp: bool = True

    _normalize = field_validator("codes")(normalize_codes)


class ExploreRequest(BaseModel):
    term: Term
    query: str = Field(default="", max_length=80)
    subject: str | None = Field(default=None, pattern=r"^[A-Z&]{2,6}$")
    attribute: str | None = Field(default=None, pattern=r"^[A-Z0-9]{2,6}$")
    level: Literal["any", "lower", "upper", "graduate"] = "any"
    open_only: bool = True
    keep: list[Crn] = Field(default_factory=list, max_length=60)
    preferences: Preferences = Field(default_factory=Preferences)


class WatchRequest(BaseModel):
    term: Term
    crns: list[Crn] = Field(min_length=1, max_length=60)


class SettingsRequest(BaseModel):
    desktop_notifications: bool | None = None
    interval: int | None = Field(default=None, ge=30, le=600)
