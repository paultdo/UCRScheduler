from app.models.course import Course
from app.models.section import Section
from collections import defaultdict
from itertools import product, combinations
from app.scheduler.solver import bundles_conflict
from app.availability import seat_details

def build_bundles(course: Course, term_code: str | None = None, open_only: bool = True, include_waitlist: bool = False) -> list[tuple[Section, ...]]:
    sections_group = defaultdict(list)
    for section in course.sections:
        if term_code is not None and section.term_code != term_code:
            continue
        sections_group[section.link_group].append(section)

    link_type_groups = {}
    for group, sections in sections_group.items():
        link_type_groups[group] = defaultdict(list)
        for section in sections:
            link_type_groups[group][section.link_type].append(section)

    result = []
    for group in link_type_groups:
        arr_cartesian = []
        for arr in link_type_groups[group].values():
            arr_cartesian.append(arr)
        # Filter complete bundles so a full required lab cannot disappear from a bundle.
        valid_candidates = [
            c for c in product(*arr_cartesian)
            if (not open_only or all(has_open_seats(s) for s in c)
                or (include_waitlist and has_waitlist_path(c)))
            and not candidate_conflict(c)
        ]
        result.extend(valid_candidates)

    return result

def has_open_seats(section: Section) -> bool:
    return seat_details(section)["availability_status"] == "open"

def has_waitlist_path(bundle) -> bool:
    # UCR waitlists only one linked activity; its lecture may already be full.
    details = [seat_details(section) for section in bundle]
    return (any(d["availability_status"] == "waitlist" for d in details)
            and all(not d["availability_stale"] and
                    (d["availability_status"] in {"open", "waitlist"} or
                     (section.waitCapacity == 0 and d["availability_status"] == "closed"))
                    for section, d in zip(bundle, details)))

def candidate_conflict(candidate_bundle: tuple) -> bool:
    for section_a, section_b in combinations(candidate_bundle, 2):
        if bundles_conflict((section_a,), (section_b,)):
            return True
    return False


    

    
