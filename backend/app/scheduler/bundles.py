"""Enrollable section combinations ("bundles") for one course."""
from collections import defaultdict
from itertools import combinations, islice, product

from app.models.course import Course
from app.models.section import Section
from app.scheduler.conflicts import meetings_conflict

MAX_BUNDLES = 4000


def all_bundles(sections) -> list[tuple[Section, ...]]:
    """One section of each linked activity per link group, without internal conflicts.

    This mirrors UCR's linked-section rule: `L1` pairs with any `D1` and `B1`.
    """
    groups = defaultdict(lambda: defaultdict(list))
    for section in sections:
        groups[section.link_group][section.link_type].append(section)
    result = []
    for types in groups.values():
        candidates = (c for c in product(*types.values()) if not self_conflict(c))
        result.extend(islice(candidates, MAX_BUNDLES - len(result)))
    return result


def build_bundles(course: Course, term_code: str) -> list[tuple[Section, ...]]:
    return all_bundles([s for s in course.sections if s.term_code == term_code])


def self_conflict(bundle) -> bool:
    return any(meetings_conflict(a, b) for x, y in combinations(bundle, 2)
               for a in x.meetings for b in y.meetings)
