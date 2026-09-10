from app.schemas.schedule import ScheduleRequestSchema, ScheduleResponseSchema
from app.schemas.section import SectionSchema
from app.database import get_db
from app.ingestion.utils import split_subject_course
from app.ingestion.ingest import ingest_subject
from app.scheduler.solver import find_schedules
from app.scheduler.ranker import rank_schedules
from app.scheduler.bundles import build_bundles
from app.models.course import Course

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select
import requests

router = APIRouter()

def convert_section(section):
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
            
        course_bundles = build_bundles(courseObj, request.term_code)
        if not course_bundles:
            raise HTTPException(status_code=404, detail=f"No sections found for {course} in term {request.term_code}.")
        bundles.append(course_bundles)

    schedules = []
    find_schedules(bundles, 0, [], schedules)
    ranked_schedules = rank_schedules(schedules=schedules, primary=request.primary, secondary=request.secondary)
    ranked_schedules = ranked_schedules[:request.limit]

    converted_schedules = [
        [
            [convert_section(section) for section in bundle] for bundle in schedule
        ] for schedule in ranked_schedules
    ]

    response = ScheduleResponseSchema(schedules=converted_schedules)

    return response


        



        