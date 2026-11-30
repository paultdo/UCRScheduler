"""Shared request handling: current course data, and clear errors when it is missing."""
import requests
from fastapi import HTTPException
from sqlalchemy import select

from app.ingestion.ingest import refresh_courses
from app.models import Course
from app.terms import term_label

UPSTREAM_ERRORS = (requests.RequestException, RuntimeError, KeyError, ValueError, TypeError)
OFFLINE = "UCR's class search is unavailable right now. Try again in a minute."
STALE = "UCR's class search is unavailable. Showing saved data; seat counts are unverified."


def load_courses(db, codes, term, force=False):
    """({code: (Course | None, [Section])}, warnings)."""
    warnings, offline = [], False
    try:
        refresh_courses(db, codes, term, force)
    except UPSTREAM_ERRORS as exc:
        db.rollback()
        offline = exc
    db.expire_all()
    stored = {c.subjectCourse: c for c in db.scalars(select(Course).where(Course.subjectCourse.in_(codes)))}
    found = {code: (stored.get(code), [s for s in stored[code].sections if s.term_code == term]
                    if code in stored else []) for code in codes}
    if offline:
        if not any(sections for _, sections in found.values()):
            raise HTTPException(503, OFFLINE) from offline
        warnings.append(STALE)
    return found, warnings, bool(offline)


def require_offered(found, term, offline):
    missing = [code for code, (_, sections) in found.items() if not sections]
    if not missing:
        return
    names = ", ".join(missing)
    if offline:
        raise HTTPException(503, f"{names} could not be loaded because UCR's class search is unavailable.")
    raise HTTPException(404, f"{names} {'is' if len(missing) == 1 else 'are'} not offered in {term_label(term)}.")
