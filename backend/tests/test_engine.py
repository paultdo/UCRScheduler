import random
import time
import unittest

import support
from support import meeting
from app.finals import parse_matrix
from app.schemas.schedule import CourseChoice, Preferences, Weights
from app.scheduler import engine
from app.scheduler.planner import Problem, schedule_json, tight_transitions
from test_parsing import FINALS


def section(crn, **kwargs):
    """Single-digit test names become valid CRNs: "3" is CRN 10003."""
    return support.section(f"1000{crn}" if len(crn) == 1 else crn, **kwargs)


def plain(crn, code, days="MWF", begin="1000", end="1050", **kwargs):
    return section(crn, code=code, link=None, meetings=[meeting(days, begin, end)], **kwargs)


def problem(courses, choices=(), matrix=None, ratings=None):
    chosen = {c.code: c for c in choices}
    return Problem([chosen.get(code, CourseChoice(code=code)) for code in courses], courses, matrix, ratings or {})


def ids(p, weights=None, **prefs):
    results, _, _ = p.solve(Preferences(**prefs), weights or Weights(), 200)
    return [frozenset(c[-1] for o in options for c in o.crns) for _, options in results]


class Rules(unittest.TestCase):
    def setUp(self):
        self.courses = {"CS111": [plain("1", "CS111"), plain("2", "CS111", "TR", "0800", "0920")],
                        "MATH031": [plain("3", "MATH031"), plain("4", "MATH031", "MWF", "1400", "1450")]}

    def test_conflicts_are_never_returned(self):
        self.assertEqual(set(ids(problem(self.courses))), {frozenset("14"), frozenset("23"), frozenset("24")})

    def test_time_and_day_limits(self):
        p = problem(self.courses)
        self.assertEqual(ids(p, earliest=600), [frozenset("14")])
        self.assertEqual(ids(p, latest=700), [frozenset("23")])
        self.assertEqual(ids(p, days_off=[1]), [frozenset("14")])
        self.assertEqual(ids(p, blocks=[{"day": 0, "start": 840, "end": 845}]), [frozenset("23")])

    def test_minimum_break_is_symmetric(self):
        courses = {"AA001": [plain("1", "AA001", begin="1000", end="1050")],
                   "BB001": [plain("2", "BB001", begin="1100", end="1150")]}
        for order in (courses, dict(reversed(courses.items()))):
            self.assertEqual(len(ids(problem(order), min_break=10)), 1)
            self.assertEqual(ids(problem(order), min_break=15), [])

    def test_lunch(self):
        courses = {"CS111": [plain("1", "CS111", "M", "1100", "1220")], "MATH031": [plain("2", "MATH031", "M", "1230", "1400")]}
        self.assertEqual(ids(problem(courses), lunch=True), [])
        self.assertEqual(len(ids(problem(courses))), 1)
        courses["MATH031"] = [plain("2", "MATH031", "M", "1250", "1400")]
        self.assertEqual(len(ids(problem(courses), lunch=True)), 1)

    def test_part_of_term_sessions_can_share_a_time(self):
        first = section("1", code="CS111", link=None, meetings=[meeting(start="06/21/2027", finish="07/24/2027")])
        second = section("2", code="MATH031", link=None, meetings=[meeting(start="07/26/2027", finish="08/28/2027")])
        overlapping = section("3", code="MATH031", link=None, meetings=[meeting(start="07/12/2027", finish="08/28/2027")])
        self.assertEqual(ids(problem({"CS111": [first], "MATH031": [second, overlapping]})), [frozenset("12")])
        blocked = [{"day": 0, "start": 600, "end": 650}]
        self.assertEqual(ids(problem({"CS111": [first], "MATH031": [second]}), blocks=blocked), [])

    def test_optional_courses(self):
        self.courses["PHYS002A"] = [plain("5", "PHYS002A", "TR", "1500", "1620")]
        choices = [CourseChoice(code=c, required=False) for c in ("MATH031", "PHYS002A")]
        p = problem(self.courses, choices)
        self.assertTrue(all(len(s) == 2 for s in ids(p, optional_count=1)))
        self.assertTrue(all(len(s) == 3 for s in ids(p)))
        self.assertEqual({len(s) for s in ids(p, max_units=8)}, {1, 2})
        self.assertEqual({len(s) for s in ids(p, min_units=12)}, {3})

    def test_units_limit(self):
        self.assertEqual(ids(problem(self.courses), max_units=7), [])
        self.assertEqual(len(ids(problem(self.courses), min_units=8, max_units=8)), 3)

    def test_locked_banned_and_enrolled(self):
        self.assertEqual(ids(problem(self.courses, [CourseChoice(code="MATH031", locked=["10003"])])), [frozenset("23")])
        self.assertEqual(ids(problem(self.courses, [CourseChoice(code="MATH031", banned=["10004"])])), [frozenset("23")])
        full = plain("9", "CS111", enrolled=30, waitCapacity=0, waitAvailable=0)
        courses = {"CS111": [full, *self.courses["CS111"]]}
        self.assertNotIn(frozenset("9"), ids(problem(courses)))
        self.assertEqual(ids(problem(courses, [CourseChoice(code="CS111", enrolled=["10009"])])), [frozenset("9")])

    def test_locks_apply_per_activity_and_ignore_cancelled_crns(self):
        sections = [section("1"), section("2", link="D1", kind="Discussion", meetings=[meeting("T")]),
                    section("3", link="D1", kind="Discussion", meetings=[meeting("R")])]
        either = CourseChoice(code="CS111", locked=["10002", "10003"])
        self.assertEqual(len(ids(problem({"CS111": sections}, [either]))), 2)
        gone = CourseChoice(code="CS111", locked=["99999"])
        self.assertEqual(len(ids(problem({"CS111": sections}, [gone]))), 2)

    def test_seat_modes(self):
        waiting = plain("1", "CS111", enrolled=30)
        full = plain("2", "CS111", "TR", enrolled=30, waitCapacity=0, waitAvailable=0)
        p = problem({"CS111": [waiting, full]})
        self.assertEqual(ids(p), [])
        self.assertEqual(ids(p, seats="waitlist"), [frozenset("1")])
        self.assertEqual(ids(p, seats="any")[0], frozenset("1"))

    def test_delivery(self):
        online = plain("1", "CS111", instructionalMethodDescription="Online")
        p = problem({"CS111": [online, plain("2", "CS111")]})
        self.assertEqual(ids(p, delivery="online"), [frozenset("1")])
        self.assertEqual(ids(p, delivery="in_person"), [frozenset("2")])

    def test_final_conflicts(self):
        # Departmental finals share one slot even when lectures do not overlap.
        courses = {"CHEM001A": [plain("1", "CHEM001A", "TR", "0930", "1050")], "CHEM001B": [plain("2", "CHEM001B")]}
        p = problem(courses, matrix=parse_matrix(FINALS))
        self.assertEqual(ids(p), [])
        self.assertEqual(len(ids(p, avoid_final_conflicts=False)), 1)

    def test_same_time_sections_collapse_to_the_safest(self):
        sections = [section("1"), section("2", link="D1", kind="Discussion", meetings=[meeting("T")], enrolled=29),
                    section("3", link="D1", kind="Discussion", meetings=[meeting("T")])]
        (_, (option,)), = problem({"CS111": sections}).solve(Preferences(), Weights(), 10)[0]
        self.assertEqual((option.crns, option.alternates), (["10001", "10003"], [["10001", "10002"]]))

    def test_unknown_times_never_conflict(self):
        courses = {"CS111": [section("1", link=None, meetings=[])], "MATH031": [plain("2", "MATH031")]}
        self.assertEqual(len(ids(problem(courses))), 1)


class Ranking(unittest.TestCase):
    def top(self, sections, metric, ratings=None):
        weights = Weights(**{m: 0 for m in engine.METRICS} | {metric: 1})
        return ids(problem({"CS111": sections}, ratings=ratings), weights)[0]

    def test_each_metric(self):
        early, late = plain("1", "CS111", begin="0800", end="0850"), plain("2", "CS111", begin="1500", end="1550")
        self.assertEqual(self.top([early, late], "early_end"), frozenset("1"))
        self.assertEqual(self.top([early, late], "late_start"), frozenset("2"))
        self.assertEqual(self.top([early, plain("3", "CS111", "M", "0800", "1050")], "few_days"), frozenset("3"))
        scarce = plain("4", "CS111", begin="0900", end="0950", enrolled=29)
        self.assertEqual(self.top([scarce, late], "seats"), frozenset("2"))
        gappy = section("5", link=None, meetings=[meeting("M", "0800", "0850"), meeting("M", "1500", "1550")])
        self.assertEqual(self.top([gappy, late], "few_gaps"), frozenset("2"))

    def test_professors_weigh_reviews_and_unrated_is_neutral(self):
        a, b, c = (plain(n, "CS111", begin=f"{9 + i:02}00", end=f"{9 + i:02}50", teacher=t)
                   for i, (n, t) in enumerate((("1", "One, Review"), ("2", "Well, Known"), ("3", "Un, Rated"))))
        ratings = {"one, review": (5, 1), "well, known": (4.6, 200)}
        self.assertEqual(self.top([a, b, c], "professors", ratings), frozenset("2"))
        self.assertEqual(self.top([c, plain("4", "CS111", "TR", teacher="Bad, Prof")], "professors",
                                  {"bad, prof": (1.2, 80)}), frozenset("3"))

    def test_instructor_counted_once(self):
        options = [engine.make_option("CS111", (section("1", teacher="Ada, B"), section("2", link="D1", teacher="Ada, B",
                   meetings=[meeting("T")])), engine.TermTime([]), CourseChoice(code="CS111"), None, {"ada, b": (4, 10)})]
        self.assertEqual(engine.measure(options)["rated"], 1)

    def test_zero_weights(self):
        self.assertEqual(engine.score(engine.measure([]), Weights(**{m: 0 for m in engine.METRICS}))[0], 0)

    def test_tight_transitions(self):
        options = [engine.make_option(c, (section(n, code=c, link=None, meetings=[meeting("M", b, e, place)]),),
                                      engine.TermTime([]), CourseChoice(code=c), None, {})
                   for n, c, b, e, place in (("1", "CS111", "1000", "1050", "CHUNG"), ("2", "MATH031", "1100", "1150", "SKYE"))]
        self.assertEqual(tight_transitions(options), [{"day": 0, "from": "CHUNG Hall", "to": "SKYE Hall", "minutes": 10}])
        facts = schedule_json(0.5, options, {"CS111": 0, "MATH031": 0}, Weights())
        self.assertEqual((facts["id"], facts["score"], facts["facts"]["gap"]), ("10001-10002", 50.0, 10))


class LargeSearches(unittest.TestCase):
    def lab_course(self, code, rng, base):
        sections = [section(str(base), code=code, meetings=[meeting("MWF", f"{8 + base // 100 % 10:02}00", f"{8 + base // 100 % 10:02}50")])]
        for i in range(12):
            for j, (kind, link) in enumerate((("Discussion", "D1"), ("Laboratory", "B1"))):
                hour = rng.randint(8, 18)
                length = 1 if j == 0 else 2
                sections.append(section(str(base + 1 + i * 2 + j), code=code, kind=kind, link=link, meetings=[
                    meeting(rng.choice("MTWRF"), f"{hour:02}00", f"{hour + length:02}50")]))
        return sections

    def test_six_lab_courses_finish_quickly_with_valid_schedules(self):
        rng = random.Random(7)
        codes = ["CHEM001A", "BIOL005A", "PHYS040A", "CS010A", "MATH009A", "ENGR001"]
        p = problem({c: self.lab_course(c, rng, 100 * (i + 1) + 10000) for i, c in enumerate(codes)})
        started = time.monotonic()
        results, complete, total = p.solve(Preferences(), Weights(), 60)
        self.assertLess(time.monotonic() - started, 8)
        self.assertEqual((len(results), complete), (60, False))
        self.assertGreater(total, 60)
        for _, options in results:
            self.assertEqual(len(options), 6)
            mask = 0
            for option in options:
                self.assertFalse(mask & option.mask)
                mask |= option.mask

    def test_beam_matches_exact_on_a_small_search(self):
        rng = random.Random(3)
        p = problem({c: self.lab_course(c, rng, 100 * (i + 1) + 10000) for i, c in enumerate(["CHEM001A", "BIOL005A"])})
        groups, _ = p.groups(Preferences())
        groups = list(groups.values())
        deadline = time.monotonic() + 20
        best = engine.exact(groups, Preferences(), Weights(), 5, deadline)[0]
        beam = engine.beam(groups, Preferences(), Weights(), 5, deadline)[0]
        self.assertAlmostEqual(best[0][0], beam[0][0], places=6)

    def test_beam_falls_back_to_any_feasible_schedule(self):
        rng = random.Random(1)
        p = problem({c: self.lab_course(c, rng, 100 * (i + 1) + 10000) for i, c in enumerate(["CHEM001A", "BIOL005A", "PHYS040A"])})
        groups = list(p.groups(Preferences())[0].values())
        original = engine.BEAM_CANDIDATES, engine.BEAM_WIDTH
        engine.BEAM_CANDIDATES, engine.BEAM_WIDTH = 1, 4
        try:
            found, complete, _ = engine.beam(groups, Preferences(), Weights(), 5, time.monotonic() + 5)
        finally:
            engine.BEAM_CANDIDATES, engine.BEAM_WIDTH = original
        self.assertTrue(found)
        self.assertFalse(complete)


class Diagnosis(unittest.TestCase):
    def test_reasons_and_verified_fixes(self):
        p = problem({"CS111": [plain("1", "CS111", begin="0800", end="0850")], "MATH031": [plain("2", "MATH031", "TR")]})
        result = p.diagnose(Preferences(earliest=600))
        self.assertIn("CS111: Its only option is ruled out (1 start too early).", result["messages"])
        patches = [f["patch"] for f in result["fixes"]]
        self.assertIn({"preferences": {"earliest": None}}, patches)
        self.assertIn({"remove": "CS111"}, patches)
        self.assertNotIn({"remove": "MATH031"}, patches)
        self.assertEqual(result["fixes"][0]["label"], "Allow classes before 10:00 AM")

    def test_pairwise_conflict(self):
        p = problem({"CS111": [plain("1", "CS111")], "MATH031": [plain("2", "MATH031")]})
        result = p.diagnose(Preferences())
        self.assertIn("CS111 and MATH031 overlap in every remaining combination.", result["messages"])
        self.assertEqual([f["patch"] for f in result["fixes"]], [{"remove": "CS111"}, {"remove": "MATH031"}])

    def test_finals_only_conflict_is_named(self):
        p = problem({"CHEM001A": [plain("1", "CHEM001A", "TR", "0930", "1050")], "CHEM001B": [plain("2", "CHEM001B")]},
                    matrix=parse_matrix(FINALS))
        result = p.diagnose(Preferences())
        self.assertIn("CHEM001A and CHEM001B always have overlapping finals.", result["messages"])
        self.assertIn({"preferences": {"avoid_final_conflicts": False}}, [f["patch"] for f in result["fixes"]])

    def test_prefers_the_gentlest_seat_fix(self):
        p = problem({"CS111": [plain("1", "CS111", enrolled=30)]})
        self.assertEqual([f["patch"] for f in p.diagnose(Preferences())["fixes"]], [{"preferences": {"seats": "waitlist"}}])

    def test_combined_fix_is_minimal(self):
        p = problem({"CS111": [plain("1", "CS111", begin="0800", end="0850", enrolled=30)]})
        fixes = p.diagnose(Preferences(earliest=600, latest=1200, days_off=[6]))["fixes"]
        self.assertEqual(fixes[0]["patch"]["preferences"].keys(), {"seats", "earliest"})

    def test_unlock(self):
        p = problem({"CS111": [plain("1", "CS111"), plain("2", "CS111", "TR")]}, [CourseChoice(code="CS111", locked=["10001"])])
        self.assertIn({"unlock": "CS111"}, [f["patch"] for f in p.diagnose(Preferences(days_off=[0]))["fixes"]])
