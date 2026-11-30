"""Store course snapshots, seat history, and the changes between snapshots."""
import threading
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.availability import SEAT_TTL, seat_details
from app.models import Course, Meeting, Section, SeatEvent, SeatSnapshot
from app.scraper.client import client_for
from app.scraper.parser import parse_section

BATCH = 40
FORCED_TTL = 20  # Live polling may ask often; UCR is queried at most this often per course.
_lock = threading.RLock()
_fetch_lock = threading.Lock()
_fetched: dict[tuple[str, str], float] = {}


def section_label(code, section):
    return f"{code} {section.scheduleTypeDescription} {section.sequenceNumber}"


def refresh_courses(db: Session, codes: list[str], term_code: str, force=False) -> list[SeatEvent]:
    """Bring `codes` up to date, skipping courses fetched recently enough."""
    with _fetch_lock:
        ttl, now = FORCED_TTL if force else SEAT_TTL, time.time()
        stored = dict(db.execute(
            select(Course.subjectCourse, func.min(func.coalesce(Section.availability_updated_at, 0)))
            .join(Section).where(Section.term_code == term_code, Course.subjectCourse.in_(codes))
            .group_by(Course.subjectCourse)).all())
        age = lambda code: now - max(_fetched.get((term_code, code), 0), stored.get(code, 0))
        stale = [code for code in codes if age(code) > ttl]
        return ingest_courses(db, stale, term_code) if stale else []


def ingest_courses(db: Session, codes: list[str], term_code: str) -> list[SeatEvent]:
    """Refresh `codes` in as few upstream requests as possible."""
    codes = sorted(set(codes))
    events = []
    for start in range(0, len(codes), BATCH):
        batch = codes[start:start + BATCH]
        client = client_for("live")
        rows = client.search_courses(batch, term_code)
        # A silently broken session looks like "no results"; never delete on one answer.
        returned = {r["subjectCourse"] for r in rows}
        vanished = [c for c in db.scalars(select(Course.subjectCourse).join(Section).distinct().where(
            Course.subjectCourse.in_(batch), Section.term_code == term_code)) if c not in returned]
        if vanished:
            client.reset()
            rows += client.search_courses(vanished, term_code)
        events += store(db, rows, batch, term_code)
        _fetched.update({(term_code, code): time.time() for code in batch})
    return events


def store(db: Session, rows: list[dict], complete_codes, term_code: str) -> list[SeatEvent]:
    """Save rows. `complete_codes` are courses whose missing sections were removed by UCR."""
    with _lock:
        db.expire_all()
        events = []
        courses = {c.subjectCourse: c for c in db.scalars(
            select(Course).where(Course.subjectCourse.in_({r["subjectCourse"] for r in rows} | set(complete_codes))))}
        existing = {s.crn: s for s in db.scalars(select(Section).join(Course).where(
            Section.term_code == term_code, Course.subjectCourse.in_(courses)))}
        seen = set()
        for row in rows:
            if row["courseReferenceNumber"] in seen:
                continue
            seen.add(row["courseReferenceNumber"])
            fresh = parse_section(row)
            course = courses.get(row["subjectCourse"])
            if not course:
                course = Course(subject=row["subject"], courseNumber=row["courseNumber"],
                                courseTitle=fresh.title or row["courseTitle"], subjectCourse=row["subjectCourse"])
                db.add(course)
                db.flush()
                courses[course.subjectCourse] = course
            course.courseTitle = fresh.title or course.courseTitle
            current = existing.get(fresh.crn)
            if current:
                before = describe(current)
                update_section(db, current, fresh, course.id)
                events += changes(course.subjectCourse, current, before, describe(current))
                changed = before["counts"] != describe(current)["counts"]
            else:
                fresh.course_id = course.id
                db.add(fresh)
                current, changed = fresh, True
            if changed:
                record(db, current)
        for crn, section in existing.items():
            if crn not in seen and section.course.subjectCourse in complete_codes:
                events.append(event(section.course.subjectCourse, section, "cancelled", "No longer listed by UCR"))
                for meeting in list(section.meetings):
                    db.delete(meeting)
                db.delete(section)
        db.add_all(events)
        db.commit()
        return events


def update_section(db, current, fresh, course_id):
    for column in Section.__table__.columns:
        if column.name not in {"id", "course_id"}:
            setattr(current, column.name, getattr(fresh, column.name))
    current.course_id = course_id
    if meeting_key(current) != meeting_key(fresh):
        for meeting in list(current.meetings):
            db.delete(meeting)
        meetings, fresh.meetings = list(fresh.meetings), []
        current.meetings = meetings


def meeting_key(section):
    return sorted(str([getattr(m, c.name) for c in Meeting.__table__.columns if c.name not in {"id", "section_id"}])
                  for m in section.meetings)


def describe(section):
    d = seat_details(section)
    # Status text expires after SEAT_TTL; compare the raw counts instead.
    return dict(open=d["usableSeats"], reserved=d["seatsAvailableReserved"], waiting=section.waitCount,
                wait_room=d["waitAvailableUnreserved"], instructor=section.instructor,
                meetings=meeting_key(section), known=section.availability_updated_at is not None,
                counts=(section.enrollment, section.maximumEnrollment, d["usableSeats"], section.waitCount))


def record(db, section):
    d = seat_details(section)
    db.add(SeatSnapshot(term_code=section.term_code, crn=section.crn, at=time.time(),
                        enrollment=section.enrollment, capacity=section.maximumEnrollment,
                        open_seats=d["usableSeats"], waiting=section.waitCount))


def event(code, section, kind, detail):
    return SeatEvent(term_code=section.term_code, crn=section.crn, course_code=code,
                     label=section_label(code, section), kind=kind, detail=detail, at=time.time())


def plural(number, noun):
    return f"{number} {noun}{'' if number == 1 else 's'}"


def changes(code, section, before, after) -> list[SeatEvent]:
    if not before["known"]:
        return []
    found = []
    add = lambda kind, detail: found.append(event(code, section, kind, detail))
    obtainable = lambda d: (d["open"] or 0) > 0 and not d["waiting"]
    if obtainable(after) and not obtainable(before):
        add("opened", f"{plural(after['open'], 'open seat')}")
    elif obtainable(before) and not obtainable(after):
        add("filled", f"Full, {after['waiting']} waiting" if after["waiting"] else "No open seats left")
    elif obtainable(after) and before["open"] > 5 >= after["open"]:
        add("almost_full", f"Only {plural(after['open'], 'open seat')} left")
    if not obtainable(after):
        if (after["wait_room"] or 0) > 0 and (before["wait_room"] or 0) <= 0:
            add("waitlist_opened", "Waitlist is accepting students")
        elif (before["wait_room"] or 0) > 0 and (after["wait_room"] or 0) <= 0:
            add("waitlist_full", "Waitlist is full")
        if (before["waiting"] or 0) > (after["waiting"] or 0) > 0:
            add("waitlist_moved", f"Waitlist moved: {before['waiting']} to {after['waiting']} waiting")
    if (after["reserved"] or 0) > 0 and before["reserved"] == 0:
        add("reserved_opened", f"{plural(after['reserved'], 'reserved seat')} opened")
    if before["instructor"] != after["instructor"]:
        add("instructor", f"Instructor is now {after['instructor'] or 'to be announced'}")
    if before["meetings"] != after["meetings"]:
        add("meeting", "Meeting time or room changed")
    return found
