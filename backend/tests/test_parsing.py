import unittest
from datetime import date
from unittest.mock import patch

from support import TERM, meeting, row, section
from app.finals import final_for, is_primary, parse_matrix
from app.ingestion.utils import normalize_course_code
from app.scraper.client import BannerClient, UpstreamError, clean_detail
from app.scheduler.bundles import all_bundles
from app.terms import parse_terms, upcoming_term

FINALS = """
<h4>Winter 2027</h4>
<table><tr><th>Class</th><th>Day</th><th>Time</th></tr>
<tr><td>CHEM 001A, CHEM 001B, 001C</td><td>Wednesday, March 17</td><td>11:30 a.m. - 2:30 p.m.</td></tr>
<tr><td>INTRO FOREIGN LANGUAGES Numbered 25 and below</td><td>Tuesday, March 16</td><td>3:00 p.m. - 6:00 p.m.</td></tr>
<tr><td>CHEM 08LA</td><td>Held in class during 10th week</td><td>Contact the department</td></tr></table>
<table><tr><td></td><td>If the course meets</td><td>Then</td></tr>
<tr><td>MWF</td><td>10:00 a.m. - 10:50 a.m.</td><td>Tuesday, March 16, 7:00 p.m. - 10:00 p.m.</td></tr>
<tr><td>TR</td><td>9:30 a.m. - 10:50 a.m.</td><td>Tuesday, March 16, 11:30 a.m - 2:30 p.m.</td></tr>
<tr><td>MF</td><td>9:30 a.m. - 10:50 a.m.; 8:00 a.m. - 9:20 a.m.</td><td>Wednesday, March 17, 8:00 a.m. - 11:00 a.m.</td></tr></table>
"""


class Finals(unittest.TestCase):
    def setUp(self):
        self.matrix = parse_matrix(FINALS)

    def final(self, code="CS111", **kwargs):
        return final_for(section(code=code, **kwargs), code, self.matrix)

    def test_pattern_lookup(self):
        self.assertEqual(self.final(), dict(date="2027-03-16", start=1140, end=1320, source="matrix"))
        self.assertEqual(self.final(meetings=[meeting("TR", "0930", "1050")])["start"], 690)

    def test_split_time_pattern(self):
        split = [meeting("M", "0930", "1050"), meeting("F", "0800", "0920")]
        self.assertEqual(self.final(meetings=split)["date"], "2027-03-17")

    def test_departmental_and_language_finals_override_the_pattern(self):
        self.assertEqual(self.final("CHEM001C")["start"], 690)
        self.assertEqual(self.final("SPN002")["start"], 900)
        self.assertEqual(self.final("SPN101A")["source"], "matrix")

    def test_unknown_patterns_stay_unknown(self):
        self.assertIsNone(self.final(meetings=[meeting("MTWR")]))
        self.assertIsNone(self.final(meetings=[]))
        self.assertIsNone(final_for(section(term="202720"), "CS111", self.matrix))
        self.assertIsNone(final_for(section(), "CS111", None))

    def test_only_lectures_have_finals(self):
        self.assertIsNone(self.final(kind="Discussion", link="D1"))
        self.assertTrue(is_primary(section(link=None)))
        self.assertFalse(is_primary(section(link=None, kind="Research")))

    def test_unreadable_page_is_an_error(self):
        with self.assertRaises(ValueError):
            parse_matrix("<h4>Nothing</h4>")


class CourseCodes(unittest.TestCase):
    def test_common_spellings(self):
        for typed, code in {"cs 111": "CS111", "cs-10a": "CS010A", "CS010A": "CS010A", "math 9hc": "MATH09HC",
                            "chem01la": "CHEM01LA", "bch 110hb": "BCH110HB", "cs 5": "CS005"}.items():
            self.assertEqual(normalize_course_code(typed), code)

    def test_nonsense(self):
        for typed in ("", "hello", "111", "CS111;DROP", "CS 1111"):
            with self.assertRaises(ValueError):
                normalize_course_code(typed)


class Sections(unittest.TestCase):
    def test_details(self):
        s = section(kind="Seminar  ", faculty=[
            {"displayName": "Second, Person", "primaryIndicator": False},
            {"displayName": "First, Person", "primaryIndicator": True}])
        self.assertEqual((s.title, s.scheduleTypeDescription), ("Discrete & Structures", "Seminar"))
        self.assertEqual((s.instructor, s.instructors), ("First, Person", ["First, Person", "Second, Person"]))
        self.assertEqual((s.units_low, s.units_high), (4, 4))
        self.assertEqual(s.meetings[0].start_date, date(2027, 1, 4))

    def test_variable_units_and_online(self):
        s = section(creditHours=None, creditHourLow=1, creditHourHigh=5, creditHourIndicator="TO",
                    instructionalMethodDescription="Online")
        self.assertEqual((s.units_low, s.units_high, s.online), (1, 5, True))

    def test_bundles_pair_linked_groups_and_skip_internal_conflicts(self):
        lecture = section("1")
        clash = section("2", link="D1", kind="Discussion")
        fine = section("3", link="D1", kind="Discussion", meetings=[meeting("T")])
        other_group = section("4", link="L2", meetings=[meeting("R")])
        found = [[s.crn for s in b] for b in all_bundles([lecture, clash, fine, other_group])]
        self.assertEqual(found, [["1", "3"], ["4"]])


class Upstream(unittest.TestCase):
    def test_term_labels(self):
        self.assertEqual(parse_terms([{"code": "202640", "description": "Fall 2026 (View Only)"}]),
                         [{"code": "202640", "label": "Fall 2026", "view_only": True}])
        self.assertEqual([upcoming_term(date(2026, m, 1)) for m in (1, 3, 6, 11)],
                         ["202610", "202620", "202640", "202710"])

    def test_prerequisites_are_readable(self):
        html = "<h3>Catalog Prerequisites</h3>Prerequisites:CS111<br/>( <br/>Course or Test: Computer Science 011" \
               "<br/>Minimum Grade of D-<br/>May not be taken concurrently. )"
        self.assertEqual(clean_detail("prerequisites", html), "(Computer Science 011 with D- or better)")
        self.assertIsNone(clean_detail("fees", "No fee information available."))

    def client(self, pages):
        client = BannerClient()
        client._prepare = lambda term: None
        replies = iter(pages)

        class Reply:
            def __init__(self, data): self.data = data
            def json(self): return self.data
        client._request = lambda *a, **k: Reply(next(replies))
        return client

    def test_pages_are_joined(self):
        client = self.client([{"success": True, "totalCount": 2, "data": [1]}, {"success": True, "totalCount": 2, "data": [2]}])
        self.assertEqual(client.search(TERM), [1, 2])

    def test_empty_result_is_valid_but_incomplete_pages_are_not(self):
        self.assertEqual(self.client([{"success": True, "totalCount": 0, "data": None}]).search(TERM), [])
        broken = {"success": True, "totalCount": 2, "data": None}
        with self.assertRaises(UpstreamError):
            self.client([broken, broken]).search(TERM)
        self.assertEqual(self.client([broken, {"success": True, "totalCount": 1, "data": [1]}]).search(TERM), [1])
