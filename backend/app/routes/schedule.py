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

router = APIRouter()

def convert_section(section, ratings=None):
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
        "instructor": section.instructor,
        "professor_rating": (ratings or {}).get(normalize_instructor(section.instructor or "")),
        "term_code": section.term_code,
        "course_code": section.course.subjectCourse,
        "meetings": section.meetings,
    }
    return SectionSchema.model_validate(section_dict)

@router.post("/schedule", response_model=ScheduleResponseSchema)
def create_schedule(request: ScheduleRequestSchema, db: Session = Depends(get_db)):
    bundles = []
    for course in request.courses:
        course = course.strip().upper()
        courseObj = db.execute(select(Course).where(Course.subjectCourse == course)).scalar_one_or_none()
        if not courseObj or not any(s.term_code == request.term_code for s in courseObj.sections):
            try:
                subject, code = split_subject_course(course)
                ingest_subject(db, subject=subject, term_code=request.term_code)
            except (requests.RequestException, RuntimeError, KeyError) as exc:
                db.rollback()
                raise HTTPException(status_code=503, detail="UCR course data is temporarily unavailable. Try again when connected; previously fetched courses remain available locally.") from exc
            except ValueError:
                raise HTTPException(status_code=404, detail=f"Invalid course code: {course}")
        db.expire_all()
        courseObj = db.execute(select(Course).where(Course.subjectCourse == course)).scalar_one_or_none()
        if not courseObj:
            raise HTTPException(status_code=404, detail="Course not found!")
            
        course_bundles = build_bundles(courseObj, request.term_code, open_only=request.open_only)
        if not course_bundles:
            if request.open_only:
                raise HTTPException(status_code=404, detail=f"No complete schedule options with open seats for {course} in term {request.term_code}. A required lecture, lab, or discussion may be full. Try including full sections.")
            raise HTTPException(status_code=404, detail=f"No sections found for {course} in term {request.term_code}.")
        bundles.append(course_bundles)

    schedules = []
    find_schedules(bundles, 0, [], schedules)
    ranked_schedules = rank_schedules(schedules=schedules, primary=request.primary, secondary=request.secondary, professor_ratings=request.professor_ratings)
    ranked_schedules = ranked_schedules[:request.limit]

    ratings = {normalize_instructor(name): score for name, score in request.professor_ratings.items()}
    converted_schedules = [
        [
            [convert_section(section, ratings) for section in bundle] for bundle in schedule
        ] for schedule in ranked_schedules
    ]

    instructors = sorted({section.instructor for options in bundles for bundle in options
                          for section in bundle if section.instructor})
    response = ScheduleResponseSchema(schedules=converted_schedules, instructors=instructors)

    return response
