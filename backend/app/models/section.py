# crn (unique), sequenceNumber, scheduleTypeDescription, link_type, link_group, maximumEnrollment, enrollment, seatsAvailable, instructor fields, FK to Course
from typing import List
from typing import Optional
from sqlalchemy import ForeignKey
from sqlalchemy import String, UniqueConstraint, JSON
from sqlalchemy.orm import Mapped
from sqlalchemy.orm import mapped_column
from sqlalchemy.orm import relationship

from app.database import Base

class Section(Base):
    __tablename__ = "sections"
    __table_args__ = (UniqueConstraint("term_code", "crn"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    crn: Mapped[str] = mapped_column(String(10))
    sequenceNumber: Mapped[str] = mapped_column(String(10))
    scheduleTypeDescription: Mapped[str] = mapped_column(String(500))
    link_type: Mapped[Optional[str]] = mapped_column(String(50))
    link_group: Mapped[Optional[str]] = mapped_column(String(50))
    maximumEnrollment: Mapped[int] = mapped_column()
    enrollment: Mapped[int] = mapped_column()
    seatsAvailable: Mapped[int] = mapped_column()
    waitCapacity: Mapped[Optional[int]] = mapped_column()
    waitCount: Mapped[Optional[int]] = mapped_column()
    waitAvailable: Mapped[Optional[int]] = mapped_column()
    reservedSeatSummary: Mapped[Optional[dict]] = mapped_column(JSON)
    availability_updated_at: Mapped[Optional[float]] = mapped_column()
    instructor: Mapped[Optional[str]] = mapped_column(String(200))
    instructors: Mapped[Optional[list]] = mapped_column(JSON)
    title: Mapped[Optional[str]] = mapped_column(String(500))
    units_low: Mapped[Optional[float]] = mapped_column()
    units_high: Mapped[Optional[float]] = mapped_column()
    online: Mapped[Optional[bool]] = mapped_column()
    term_code: Mapped[str] = mapped_column(String(10))

    course: Mapped["Course"] = relationship(back_populates="sections")
    meetings: Mapped[List["Meeting"]] = relationship(back_populates="section")
