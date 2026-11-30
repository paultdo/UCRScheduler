from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.professors import get_professor_ratings, is_person
from app.routes.common import load_courses, require_offered
from app.routes.courses import rating_warnings
from app.schemas.schedule import ScheduleRequest
from app.scheduler.planner import Problem, rating_table, schedule_json
from app.serialize import build_context, section_json

router = APIRouter()


@router.post("/schedule")
def create_schedule(request: ScheduleRequest, db: Session = Depends(get_db)):
    codes = [c.code for c in request.courses]
    found, warnings, offline = load_courses(db, codes, request.term)
    require_offered(found, request.term, offline)
    groups = {code: sections for code, (_, sections) in found.items()}
    every = {s.crn: (code, s) for code, sections in groups.items() for s in sections}
    for choice in request.courses:
        gone = [crn for crn in [*choice.locked, *choice.enrolled] if every.get(crn, (None,))[0] != choice.code]
        if gone:
            warnings.append(f"{choice.code}: pinned CRN {', '.join(gone)} is no longer offered.")
    names = sorted({s.instructor for _, s in every.values() if s.instructor and is_person(s.instructor)})
    details = get_professor_ratings(db, names) if request.use_rmp else {}
    warnings += rating_warnings(details)
    context = build_context(db, request.term, list(every), details, request.professor_ratings)
    problem = Problem(request.courses, groups, context.matrix, rating_table(details, request.professor_ratings))
    results, complete, total = problem.solve(request.preferences, request.weights, request.limit)
    schedules = [schedule_json(value, options, problem.choices, request.weights) for value, options in results]
    used = {crn for s in schedules for o in s["options"] for group in [o["crns"], *o["alternates"]] for crn in group}
    return {"schedules": schedules,
            "sections": {crn: section_json(every[crn][1], every[crn][0], context) for crn in sorted(used)},
            "total": total, "complete": complete, "warnings": warnings,
            "diagnosis": None if schedules else problem.diagnose(request.preferences)}
