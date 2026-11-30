"""From a request to ranked schedules, or to an explanation of why there are none."""
import time
from collections import Counter

from app.professors import normalize_instructor
from app.scheduler import engine
from app.scheduler.bundles import all_bundles

SOLVE_BUDGET = 6.0
DIAGNOSIS_BUDGET = 5.0
DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
WORST_FIRST = ("full", "unknown", "reserved", "waitlist", "open")
REASONS = {
    "banned": "use a section you excluded", "locked": "don't use the sections you pinned",
    "seats_waitlist": "only have waitlist space", "seats_full": "are full",
    "seats_reserved": "only have reserved seats", "seats_unknown": "have unverified seat counts",
    "days_off": "meet on a day you want off", "earliest": "start too early", "latest": "end too late",
    "blocks": "overlap your busy times", "delivery": "are not the delivery type you chose",
}


def clock_label(minutes):
    hour, minute = divmod(minutes, 60)
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour % 24 < 12 else 'PM'}"


def rating_table(details, manual):
    """normalized instructor -> (score, review weight)."""
    table = {normalize_instructor(name): (info["score"], info.get("num_ratings") or 1)
             for name, info in details.items() if info.get("score") is not None}
    table.update({normalize_instructor(name): (score, 10_000) for name, score in manual.items()})
    return table


class Problem:
    """Courses, their possible options, and the rules for combining them."""

    def __init__(self, choices, sections, matrix, ratings):
        self.choices = {c.code: c for c in choices}
        self.sections = sections  # code -> [Section]
        self.matrix, self.ratings = matrix, ratings
        self.term_time = engine.TermTime([s for group in sections.values() for s in group])
        self.bundles = {code: all_bundles(group) for code, group in sections.items()}
        self._options = {}

    def options(self, code, choice, min_break):
        key = (code, min_break, choice.reserved_ok, tuple(choice.enrolled))
        if key not in self._options:
            self._options[key] = [
                engine.make_option(code, b, self.term_time, choice, self.matrix, self.ratings, min_break)
                for b in self.bundles[code]]
        return self._options[key]

    def groups(self, prefs, choices=None):
        """(allowed options, why others were dropped) per course."""
        blocked = 0
        for block in prefs.blocks:
            blocked |= engine.span_mask(block.day, block.start, block.end)
        blocked = self.term_time.everywhere(blocked)
        groups, reasons = {}, {}
        for code, choice in (choices or self.choices).items():
            kinds = engine.locked_kinds(self.sections[code], choice)
            kept, counts = [], Counter()
            for option in self.options(code, choice, prefs.min_break):
                reason = engine.filter_reason(option, choice, prefs, blocked, kinds)
                if reason:
                    counts[reason] += 1
                else:
                    option.alternates = []
                    kept.append(option)
            groups[code], reasons[code] = engine.collapse(kept), counts
        return groups, reasons

    def sets(self, prefs, choices):
        required = [c for c, choice in choices.items() if choice.required]
        optional = [c for c, choice in choices.items() if not choice.required]
        limited = prefs.min_units is not None or prefs.max_units is not None
        return engine.course_sets(required, optional, prefs.optional_count, limited)

    def solve(self, prefs, weights, limit):
        groups, _ = self.groups(prefs)
        sets = [s for s in self.sets(prefs, self.choices) if all(groups[c] for c in s)]
        found, complete, total = [], True, 0
        deadline = time.monotonic() + SOLVE_BUDGET
        for index, codes in enumerate(sets):
            left = deadline - time.monotonic()
            if left <= 0:
                complete = False
                break
            budget = max(0.3, left / (len(sets) - index))
            results, done, count = engine.solve([groups[c] for c in codes], prefs, weights, limit, budget)
            found += results
            complete, total = complete and done, total + count
        found.sort(key=lambda r: r[0], reverse=True)
        return found[:limit], complete, total

    def feasible(self, prefs, choices=None, deadline=None):
        choices = choices or self.choices
        groups, _ = self.groups(prefs, choices)
        return any(engine.first_feasible([groups[c] for c in codes], prefs, deadline)
                   for codes in self.sets(prefs, choices) if all(groups[c] for c in codes))

    # ---- Explaining failure -------------------------------------------------

    def diagnose(self, prefs):
        groups, reasons = self.groups(prefs)
        messages = []
        for code, options in groups.items():
            if options:
                continue
            total = sum(reasons[code].values())
            if not total:
                messages.append(f"{code} has no sections that can be taken together.")
                continue
            parts = [f"{n} {REASONS[r]}" for r, n in reasons[code].most_common()]
            count = "Its only option is" if total == 1 else f"All {total} options are"
            messages.append(f"{code}: {count} ruled out ({'; '.join(parts)}).")
        for a, b, finals_only in engine.pairwise_conflicts(groups, prefs):
            messages.append(f"{a} and {b} always have overlapping finals." if finals_only
                            else f"{a} and {b} overlap in every remaining combination.")
        fixes = self.fixes(prefs)
        if not messages:
            messages.append("Each course has options, but no combination of them satisfies every preference.")
        if not fixes:
            messages.append("No single change fixes this. Try removing a course or loosening several preferences.")
        return {"messages": messages, "fixes": fixes}

    def relaxations(self, prefs):
        """(label, preference changes) that each loosen one active rule."""
        if prefs.seats == "open":
            yield "Include waitlisted sections", {"seats": "waitlist"}
        if prefs.seats != "any":
            yield "Include full and reserved sections", {"seats": "any"}
        if prefs.earliest is not None:
            yield f"Allow classes before {clock_label(prefs.earliest)}", {"earliest": None}
        if prefs.latest is not None:
            yield f"Allow classes after {clock_label(prefs.latest)}", {"latest": None}
        for day in sorted(set(prefs.days_off)):
            yield f"Allow {DAY_NAMES[day]} classes", {"days_off": [d for d in prefs.days_off if d != day]}
        if len(set(prefs.days_off)) > 1:
            yield "Allow classes any day", {"days_off": []}
        if prefs.blocks:
            yield "Ignore your busy times", {"blocks": []}
        if prefs.min_break:
            yield "Allow back-to-back classes", {"min_break": 0}
        if prefs.lunch:
            yield "Drop the lunch break", {"lunch": False}
        if prefs.delivery != "any":
            yield "Allow online and in-person classes", {"delivery": "any"}
        if prefs.avoid_final_conflicts:
            yield "Allow overlapping finals", {"avoid_final_conflicts": False}
        if prefs.min_units is not None:
            yield "Drop the minimum units", {"min_units": None}
        if prefs.max_units is not None:
            yield "Drop the maximum units", {"max_units": None}

    def fixes(self, prefs):
        """Changes verified to produce at least one schedule."""
        stop = time.monotonic() + DIAGNOSIS_BUDGET
        works = lambda p, choices=None: time.monotonic() < stop and self.feasible(
            p, choices, min(stop, time.monotonic() + 1))
        relaxed = list(self.relaxations(prefs))
        fixes, seats_done, days_done = [], False, False
        for label, change in relaxed:
            if ("seats" in change and seats_done) or (change.get("days_off") == [] and days_done):
                continue
            if works(prefs.model_copy(update=change)):
                fixes.append({"label": label, "patch": {"preferences": change}})
                seats_done, days_done = seats_done or "seats" in change, days_done or "days_off" in change
        for code, choice in self.choices.items():
            if choice.locked or choice.banned:
                unlocked = choice.model_copy(update={"locked": [], "banned": []})
                if works(prefs, {**self.choices, code: unlocked}):
                    fixes.append({"label": f"Clear pinned and excluded sections in {code}", "patch": {"unlock": code}})
        if len(self.choices) > 1:
            for code in self.choices:
                rest = {k: v for k, v in self.choices.items() if k != code}
                if works(prefs, rest):
                    fixes.append({"label": f"Remove {code}", "patch": {"remove": code}})
        if not fixes:
            fixes += self.combined_fixes(prefs, relaxed, works)
        return fixes

    def combined_fixes(self, prefs, relaxed, works):
        """Loosen everything, then put rules back one at a time while schedules remain."""
        rules = {}
        for label, change in relaxed:
            (key, _), = change.items()
            rules[key] = (label, change)  # The last relaxation of a rule is its loosest.
        apply = lambda keys: {k: v for key in keys for k, v in rules[key][1].items()}
        if len(rules) < 2 or not works(prefs.model_copy(update=apply(rules))):
            return []
        needed = list(rules)
        for key in rules:
            fewer = [k for k in needed if k != key]
            if works(prefs.model_copy(update=apply(fewer))):
                needed = fewer
        labels = [rules[k][0] for k in needed]
        joined = " + ".join([labels[0], *(l[0].lower() + l[1:] for l in labels[1:])])
        return [{"label": joined, "patch": {"preferences": apply(needed)}}]


def tight_transitions(options):
    """In-person classes at most ten minutes apart in different buildings."""
    spans = sorted((span for o in options for span in engine.weekday_spans(o.sections)), key=lambda x: x[:3])
    result = []
    for (day, _, end, a), (next_day, start, _, b) in zip(spans, spans[1:]):
        gap = start - end
        real = all(m.building and m.building not in {"ONLINE", "TBA"} for m in (a, b))
        if day == next_day and 0 <= gap <= 10 and real and a.building != b.building:
            result.append({"day": day, "from": a.building_name or a.building,
                           "to": b.building_name or b.building, "minutes": gap})
    return result


def schedule_json(value, options, choices, weights):
    facts = engine.measure(options)
    _, parts = engine.score(facts, weights)
    order = list(choices)
    options = sorted(options, key=lambda o: order.index(o.code))
    crns = [c for o in options for c in o.crns]
    rounded = lambda v, digits=0: None if v is None else round(v, digits) if digits else round(v)
    return {
        "id": "-".join(sorted(crns)), "crns": crns,
        "options": [{"code": o.code, "crns": o.crns, "status": o.status, "alternates": o.alternates} for o in options],
        "score": round(value * 100, 1), "parts": {k: round(v, 3) for k, v in parts.items()},
        "facts": {"days": facts["days"], "earliest": facts["earliest"], "latest": facts["latest"],
                  "start": rounded(facts["start"]), "end": rounded(facts["end"]), "gap": facts["gap"],
                  "rating": rounded(facts["rating"], 2), "rated": facts["rated"], "units": facts["units"],
                  "finals_max": facts["finals_max"], "tight": tight_transitions(options)},
        "status": min((o.status for o in options), key=WORST_FIRST.index),
        "finals": [{"code": o.code, "date": d, "start": s, "end": e} for o in options for d, s, e in o.finals],
    }
