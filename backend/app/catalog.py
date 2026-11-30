"""Course titles for a term, crawled in the background, plus course search."""
import re
import threading
import time
from collections import defaultdict
from html import unescape

from sqlalchemy import delete, select

from app.cache import put, write_lock
from app.database import SessionLocal
from app.models import CacheEntry, CatalogCourse
from app.scraper.client import client_for
from app.scraper.parser import parse_units

TTL = 24 * 3600
RETRY = 300
LECTURE_TYPES = {"Lecture", "Seminar", "Studio", "Lecture and Discussion", "Lecture and Laboratory",
                 "Discussion, Lab, and Lecture", "Lecture, Lab, Field", "Seminar and Laboratory", "Colloquium"}
CRAWL_TYPES = "LEC,SEM,STU,LAB,LLD,LDI,LL,LLF,SLS,SLA,ODL,WS,WRK,COL,LCA,ACT,PRC,FLD"

_state: dict[str, tuple[str, float]] = {}
_state_lock = threading.Lock()


def summarize(rows):
    """{code: catalog fields} from raw sections."""
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["subjectCourse"]].append(row)
    result = {}
    for code, sections in grouped.items():
        primary = [r for r in sections if r["scheduleTypeDescription"].strip() in LECTURE_TYPES] or sections
        result[code] = dict(
            title=unescape(primary[0]["courseTitle"] or "").strip(),
            subject_name=unescape(primary[0].get("subjectDescription") or "").strip() or None,
            units=parse_units(primary[0])[1], primary_sections=len(primary),
            seats=sum(max(0, r["seatsAvailable"] or 0) for r in primary))
    return result


def crawl(term):
    try:
        rows = client_for("catalog").search(term, txt_scheduleType=CRAWL_TYPES)
        courses = summarize(rows)
        if not courses:
            raise RuntimeError("UCR returned no catalog")
        with SessionLocal() as db, write_lock:
            db.execute(delete(CatalogCourse).where(CatalogCourse.term_code == term))
            db.add_all(CatalogCourse(term_code=term, code=code, **fields) for code, fields in courses.items())
            put(db, f"catalog:{term}", {"courses": len(courses)})
        outcome = "ready"
    except Exception:
        outcome = "unavailable"
    with _state_lock:
        _state[term] = (outcome, time.time())


def ensure(db, term) -> str:
    """Catalog state for `term`, starting a background crawl when it is missing or old."""
    entry = db.get(CacheEntry, f"catalog:{term}", populate_existing=True)
    if entry and time.time() - entry.fetched_at < TTL:
        return "ready"
    with _state_lock:
        state, since = _state.get(term, (None, 0))
        if state == "loading" or (state == "unavailable" and time.time() - since < RETRY):
            return "ready" if entry else state
        _state[term] = ("loading", time.time())
    threading.Thread(target=crawl, args=(term,), daemon=True, name=f"catalog-{term}").start()
    return "ready" if entry else "loading"


def code_rank(query, code):
    """0 exact, 1 prefix, None no match. `cs 10` finds CS010A and CS100."""
    wanted = re.fullmatch(r"([A-Z]+)[\s\-_]*(\d*)([A-Z]*)", query.strip().upper())
    have = re.fullmatch(r"([A-Z&]+)(\d+)([A-Z]*)", code)
    if not wanted or not have:
        return None
    subject, number, suffix = wanted.groups()
    if not number:
        return (1 if have[1] == subject else 2 if have[1].startswith(subject) else None) if not suffix else None
    if have[1] != subject:
        return None
    trimmed = have[2].lstrip("0") or "0"
    wanted_number = number.lstrip("0") or "0"
    if trimmed == wanted_number and have[3].startswith(suffix):
        return 0 if have[3] == suffix else 1
    if not suffix and (trimmed.startswith(wanted_number) or have[2].startswith(number)):
        return 2
    return None


def search(db, term, query, limit=12):
    words = query.casefold().split()
    ranked = []
    for course in db.scalars(select(CatalogCourse).where(CatalogCourse.term_code == term)):
        rank = code_rank(query, course.code)
        if rank is None:
            title = course.title.casefold()
            if words and all(w in title for w in words):
                rank = 3 if title.startswith(words[0]) else 4
            elif words and all(w in f"{title} {(course.subject_name or '').casefold()}" for w in words):
                rank = 5
            else:
                continue
        ranked.append((rank, course.code, course))
    ranked.sort(key=lambda item: item[:2])
    return [{"code": c.code, "title": c.title, "units": c.units, "seats": c.seats} for _, _, c in ranked[:limit]]
