"""Find courses that fit around the classes already chosen."""
import time

from sqlalchemy import select

from app import catalog
from app.ingestion.ingest import store
from app.models import Course, Section
from app.schemas.schedule import CourseChoice
from app.scheduler import engine
from app.scheduler.bundles import all_bundles
from app.scraper.client import client_for
from app.serialize import section_json, units_of

LIMIT = 120
CODE_LIMIT = 60
RECENT = 120
LEVELS = {"lower": ("1", "99"), "upper": ("100", "199"), "graduate": ("200", "299")}
# Everything except individual study, internships, research, theses, and tutorials.
TYPES = "ACT,LCA,CLN,COL,DEM,DIS,LLD,FLD,LAB,LEC,LDI,LL,LLF,SLS,ODL,PRC,SCR,SEM,SLA,STU,WRK,WS"
STATUS_ORDER = ("open", "waitlist", "reserved", "unknown", "full")
_recent: dict[tuple, tuple[float, list[str]]] = {}


class NothingToSearch(ValueError):
    pass


def title_codes(db, request):
    """Catalog courses matching the text query."""
    matches = [r["code"] for r in catalog.search(db, request.term, request.query, limit=400)]
    if request.subject:
        matches = [c for c in matches if c.rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ").rstrip("0123456789") == request.subject]
    return matches


def in_level(code, level):
    if level == "any":
        return True
    low, high = LEVELS[level]
    number = int("".join(ch for ch in code if ch.isdigit()) or 0)
    return int(low) <= number <= int(high)


def matching_codes(db, request):
    """(course codes, truncated), fetching their current sections into the database."""
    query = request.query.strip()
    if not (query or request.subject or request.attribute):
        raise NothingToSearch("Choose a subject or requirement, or type something to search for.")
    codes, truncated = None, False
    if query:
        codes = [c for c in title_codes(db, request) if in_level(c, request.level)]
        if not codes:
            return [], False
        if not request.attribute:
            codes, truncated = codes[:CODE_LIMIT], len(codes) > CODE_LIMIT
    filters = {"txt_scheduleType": TYPES}
    if request.attribute:
        filters["txt_attribute"] = request.attribute
    if request.subject:
        filters["txt_subject"] = request.subject
    if codes and not request.attribute:
        filters = {"txt_subjectcoursecombo": ",".join(codes)}
    elif request.level != "any":
        filters["txt_course_number_range"], filters["txt_course_number_range_to"] = LEVELS[request.level]
    key = (request.term, tuple(sorted(filters.items())))
    when, found = _recent.get(key, (0, []))
    if time.time() - when > RECENT:
        rows = client_for("explore").search(request.term, **filters)
        # Filtered searches can omit sections, so nothing is treated as removed.
        store(db, rows, [], request.term)
        found = list(dict.fromkeys(r["subjectCourse"] for r in rows))
        if len(_recent) > 50:
            _recent.clear()
        _recent[key] = (time.time(), found)
    if codes is not None:
        wanted = set(codes)
        found = [c for c in found if c in wanted]
    return found, truncated


def explore(db, request, context_for):
    if request.query.strip() and catalog.ensure(db, request.term) != "ready":
        raise NothingToSearch("Course titles are still loading. Try again in a minute, or pick a subject instead.")
    codes, truncated = matching_codes(db, request)
    db.expire_all()
    courses = {c.subjectCourse: c for c in db.scalars(select(Course).where(Course.subjectCourse.in_(codes)))}
    kept = db.scalars(select(Section).where(Section.term_code == request.term, Section.crn.in_(request.keep))).all()
    kept_codes = {s.course.subjectCourse for s in kept}
    groups = {code: [s for s in courses[code].sections if s.term_code == request.term]
              for code in codes if code in courses and code not in kept_codes}
    groups = {code: sections for code, sections in groups.items() if sections}
    context = context_for([s.crn for group in groups.values() for s in group])
    term_time = engine.TermTime([*kept, *(s for g in groups.values() for s in g)])
    prefs = request.preferences.model_copy(update={"seats": "open" if request.open_only else "any"})
    blocked = 0
    for block in prefs.blocks:
        blocked |= engine.span_mask(block.day, block.start, block.end)
    blocked = term_time.everywhere(blocked)
    current = [engine.make_option(code, [s for s in kept if s.course.subjectCourse == code], term_time,
                                  CourseChoice(code=code), context.matrix, {}, prefs.min_break)
               for code in sorted(kept_codes)]
    results = []
    for code, sections in groups.items():
        choice = CourseChoice(code=code)
        options = [engine.make_option(code, b, term_time, choice, context.matrix, {}, prefs.min_break)
                   for b in all_bundles(sections)]
        fitting = [o for o in options if not engine.filter_reason(o, choice, prefs, blocked, set())
                   and engine.compatible(o, current, prefs)
                   and (not prefs.lunch or engine.acceptable([*current, o], prefs.model_copy(
                       update={"min_units": None, "max_units": None})))]
        if not options:
            continue
        status = min((o.status for o in options), key=STATUS_ORDER.index)
        if request.open_only and status != "open":
            continue
        best = min(fitting, key=lambda o: (STATUS_ORDER.index(o.status), -o.safety), default=None)
        results.append((code, courses[code], sections, options, fitting, status, best))
    results.sort(key=lambda r: (-len(r[4]), STATUS_ORDER.index(r[5]), r[0]))
    truncated = truncated or len(results) > LIMIT
    return {"courses": [course_result(*r, context) for r in results[:LIMIT]], "truncated": truncated}


def course_result(code, course, sections, options, fitting, status, best, context):
    sections = sorted(sections, key=lambda s: s.sequenceNumber)
    shown = [section_json(s, code, context) for s in sections]
    primary = [s for s in sections if s.link_type in (None, "L")] or sections
    usable = {s["crn"]: s["usable"] or 0 for s in shown}
    return {"code": code, "title": next((s.title for s in sections if s.title), course.courseTitle),
            "units": units_of(sections), "seats": sum(max(0, usable[s.crn]) for s in primary),
            "status": status, "fits": len(fitting), "total": len(options),
            "best": best.crns if best else [], "sections": shown,
            "bundles": [o.crns for o in options]}
