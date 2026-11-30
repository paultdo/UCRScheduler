"""Seat history, change events, watches, and cached upstream lookups."""
from typing import Optional

from sqlalchemy import JSON, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class SeatSnapshot(Base):
    """One row per observed change, so history stays small while polling often."""
    __tablename__ = "seat_snapshots"
    __table_args__ = (Index("ix_snapshot_section", "term_code", "crn", "at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    term_code: Mapped[str] = mapped_column(String(10))
    crn: Mapped[str] = mapped_column(String(10))
    at: Mapped[float] = mapped_column()
    enrollment: Mapped[int] = mapped_column()
    capacity: Mapped[int] = mapped_column()
    open_seats: Mapped[Optional[int]] = mapped_column()
    waiting: Mapped[Optional[int]] = mapped_column()


class SeatEvent(Base):
    __tablename__ = "seat_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    term_code: Mapped[str] = mapped_column(String(10), index=True)
    crn: Mapped[str] = mapped_column(String(10))
    course_code: Mapped[str] = mapped_column(String(30))
    label: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(30))
    detail: Mapped[str] = mapped_column(String(300))
    at: Mapped[float] = mapped_column()


class Watch(Base):
    __tablename__ = "watches"
    __table_args__ = (UniqueConstraint("term_code", "crn"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    term_code: Mapped[str] = mapped_column(String(10))
    crn: Mapped[str] = mapped_column(String(10))
    course_code: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[float] = mapped_column()


class CatalogCourse(Base):
    """Course titles for search; UCR's own autocomplete only matches codes."""
    __tablename__ = "catalog_courses"
    __table_args__ = (UniqueConstraint("term_code", "code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    term_code: Mapped[str] = mapped_column(String(10))
    code: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(500))
    subject_name: Mapped[Optional[str]] = mapped_column(String(200))
    units: Mapped[Optional[float]] = mapped_column()
    primary_sections: Mapped[int] = mapped_column()
    seats: Mapped[int] = mapped_column()


class CacheEntry(Base):
    __tablename__ = "cache_entries"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
    fetched_at: Mapped[float] = mapped_column()
