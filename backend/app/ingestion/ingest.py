from app.scraper.client import BannerClient
from app.scraper.parser import parse_section
from app.database import get_db
from app.models.section import Section
from app.models.course import Course
from sqlalchemy import select
from sqlalchemy.orm import Session

def ingest_subject(db: Session, subject: str, term_code: str):
    client = BannerClient()
    client.start_session()
    client.select_term(term_code)
    response = client.search_subject(subject, term_code)

    for section in response:
        stmt = db.execute(select(Section).where(Section.crn == section["courseReferenceNumber"], Section.term_code == term_code)).scalar_one_or_none()
        course = db.execute(select(Course).where(Course.subjectCourse == section["subjectCourse"])).scalar_one_or_none()
        if not course:
            course_data = {
                "subject": section["subject"],
                "courseNumber": section["courseNumber"],
                "courseTitle": section["courseTitle"],
                "subjectCourse": section["subjectCourse"]
            }
            course = Course(**course_data)
            db.add(course)
            db.flush()
        parsed_section = parse_section(section)
        parsed_section.course_id = course.id
        if stmt:
            for column in Section.__table__.columns:
                if column.name != "id":
                    setattr(stmt, column.name, getattr(parsed_section, column.name))
            for meeting in list(stmt.meetings):
                db.delete(meeting)
            meetings = list(parsed_section.meetings)
            parsed_section.meetings = []
            stmt.meetings = meetings
        else:
            db.add(parsed_section)
        db.flush()

    # A refreshed subject is a complete snapshot, including removed sections.
    crns = {section["courseReferenceNumber"] for section in response}
    old_sections = db.scalars(select(Section).join(Course).where(
        Course.subject == subject, Section.term_code == term_code)).all()
    for section in old_sections:
        if section.crn not in crns:
            for meeting in list(section.meetings):
                db.delete(meeting)
            db.delete(section)

    db.commit()
