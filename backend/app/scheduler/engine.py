"""Find and score schedules.

Every bundle becomes an integer bitmask of five-minute slots, so a conflict check is
one AND. Small searches are exhaustive. Large ones use a beam: partial schedules are
scored as they grow and only the most promising are extended.
"""
import heapq
import time
from dataclasses import dataclass, field
from itertools import combinations
from math import prod

from app.availability import bundle_status, seat_safety
from app.finals import final_for
from app.professors import normalize_instructor
from app.scraper.parser import DAYS

SLOT = 5
DAY_SLOTS = 24 * 60 // SLOT
WEEK_SLOTS = DAY_SLOTS * 7
EXACT_LIMIT = 40_000
BEAM_WIDTH = 2_000
BEAM_CANDIDATES = 24_000
TIME_LIMIT = 6.0
PRIOR_RATING, PRIOR_REVIEWS = 3.5, 5
LUNCH = (11 * 60, 14 * 60, 30)

# Points off when a schedule can't simply be enrolled in, so obtainable ones rank first.
PENALTY = {"open": 0.0, "waitlist": 0.05, "unknown": 0.05, "reserved": 0.10, "full": 0.15}

METRICS = ("late_start", "early_end", "few_gaps", "few_days", "professors", "seats", "finals")


def to_minutes(value):
    return value.hour * 60 + value.minute


def clamp(value):
    return max(0.0, min(1.0, value))


def span_mask(day, start, end):
    first, last = start // SLOT, -(-end // SLOT)
    return ((1 << max(0, last - first)) - 1) << (day * DAY_SLOTS + first)


@dataclass
class Option:
    code: str
    sections: tuple
    status: str
    mask: int
    padded: int
    days: tuple            # per weekday: (start, end, busy minutes) or None
    units: tuple
    ratings: tuple         # ((instructor key, score), ...)
    safety: float
    finals: tuple          # ((date, start, end), ...)
    online: bool
    alternates: list = field(default_factory=list)

    @property
    def crns(self):
        return [s.crn for s in self.sections]


class TermTime:
    """Splits the term at part-of-term boundaries so summer sessions can share a time slot."""

    def __init__(self, sections):
        ranges = {(m.start_date, m.end_date) for s in sections for m in s.meetings if m.start_date and m.end_date}
        edges = sorted({a for a, _ in ranges} | {b.fromordinal(b.toordinal() + 1) for _, b in ranges})
        self.parts = list(zip(edges, edges[1:])) or [(None, None)]

    def shifts(self, meeting):
        for index, (start, end) in enumerate(self.parts):
            if start is None or not meeting.start_date or not meeting.end_date or (
                    meeting.start_date < end and start <= meeting.end_date):
                yield index * WEEK_SLOTS

    def everywhere(self, mask):
        return sum(mask << (i * WEEK_SLOTS) for i in range(len(self.parts)))


def weekday_spans(sections):
    """[(weekday, start, end, meeting), ...] for every timed meeting."""
    return [(i, to_minutes(m.begin_time), to_minutes(m.end_time), m)
            for s in sections for m in s.meetings if m.begin_time and m.end_time
            for i, day in enumerate(DAYS) if getattr(m, day)]


def make_option(code, sections, term_time, choice, matrix, ratings, min_break=0):
    enrolled = frozenset(choice.enrolled)
    mask = padded = 0
    days = [None] * 7
    for day, start, end, meeting in weekday_spans(sections):
        for shift in term_time.shifts(meeting):
            mask |= span_mask(day, start, end) << shift
            padded |= span_mask(day, start, min(1440, end + min_break)) << shift
        low, high, busy = days[day] or (start, end, 0)
        days[day] = (min(low, start), max(high, end), busy + end - start)
    names = dict.fromkeys(normalize_instructor(s.instructor) for s in sections if s.instructor)
    free = [s for s in sections if s.crn not in enrolled]
    finals = tuple(sorted({(f["date"], f["start"], f["end"]) for f in (final_for(s, code, matrix) for s in sections) if f}))
    lows = [s.units_low for s in sections if s.units_low is not None]
    highs = [s.units_high for s in sections if s.units_high is not None]
    return Option(
        code=code, sections=tuple(sections),
        status=bundle_status(sections, choice.reserved_ok, enrolled),
        mask=mask, padded=padded, days=tuple(days),
        # UCR repeats a course's units on each linked section.
        units=(max(lows, default=0), max(highs, default=0)),
        ratings=tuple((n, ratings[n]) for n in names if n in ratings),
        safety=min((seat_safety(s, choice.reserved_ok) for s in free), default=1.0),
        finals=finals, online=all(bool(s.online) for s in sections))


def locked_kinds(sections, choice):
    """Activity types (Lecture, Laboratory, ...) with at least one pinned section still offered."""
    pinned = set(choice.locked) | set(choice.enrolled)
    return {s.scheduleTypeDescription for s in sections if s.crn in pinned}


def filter_reason(option, choice, prefs, blocked, kinds):
    """Why an option is not allowed, or None."""
    chosen, pinned = set(option.crns), set(choice.locked) | set(choice.enrolled)
    if chosen & set(choice.banned):
        return "banned"
    if kinds - {s.scheduleTypeDescription for s in option.sections if s.crn in pinned}:
        return "locked"
    allowed = {"open": {"open"}, "waitlist": {"open", "waitlist"}}.get(prefs.seats)
    if allowed and option.status not in allowed:
        return f"seats_{option.status}"
    days = [(i, day[0], day[1]) for i, day in enumerate(option.days) if day]
    if any(d in prefs.days_off for d, _, _ in days):
        return "days_off"
    if prefs.earliest is not None and any(start < prefs.earliest for _, start, _ in days):
        return "earliest"
    if prefs.latest is not None and any(end > prefs.latest for _, _, end in days):
        return "latest"
    if option.mask & blocked:
        return "blocks"
    if prefs.delivery == "online" and not option.online:
        return "delivery"
    if prefs.delivery == "in_person" and any(s.online for s in option.sections):
        return "delivery"
    return None


def collapse(options):
    """Merge options that differ only in which same-time section you pick; keep the safest."""
    groups = {}
    for option in options:
        key = (option.mask, option.ratings, option.finals, option.units,
               tuple(sorted(s.crn for s in option.sections if s.scheduleTypeDescription == "Lecture")))
        best = groups.get(key)
        if best is None:
            groups[key] = option
        elif (option.safety, best.crns) > (best.safety, option.crns):
            option.alternates = best.alternates + [best.crns]
            best.alternates = []
            groups[key] = option
        else:
            best.alternates.append(option.crns)
    return list(groups.values())


def merge_days(options):
    merged = [None] * 7
    for option in options:
        for i, day in enumerate(option.days):
            if day:
                low, high, busy = merged[i] or (day[0], day[1], 0)
                merged[i] = (min(low, day[0]), max(high, day[1]), busy + day[2])
    return [d for d in merged if d]


def measure(options):
    """Human-readable facts about a schedule."""
    days = merge_days(options)
    scores = dict(pair for o in options for pair in o.ratings)
    finals = [f for o in options for f in o.finals]
    per_day = {}
    for date, _, _ in finals:
        per_day[date] = per_day.get(date, 0) + 1
    count = len(days)
    return dict(
        days=count,
        start=sum(d[0] for d in days) / count if days else None,
        end=sum(d[1] for d in days) / count if days else None,
        earliest=min((d[0] for d in days), default=None),
        latest=max((d[1] for d in days), default=None),
        gap=sum(d[1] - d[0] - d[2] for d in days),
        rating=sum(s[0] for s in scores.values()) / len(scores) if scores else None,
        rated=len(scores),
        # Pull thinly reviewed professors toward the middle instead of trusting one review.
        trusted=(sum((s * n + PRIOR_RATING * PRIOR_REVIEWS) / (n + PRIOR_REVIEWS) for s, n in scores.values())
                 / len(scores)) if scores else None,
        safety=min((o.safety for o in options), default=1.0),
        mean_safety=sum(o.safety for o in options) / len(options) if options else 1.0,
        penalty=max((PENALTY[o.status] for o in options), default=0.0),
        finals=len(finals), finals_max=max(per_day.values(), default=0),
        units=[sum(o.units[0] for o in options), sum(o.units[1] for o in options)],
    )


def score(m, weights):
    """Each metric maps to 0–1 on a fixed scale, so scores compare across searches."""
    parts = dict(
        late_start=clamp((m["start"] - 480) / 240) if m["start"] is not None else 1.0,
        early_end=clamp((1260 - m["end"]) / 480) if m["end"] is not None else 1.0,
        few_gaps=clamp(1 - m["gap"] / (180 * m["days"])) if m["days"] else 1.0,
        few_days=clamp((6 - m["days"]) / 4) if m["days"] else 1.0,
        professors=clamp((m["trusted"] - 1.5) / 3) if m["trusted"] is not None else 0.5,
        seats=0.6 * m["safety"] + 0.4 * m["mean_safety"],
        finals={0: 1.0, 1: 1.0, 2: 0.4}.get(m["finals_max"], 0.0),
    )
    total = sum(getattr(weights, k) for k in METRICS)
    value = sum(parts[k] * getattr(weights, k) for k in METRICS) / total if total else 0.0
    return max(0.0, value - m["penalty"]), parts


def has_lunch(mask, days_count=7):
    start, end, need = LUNCH
    run_needed = need // SLOT
    for day in range(days_count):
        today = (mask >> (day * DAY_SLOTS)) & ((1 << DAY_SLOTS) - 1)
        if not today:
            continue
        run = longest = 0
        for slot in range(start // SLOT, end // SLOT):
            run = 0 if today >> slot & 1 else run + 1
            longest = max(longest, run)
        if longest < run_needed:
            return False
    return True


def finals_overlap(a, b):
    return any(x[0] == y[0] and x[1] < y[2] and y[1] < x[2] for x in a for y in b)


def compatible(option, current, prefs):
    for other in current:
        if option.mask & other.mask:
            return False
        if prefs.min_break and (option.padded & other.mask or other.padded & option.mask):
            return False
        if prefs.avoid_final_conflicts and finals_overlap(option.finals, other.finals):
            return False
    return True


def acceptable(options, prefs):
    low, high = (sum(o.units[i] for o in options) for i in (0, 1))
    if prefs.max_units is not None and low > prefs.max_units:
        return False
    if prefs.min_units is not None and high < prefs.min_units:
        return False
    if prefs.lunch:
        mask = 0
        for option in options:
            mask |= option.mask
        while mask:
            if not has_lunch(mask & ((1 << WEEK_SLOTS) - 1)):
                return False
            mask >>= WEEK_SLOTS
    return True


def solve(groups, prefs, weights, limit, budget=TIME_LIMIT):
    """Best schedules choosing one option per group. Returns (results, complete, count)."""
    groups = sorted(groups, key=len)
    if not groups or not all(groups):
        return [], True, 0
    deadline = time.monotonic() + budget
    if prod(len(g) for g in groups) <= EXACT_LIMIT:
        return exact(groups, prefs, weights, limit, deadline)
    return beam(groups, prefs, weights, limit, deadline)


def exact(groups, prefs, weights, limit, deadline):
    heap, counter, complete = [], 0, True

    def walk(index, current):
        nonlocal counter, complete
        if not complete:
            return
        if index == len(groups):
            if not acceptable(current, prefs):
                return
            counter += 1
            if counter % 256 == 0 and time.monotonic() > deadline:
                complete = False
            value, _ = score(measure(current), weights)
            item = (value, -counter, tuple(current))
            heapq.heappush(heap, item) if len(heap) < limit else heapq.heappushpop(heap, item)
            return
        for option in groups[index]:
            if compatible(option, current, prefs):
                walk(index + 1, current + [option])

    walk(0, [])
    return [(v, list(o)) for v, _, o in sorted(heap, key=lambda i: i[:2], reverse=True)], complete, counter


def beam(groups, prefs, weights, limit, deadline):
    value = lambda options: score(measure(options), weights)[0]
    # Best options first, so trimming candidates drops the least promising ones.
    groups = [sorted(g, key=lambda o: value([o]), reverse=True) for g in groups]
    partials, complete = [()], True
    for index, group in enumerate(groups):
        last = index == len(groups) - 1
        candidates = BEAM_CANDIDATES if time.monotonic() < deadline else BEAM_CANDIDATES // 8
        quota = max(1, candidates // len(partials))
        grown = []
        for partial in partials:
            added = 0
            for option in group:
                if added == quota:
                    complete = False
                    break
                if compatible(option, partial, prefs):
                    extended = partial + (option,)
                    if not last or acceptable(extended, prefs):
                        grown.append(extended)
                        added += 1
        if len(grown) > BEAM_WIDTH and not last:
            complete = False
            ranked = heapq.nlargest(BEAM_WIDTH * 3 // 4, ((value(g), -i) for i, g in enumerate(grown)))
            # Top scorers plus an even sample, so early favourites can't starve later courses.
            keep = {-i for _, i in ranked}
            keep |= set(range(0, len(grown), max(1, len(grown) // (BEAM_WIDTH // 4))))
            grown = [grown[i] for i in sorted(keep)]
        partials = grown
        if not partials:
            break
    if not partials and not complete:
        found = first_feasible(groups, prefs, deadline=time.monotonic() + 2)
        partials = [tuple(found)] if found else []
    top = heapq.nlargest(limit, ((value(p), -i) for i, p in enumerate(partials)))
    return [(v, list(partials[-i])) for v, i in top], complete, len(partials)


def first_feasible(groups, prefs, deadline=None):
    groups = sorted(groups, key=len)
    expired = False

    def walk(index, current):
        nonlocal expired
        if expired or (deadline and time.monotonic() > deadline):
            expired = True
            return None
        if index == len(groups):
            return current if acceptable(current, prefs) else None
        for option in groups[index]:
            if compatible(option, current, prefs):
                found = walk(index + 1, current + [option])
                if found:
                    return found
        return None

    return walk(0, []) if groups and all(groups) else None


MAX_SETS = 80


def course_sets(required, optional, count, units_limited=False):
    """Course combinations to try, largest first: all required plus some optional ones.

    Without a count every optional course is used, unless unit limits decide instead.
    """
    if count is not None:
        sizes = [min(count, len(optional))]
    else:
        sizes = range(len(optional), -1, -1) if units_limited else [len(optional)]
    sets = [list(required) + list(c) for n in sizes for c in combinations(optional, n)]
    return [s for s in sets if s][:MAX_SETS]


def pairwise_conflicts(groups, prefs):
    """Course pairs that can never be combined, and whether only finals are to blame."""
    found = []
    for (code_a, a), (code_b, b) in combinations(groups.items(), 2):
        if a and b and not any(compatible(y, (x,), prefs) for x in a for y in b):
            relaxed = prefs.model_copy(update={"avoid_final_conflicts": False})
            finals_only = any(compatible(y, (x,), relaxed) for x in a for y in b)
            found.append((code_a, code_b, finals_only))
    return found
