"""JSON views of stored sections and courses."""
import time
from dataclasses import dataclass, field

from sqlalchemy import select

from app.availability import seat_details
from app.finals import final_for
from app.models import SeatSnapshot, Watch
from app.professors import normalize_instructor
from app.scheduler.bundles import all_bundles
from app.scraper.parser import DAYS
from app.terms import get_matrix

TREND_WINDOW = 72 * 3600


@dataclass
class Context:
    """Everything about a term that sections are shown with."""
    matrix: dict | None = None
    details: dict = field(default_factory=dict)   # professor lookups by raw name
    manual: dict = field(default_factory=dict)    # normalized name -> score
    watched: set = field(default_factory=set)
    trends: dict = field(default_factory=dict)


def build_context(db, term, crns, details=None, manual=None):
    return Context(matrix=get_matrix(db), details=details or {},
                   manual={normalize_instructor(n): s for n, s in (manual or {}).items()},
                   watched=set(db.scalars(select(Watch.crn).where(Watch.term_code == term))),
                   trends=seat_trends(db, term, crns))


def seat_trends(db, term, crns):
    """Change in open seats over the last three days of observations."""
    now, first, last = time.time(), {}, {}
    rows = db.execute(select(SeatSnapshot.crn, SeatSnapshot.at, SeatSnapshot.open_seats).where(
        SeatSnapshot.term_code == term, SeatSnapshot.crn.in_(crns), SeatSnapshot.at > now - TREND_WINDOW,
        SeatSnapshot.open_seats.is_not(None)).order_by(SeatSnapshot.at)).all()
    for crn, at, seats in rows:
        first.setdefault(crn, (at, seats))
        last[crn] = seats
    return {crn: {"delta": last[crn] - seats, "hours": round((now - at) / 3600, 1)}
            for crn, (at, seats) in first.items() if last[crn] != seats}


def clock(value):
    return value.hour * 60 + value.minute if value else None


def meeting_json(m):
    return {"days": [i for i, d in enumerate(DAYS) if getattr(m, d)],
            "start": clock(m.begin_time), "end": clock(m.end_time),
            "building": m.building, "building_name": m.building_name, "room": m.room,
            "start_date": m.start_date.isoformat() if m.start_date else None,
            "end_date": m.end_date.isoformat() if m.end_date else None}


def rating_json(section, ctx):
    if not section.instructor:
        return None
    info = ctx.details.get(section.instructor, {})
    manual = ctx.manual.get(normalize_instructor(section.instructor))
    if not info and manual is None:
        return None
    score = manual if manual is not None else info.get("score")
    return {"score": score, "source": "manual" if manual is not None else "rmp" if score is not None else None,
            **{k: info.get(k) for k in ("num_ratings", "difficulty", "would_take_again", "url", "search_url", "status")}}


def section_json(section, code, ctx):
    general, reserved = seat_details(section), seat_details(section, reserved_ok=True)
    return {
        "crn": section.crn, "code": code, "section": section.sequenceNumber,
        "type": section.scheduleTypeDescription, "link_group": section.link_group,
        "capacity": section.maximumEnrollment, "enrolled": section.enrollment,
        "usable": general["usableSeats"], "reserved_open": general["seatsAvailableReserved"],
        "reserved_capacity": general["maximumEnrollmentReserved"],
        "waiting": section.waitCount, "wait_capacity": section.waitCapacity,
        "wait_room": general["waitAvailableUnreserved"], "wait_queue": general["waitQueue"],
        "status": general["availability_status"], "status_reserved": reserved["availability_status"],
        "usable_reserved": reserved["usableSeats"],
        "stale": general["availability_stale"], "updated_at": section.availability_updated_at,
        "instructors": section.instructors or ([section.instructor] if section.instructor else []),
        "rating": rating_json(section, ctx), "online": bool(section.online),
        "units": [section.units_low, section.units_high], "title": section.title or section.course.courseTitle,
        "meetings": [meeting_json(m) for m in section.meetings],
        "final": final_for(section, code, ctx.matrix), "trend": ctx.trends.get(section.crn),
        "watched": section.crn in ctx.watched,
    }


def units_of(sections):
    """UCR repeats a course's units on each linked section, so take the largest."""
    return [max((s.units_low for s in sections if s.units_low is not None), default=None),
            max((s.units_high for s in sections if s.units_high is not None), default=None)]


def course_json(code, course, sections, ctx):
    sections = sorted(sections, key=lambda s: s.sequenceNumber)
    titles = [s.title for s in sections if s.title]
    return {"code": code, "title": titles[0] if titles else course.courseTitle if course else None,
            "units": units_of(sections), "sections": [section_json(s, code, ctx) for s in sections],
            "bundles": [[s.crn for s in b] for b in all_bundles(sections)],
            "missing": not sections,
            "updated_at": min((s.availability_updated_at or 0 for s in sections), default=None)}
