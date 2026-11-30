"""Course data: terms, search, seats, history, and details."""
import re
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import catalog
from app.cache import cached
from app.database import get_db
from app.explore import NothingToSearch, explore
from app.ingestion.utils import normalize_course_code
from app.models import Course, Section, SeatSnapshot
from app.professors import get_professor_ratings
from app.routes.common import OFFLINE, UPSTREAM_ERRORS, load_courses
from app.schemas.schedule import CoursesRequest, ExploreRequest
from app.scraper.client import client_for
from app.serialize import build_context, course_json
from app.terms import get_terms, term_label

router = APIRouter()
TERM = Query(pattern=r"^\d{6}$")
RATING_WARNING = "Some Rate My Professors ratings are still loading or unavailable."


def course_code(code: str = Query(max_length=20)):
    try:
        return normalize_course_code(code)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def rating_warnings(details):
    return [RATING_WARNING] if any(d["status"] in {"unavailable", "stale", "deferred"} for d in details.values()) else []


@router.get("/terms")
def terms(db: Session = Depends(get_db)):
    return get_terms(db)


@router.get("/search")
def search(term: str = TERM, q: str = Query(max_length=80), db: Session = Depends(get_db)):
    state = catalog.ensure(db, term)
    if not q.strip():
        return {"results": [], "catalog": state}
    results = catalog.search(db, term, q)
    if not results and state != "ready":
        compact = re.sub(r"[^A-Z0-9]", "", q.upper())
        try:
            rows = client_for("lookup").lookup("get_subjectcoursecombo", term, compact, limit=12)
        except UPSTREAM_ERRORS:
            rows = []
        saved = dict(db.execute(select(Course.subjectCourse, Course.courseTitle).where(
            Course.subjectCourse.in_([r["code"] for r in rows]))).all())
        results = [{"code": r["code"], "title": saved.get(r["code"]) or
                    r["description"].removeprefix(r["code"]).strip(), "units": None, "seats": None} for r in rows]
    return {"results": results, "catalog": state}


@router.get("/options")
def options(term: str = TERM, db: Session = Depends(get_db)):
    def fetch():
        client = client_for("lookup")
        return {"subjects": client.lookup("get_subject", term), "attributes": client.lookup("get_attribute", term)}
    try:
        return cached(db, f"options:{term}", 24 * 3600, fetch)[0]
    except UPSTREAM_ERRORS as exc:
        raise HTTPException(503, OFFLINE) from exc


@router.post("/courses")
def courses(request: CoursesRequest, db: Session = Depends(get_db)):
    found, warnings, _ = load_courses(db, request.codes, request.term, request.refresh)
    sections = [s for _, group in found.values() for s in group]
    details = {}
    if request.use_rmp:
        details = get_professor_ratings(db, sorted({s.instructor for s in sections if s.instructor}), budget=6)
        warnings += rating_warnings(details)
    context = build_context(db, request.term, [s.crn for s in sections], details)
    return {"courses": [course_json(code, course, group, context) for code, (course, group) in found.items()],
            "warnings": warnings, "fetched_at": time.time()}


@router.post("/explore")
def explore_courses(request: ExploreRequest, db: Session = Depends(get_db)):
    try:
        return explore(db, request, lambda crns: build_context(db, request.term, crns))
    except NothingToSearch as exc:
        raise HTTPException(422, str(exc)) from exc
    except UPSTREAM_ERRORS as exc:
        db.rollback()
        raise HTTPException(503, OFFLINE) from exc


@router.get("/history")
def history(term: str = TERM, code: str = Depends(course_code), db: Session = Depends(get_db)):
    crns = db.scalars(select(Section.crn).join(Course).where(
        Course.subjectCourse == code, Section.term_code == term)).all()
    series = {crn: [] for crn in crns}
    for s in db.scalars(select(SeatSnapshot).where(
            SeatSnapshot.term_code == term, SeatSnapshot.crn.in_(crns)).order_by(SeatSnapshot.at)):
        series[s.crn].append([s.at, s.enrollment, s.capacity, s.open_seats, s.waiting])
    return {"series": series}


def past_terms(terms, term, count=6):
    """Recent earlier terms; summer only informs summer."""
    summer = term.endswith("30")
    codes = sorted((t["code"] for t in terms if t["code"] < term), reverse=True)
    return [c for c in codes if c.endswith("30") == summer][:count]


def summarize_past(term, rows):
    primary = [r for r in rows if (r["linkIdentifier"] or "").startswith("L")
               or "lecture" in r["scheduleTypeDescription"].casefold()] or rows
    names = dict.fromkeys(f["displayName"] for r in primary for f in r["faculty"] if f.get("primaryIndicator"))
    return {"term": term, "label": term_label(term), "enrolled": sum(r["enrollment"] for r in primary),
            "capacity": sum(r["maximumEnrollment"] for r in primary),
            "waiting": sum(r.get("waitCount") or 0 for r in rows), "instructors": list(names)}


@router.get("/past")
def past(term: str = TERM, code: str = Depends(course_code), db: Session = Depends(get_db)):
    def fetch():
        wanted = past_terms(get_terms(db)["terms"], term)
        def one(item):
            index, earlier = item
            rows = client_for(f"past{index % 3}").search_courses([code], earlier)
            return summarize_past(earlier, rows) if rows else None
        with ThreadPoolExecutor(max_workers=3) as pool:
            return [r for r in pool.map(one, enumerate(wanted)) if r]
    try:
        return {"past": cached(db, f"past:{term}:{code}", 7 * 24 * 3600, fetch)[0]}
    except UPSTREAM_ERRORS as exc:
        raise HTTPException(503, OFFLINE) from exc


@router.get("/section/{term}/{crn}")
def section(term: str, crn: str, db: Session = Depends(get_db)):
    if not re.fullmatch(r"\d{6}", term) or not re.fullmatch(r"\d{4,6}", crn):
        raise HTTPException(404, "No such section")
    try:
        return cached(db, f"section:{term}:{crn}", 24 * 3600,
                      lambda: client_for("lookup").section_details(term, crn))[0]
    except UPSTREAM_ERRORS as exc:
        raise HTTPException(503, OFFLINE) from exc
