import time
from unittest.mock import patch

from support import TERM, DatabaseTest, meeting, reserved, row
from app import catalog
from app.cache import put
from app.models import CatalogCourse, Section
from app.routes.courses import past_terms


class Courses(DatabaseTest):
    def test_shape(self):
        self.offerings = [row(teacher="Ada, B"), row("2", link="D1", kind="Discussion", meetings=[meeting("T")])]
        course = self.courses("cs 111")["courses"][0]
        self.assertEqual((course["code"], course["title"], course["units"], course["missing"]),
                         ("CS111", "Discrete & Structures", [4, 4], False))
        self.assertEqual(course["bundles"], [["12345", "2"]])
        section = course["sections"][0]
        self.assertEqual((section["status"], section["usable"], section["instructors"]), ("open", 20, ["Ada, B"]))
        self.assertEqual(section["meetings"][0]["days"], [0, 2, 4])
        self.assertEqual((section["meetings"][0]["start"], section["meetings"][0]["end"]), (600, 650))

    def test_missing_course_does_not_break_others(self):
        self.offerings = [row()]
        data = self.courses("CS111", "CS999")["courses"]
        self.assertEqual([c["missing"] for c in data], [False, True])

    def test_reserved_view(self):
        self.offerings = [row(reservedSeatSummary=reserved())]
        s = self.courses("CS111")["courses"][0]["sections"][0]
        self.assertEqual((s["status"], s["status_reserved"], s["usable"], s["usable_reserved"]),
                         ("reserved_only", "open", 0, 20))

    def test_offline_uses_saved_data_and_says_so(self):
        self.offerings = [row()]
        self.courses("CS111")
        self.db.query(Section).one().availability_updated_at = time.time() - 900
        self.db.commit()
        self.banner.search_courses.side_effect = RuntimeError("down")
        with patch.dict("app.ingestion.ingest._fetched", clear=True):
            data = self.courses("CS111")
            self.assertTrue(data["warnings"])
            self.assertTrue(data["courses"][0]["sections"][0]["stale"])
            self.assertIn("unavailable", self.courses("MATH031", expect=503)["detail"])

    def test_trend(self):
        for enrolled in (10, 16):
            self.offerings = [row(enrolled=enrolled)]
            with patch.dict("app.ingestion.ingest._fetched", clear=True):
                self.courses("CS111", refresh=True)
                section = self.db.query(Section).one()
                section.availability_updated_at = time.time() - 30
                self.db.commit()
        self.assertEqual(self.courses("CS111")["courses"][0]["sections"][0]["trend"]["delta"], -6)
        series = self.client.get("/api/history", params={"term": TERM, "code": "cs111"}).json()["series"]
        self.assertEqual([p[1] for p in series["12345"]], [10, 16])

    def test_validation_is_readable(self):
        self.assertIn("doesn't look like a course code", self.courses("hello", expect=422)["detail"])
        self.assertEqual(self.client.post("/api/courses", json={"term": "x", "codes": ["CS111"]}).status_code, 422)

    def test_professor_lookup_failure_is_a_warning(self):
        self.offerings = [row(teacher="Ada, B")]
        with patch("app.professors.fetch_rating", return_value={"status": "unavailable"}):
            data = self.client.post("/api/courses", json={"term": TERM, "codes": ["CS111"]}).json()
        self.assertTrue(data["warnings"])
        self.assertIsNone(data["courses"][0]["sections"][0]["rating"]["score"])


class Schedules(DatabaseTest):
    def test_shape_and_manual_rating(self):
        self.offerings = [row(teacher="Ada, B")]
        data = self.schedule("CS111", professor_ratings={"ada, b": 4.5})
        schedule = data["schedules"][0]
        self.assertEqual((schedule["id"], schedule["status"], data["total"], data["complete"], data["diagnosis"]),
                         ("12345", "open", 1, True, None))
        self.assertEqual(schedule["facts"]["rating"], 4.5)
        self.assertEqual(data["sections"]["12345"]["rating"]["source"], "manual")
        self.assertTrue(0 <= schedule["score"] <= 100)

    def test_no_schedules_explains_itself(self):
        self.offerings = [row(), row("2", code="MATH031")]
        data = self.schedule("CS111", "MATH031")
        self.assertEqual(data["schedules"], [])
        self.assertTrue(data["diagnosis"]["messages"] and data["diagnosis"]["fixes"])

    def test_not_offered(self):
        self.offerings = [row()]
        self.assertEqual(self.schedule("CS111", "CS999", expect=404)["detail"], "CS999 is not offered in Winter 2027.")

    def test_cancelled_pin_warns(self):
        self.offerings = [row()]
        data = self.schedule({"code": "CS111", "locked": ["77777"]})
        self.assertIn("77777", data["warnings"][0])
        self.assertEqual(len(data["schedules"]), 1)

    def test_rejects_bad_preferences(self):
        self.schedule("CS111", prefs={"blocks": [{"day": 0, "start": 600, "end": 500}]}, expect=422)
        self.schedule("CS111", "cs 111", expect=422)
        self.schedule("CS111", professor_ratings={"Ada": 9}, expect=422)
        self.schedule("CS111", limit=0, expect=422)

    def test_offline_without_data(self):
        self.banner.search_courses.side_effect = RuntimeError("down")
        self.schedule("CS111", expect=503)


class Lookups(DatabaseTest):
    def add_catalog(self):
        rows = [("CS010A", "Intro to Programming"), ("CS100", "Software Construction"), ("MATH031", "Applied Linear Algebra")]
        self.db.add_all(CatalogCourse(term_code=TERM, code=c, title=t, units=4, primary_sections=1, seats=5) for c, t in rows)
        put(self.db, f"catalog:{TERM}", {})

    def search(self, q):
        data = self.client.get("/api/search", params={"term": TERM, "q": q}).json()
        return [r["code"] for r in data["results"]], data["catalog"]

    def test_search_by_code_and_title(self):
        self.add_catalog()
        self.assertEqual(self.search("cs 10a"), (["CS010A"], "ready"))
        self.assertEqual(self.search("cs10")[0], ["CS010A", "CS100"])
        self.assertEqual(self.search("CS")[0], ["CS010A", "CS100"])
        self.assertEqual(self.search("linear algebra")[0], ["MATH031"])
        self.assertEqual(self.search("zzz")[0], [])

    def test_search_before_the_catalog_is_ready(self):
        self.banner.lookup.return_value = [{"code": "CS111", "description": "CS111 Computer Science"}]
        self.assertEqual(self.search("cs 111"), (["CS111"], "loading"))

    def test_catalog_summary_counts_lectures(self):
        summary = catalog.summarize([row(), row("2", kind="Discussion", link="D1", enrolled=29)])
        self.assertEqual((summary["CS111"]["seats"], summary["CS111"]["title"]), (20, "Discrete & Structures"))

    def test_terms(self):
        self.banner.lookup.return_value = [{"code": "202710", "description": "Winter 2027"},
                                           {"code": "202640", "description": "Fall 2026 (View Only)"}]
        data = self.client.get("/api/terms").json()
        self.assertEqual((data["default"], data["stale"], data["terms"][1]["view_only"]), ("202710", False, True))

    def test_terms_offline(self):
        self.banner.lookup.side_effect = RuntimeError("down")
        data = self.client.get("/api/terms").json()
        self.assertTrue(data["stale"] and data["terms"])

    def test_past_terms_skip_summer(self):
        terms = [{"code": c} for c in ("202710", "202640", "202630", "202620", "202610", "202540")]
        self.assertEqual(past_terms(terms, "202710", 3), ["202640", "202620", "202610"])
        self.assertEqual(past_terms(terms + [{"code": "202530"}], "202630"), ["202530"])

    def test_past_demand(self):
        put(self.db, "terms", [{"code": "202640", "label": "Fall 2026", "view_only": True}])
        self.offerings = [row(term="202640", teacher="Ada, B"), row("2", term="202640", kind="Discussion", link="D1", waitCount=3)]
        data = self.client.get("/api/past", params={"term": TERM, "code": "CS111"}).json()["past"]
        self.assertEqual(data, [dict(term="202640", label="Fall 2026", enrolled=10, capacity=30, waiting=3, instructors=["Ada, B"])])

    def test_section_details_are_cached(self):
        self.banner.section_details.return_value = {"description": "d"}
        for _ in range(2):
            self.assertEqual(self.client.get(f"/api/section/{TERM}/12345").json(), {"description": "d"})
        self.banner.section_details.assert_called_once()


class Explore(DatabaseTest):
    def explore(self, expect=200, **body):
        response = self.client.post("/api/explore", json=dict(term=TERM, **body))
        self.assertEqual(response.status_code, expect, response.text)
        return response.json()

    def setUp(self):
        super().setUp()
        self.banner.search.return_value = [
            row("1"), row("2", code="MATH031", link=None, meetings=[meeting("TR")]),
            row("3", code="PHYS002A", link=None, enrolled=30)]

    def test_fits_around_kept_classes(self):
        self.offerings = [row("90009", code="ENGL001A", link=None)]
        self.courses("ENGL001A")
        data = self.explore(subject="CS", keep=["90009"])["courses"]
        self.assertEqual([(c["code"], c["fits"], c["total"], c["best"]) for c in data],
                         [("MATH031", 1, 1, ["2"]), ("CS111", 0, 1, [])])

    def test_full_courses_are_optional(self):
        self.assertIn("PHYS002A", [c["code"] for c in self.explore(subject="CS", open_only=False)["courses"]])

    def test_preferences_apply(self):
        data = self.explore(attribute="BNET", preferences={"days_off": [0]})["courses"]
        self.assertEqual({c["code"]: c["fits"] for c in data}, {"MATH031": 1, "CS111": 0})

    def test_filtered_results_never_remove_sections(self):
        self.offerings = [row("1"), row("5", link="L2", meetings=[meeting("F")])]
        self.courses("CS111")
        self.explore(subject="CS")
        self.assertEqual(self.db.query(Section).filter(Section.crn == "5").count(), 1)

    def test_needs_a_filter(self):
        self.assertIn("Choose a subject", self.explore(expect=422)["detail"])
        self.assertIn("still loading", self.explore(expect=422, query="music")["detail"])

    def test_text_query_uses_titles(self):
        self.db.add(CatalogCourse(term_code=TERM, code="CS111", title="Discrete", units=4, primary_sections=1, seats=1))
        put(self.db, f"catalog:{TERM}", {})
        self.assertEqual([c["code"] for c in self.explore(query="discrete")["courses"]], ["CS111"])
        self.assertEqual(self.banner.search.call_args.kwargs, {"txt_subjectcoursecombo": "CS111"})
