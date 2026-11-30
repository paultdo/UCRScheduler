"""Watched sections, change events, and poller settings."""
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Section, SeatEvent, Watch
from app.schemas.schedule import SettingsRequest, WatchRequest
from app.serialize import build_context, section_json
from app.watcher import save_settings, watcher

router = APIRouter()
TERM = Query(pattern=r"^\d{6}$")


def watch_list(db, term):
    crns = db.scalars(select(Watch.crn).where(Watch.term_code == term).order_by(Watch.created_at)).all()
    sections = db.scalars(select(Section).where(Section.term_code == term, Section.crn.in_(crns))).all()
    context = build_context(db, term, crns)
    return {"watches": crns, "sections": [section_json(s, s.course.subjectCourse, context) for s in sections]}


@router.get("/watches")
def list_watches(term: str = TERM, db: Session = Depends(get_db)):
    return watch_list(db, term)


@router.post("/watches")
def add_watches(request: WatchRequest, db: Session = Depends(get_db)):
    sections = db.scalars(select(Section).where(
        Section.term_code == request.term, Section.crn.in_(request.crns))).all()
    if not sections:
        raise HTTPException(404, "Add the course before watching its sections.")
    existing = set(db.scalars(select(Watch.crn).where(Watch.term_code == request.term)))
    db.add_all(Watch(term_code=request.term, crn=s.crn, course_code=s.course.subjectCourse, created_at=time.time())
               for s in sections if s.crn not in existing)
    try:
        db.commit()
    except IntegrityError:  # A second click raced this one; the watch exists either way.
        db.rollback()
    watcher.nudge()
    return watch_list(db, request.term)


@router.delete("/watches/{term}/{crn}")
def remove_watch(term: str, crn: str, db: Session = Depends(get_db)):
    db.execute(delete(Watch).where(Watch.term_code == term, Watch.crn == crn))
    db.commit()
    watcher.nudge()
    return watch_list(db, term)


@router.get("/events")
def events(term: str = TERM, after: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
           db: Session = Depends(get_db)):
    watcher.browser_seen = time.time()
    watched = set(db.scalars(select(Watch.crn).where(Watch.term_code == term)))
    rows = db.scalars(select(SeatEvent).where(SeatEvent.term_code == term, SeatEvent.id > after)
                      .order_by(SeatEvent.id.desc()).limit(limit)).all()
    latest = db.scalar(select(func.max(SeatEvent.id)).where(SeatEvent.term_code == term)) or 0
    return {"events": [{"id": e.id, "crn": e.crn, "code": e.course_code, "label": e.label, "kind": e.kind,
                        "detail": e.detail, "at": e.at, "watched": e.crn in watched} for e in rows],
            "latest_id": latest}


@router.get("/live")
def live(db: Session = Depends(get_db)):
    return watcher.status(db)


@router.put("/settings")
def settings(request: SettingsRequest, db: Session = Depends(get_db)):
    save_settings(db, **request.model_dump())
    watcher.nudge()
    return watcher.status(db)
