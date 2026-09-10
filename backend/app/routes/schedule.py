from app.schemas.schedule import ScheduleRequestSchema, ScheduleResponseSchema
from app.schemas.section import SectionSchema
from app.database import get_db
from app.ingestion.utils import split_subject_course
from app.ingestion.ingest import ingest_subject
from app.scheduler.solver import find_schedules
from app.scheduler.ranker import rank_schedules, normalize_instructor
from app.scheduler.bundles import build_bundles
from app.models.course import Course

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select
import requests
from app.availability import seat_details
from app.professors import get_professor_ratings

router = APIRouter()

def convert_section(section, ratings=None, details=None, manual=None):
    section_dict = {
        "id": section.id,
        "course_id": section.course_id,
        "crn": section.crn,
        "sequenceNumber": section.sequenceNumber,
        "scheduleTypeDescription": section.scheduleTypeDescription,
        "link_type": section.link_type,
        "link_group": section.link_group,
        "maximumEnrollment": section.maximumEnrollment,
        "enrollment": section.enrollment,
        "seatsAvailable": section.seatsAvailable,
        "waitCapacity": section.waitCapacity,
        "waitCount": section.waitCount,
        "waitAvailable": section.waitAvailable,
        "reservedSeatSummary": section.reservedSeatSummary,
        "availability_updated_at": section.availability_updated_at,
        **seat_details(section),
        "instructor": section.instructor,
        "professor_rating": (ratings or {}).get(normalize_instructor(section.instructor or "")),
        "professor_rating_source": ("manual" if normalize_instructor(section.instructor or "") in (manual or {})
                                   else "rmp" if (details or {}).get(section.instructor, {}).get("score") is not None else None),
        "professor_details": (details or {}).get(section.instructor),
        "term_code": section.term_code,
        "course_code": section.course.subjectCourse,
        "meetings": section.meetings,
    }
    return SectionSchema.model_validate(section_dict)

@router.post("/schedule", response_model=ScheduleResponseSchema)
def create_schedule(request: ScheduleRequestSchema, db: Session = Depends(get_db)):
    bundles = []
    warnings = []
    refreshed_subjects = set()
    for course in request.courses:
        course = course.strip().upper()
        courseObj = db.execute(select(Course).where(Course.subjectCourse == course)).scalar_one_or_none()
        sections = [s for s in courseObj.sections if s.term_code == request.term_code] if courseObj else []
        try:
            subject, code = split_subject_course(course)
        except ValueError:
            raise HTTPException(status_code=404, detail=f"Invalid course code: {course}")
        if subject not in refreshed_subjects and (request.refresh_data or not sections or
                any(seat_details(s)["availability_stale"] for s in sections)):
            try:
                ingest_subject(db, subject=subject, term_code=request.term_code)
                refreshed_subjects.add(subject)
            except (requests.RequestException, RuntimeError, KeyError, ValueError, TypeError) as exc:
                db.rollback()
                if not sections or request.open_only:
                    raise HTTPException(status_code=503, detail="UCR course data is temporarily unavailable. Open-seat filtering requires current data. Try again or include all sections to view previously fetched courses.") from exc
                warnings.append("UCR could not refresh seat counts. Showing cached sections; availability is unverified.")
                refreshed_subjects.add(subject)
        db.expire_all()
        courseObj = db.execute(select(Course).where(Course.subjectCourse == course)).scalar_one_or_none()
        if not courseObj:
            raise HTTPException(status_code=404, detail="Course not found!")
            
        course_bundles = build_bundles(courseObj, request.term_code, open_only=request.open_only, include_waitlist=request.include_waitlist)
        if not course_bundles:
            if request.open_only:
                raise HTTPException(status_code=404, detail=f"No complete schedule options with unreserved seats{' or waitlist space' if request.include_waitlist else ''} for {course} in term {request.term_code}. Try including waitlists or all sections to inspect reserved/full options.")
            raise HTTPException(status_code=404, detail=f"No sections found for {course} in term {request.term_code}.")
        bundles.append(course_bundles)

    schedules = []
    find_schedules(bundles, 0, [], schedules)
    instructors = sorted({section.instructor for options in bundles for bundle in options
                          for section in bundle if section.instructor})
    details = get_professor_ratings(db, instructors) if request.use_rmp else {}
    ratings = {normalize_instructor(name): info["score"] for name, info in details.items() if info.get("score") is not None}
    manual = {normalize_instructor(name): score for name, score in request.professor_ratings.items()}
    ratings.update(manual)
    if any(info["status"] in {"unavailable", "stale", "deferred"} for info in details.values()):
        warnings.append("Some Rate My Professors ratings could not be refreshed. Cached ratings are labeled; missing ratings remain unknown.")
    ranked_schedules = rank_schedules(schedules=schedules, primary=request.primary, secondary=request.secondary, professor_ratings=ratings)
    ranked_schedules = ranked_schedules[:request.limit]

    converted_schedules = [
        [
            [convert_section(section, ratings, details, manual) for section in bundle] for bundle in schedule
        ] for schedule in ranked_schedules
    ]

    response = ScheduleResponseSchema(schedules=converted_schedules, instructors=instructors, professor_details=details, warnings=warnings)

    return response
