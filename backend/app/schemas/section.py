from pydantic import BaseModel, ConfigDict
from app.schemas.meeting import MeetingSchema

class SectionSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    course_id: int
    crn: str
    sequenceNumber: str
    scheduleTypeDescription: str
    link_type: str | None
    link_group: str | None
    maximumEnrollment: int
    enrollment: int
    seatsAvailable: int
    waitCapacity: int | None = None
    waitCount: int | None = None
    waitAvailable: int | None = None
    reservedSeatSummary: dict | None = None
    seatsAvailableUnreserved: int | None = None
    seatsAvailableReserved: int | None = None
    maximumEnrollmentUnreserved: int | None = None
    maximumEnrollmentReserved: int | None = None
    waitAvailableUnreserved: int | None = None
    availability_status: str = "unknown"
    availability_stale: bool = True
    availability_updated_at: float | None = None
    instructor: str | None
    professor_rating: float | None = None
    professor_rating_source: str | None = None
    professor_details: dict | None = None
    term_code: str
    course_code: str
    meetings: list[MeetingSchema]
    
