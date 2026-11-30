import time
from unittest.mock import patch

from sqlalchemy import create_engine, inspect, text
import unittest

from support import TERM, DatabaseTest, meeting, reserved, row
from app.database import initialize_database
from app.ingestion.ingest import ingest_courses, refresh_courses
from app.models import Meeting, Section, SeatEvent, SeatSnapshot, Watch
from app.watcher import Watcher, save_settings


class Ingest(DatabaseTest):
    def ingest(self, *rows):
        self.offerings = list(rows)
        return [e.kind for e in ingest_courses(self.db, ["CS111"], TERM)]

    def section(self):
        self.db.expire_all()
        return self.db.query(Section).filter_by(crn="12345").one()

    def test_update_in_place_without_duplicates(self):
        self.ingest(row())
        first = self.section().id
        self.ingest(row(enrolled=25))
        self.assertEqual((self.section().id, self.section().enrollment), (first, 25))
        self.assertEqual((self.db.query(Section).count(), self.db.query(Meeting).count()), (1, 1))

    def test_other_terms_are_untouched(self):
        self.offerings = [row(), row(term="202640")]
        ingest_courses(self.db, ["CS111"], TERM)
        ingest_courses(self.db, ["CS111"], "202640")
        self.ingest(row(term="202640"))
        self.assertEqual([s.term_code for s in self.db.query(Section)], ["202640"])

    def test_history_only_grows_when_counts_change(self):
        for enrolled in (10, 10, 11):
            self.ingest(row(enrolled=enrolled))
        self.assertEqual([s.open_seats for s in self.db.query(SeatSnapshot).order_by(SeatSnapshot.id)], [20, 19])

    def test_seat_events(self):
        self.assertEqual(self.ingest(row(enrolled=20)), [])
        self.assertEqual(self.ingest(row(enrolled=27)), ["almost_full"])
        self.assertEqual(self.ingest(row(enrolled=30, waitCount=4, waitAvailable=6)), ["filled"])
        self.assertEqual(self.ingest(row(enrolled=30, waitCount=2, waitAvailable=8)), ["waitlist_moved"])
        self.assertEqual(self.ingest(row(enrolled=30, waitCount=10, waitAvailable=0)), ["waitlist_full"])
        self.assertEqual(self.ingest(row(enrolled=30, waitCount=9, waitAvailable=1)), ["waitlist_opened", "waitlist_moved"])
        self.assertEqual(self.ingest(row(enrolled=29, waitCount=0)), ["opened"])

    def test_reserved_instructor_and_meeting_events(self):
        self.ingest(row(reservedSeatSummary=reserved(reserved=0)))
        self.assertEqual(self.ingest(row(reservedSeatSummary=reserved(reserved=3))), ["reserved_opened"])
        self.assertEqual(self.ingest(row(reservedSeatSummary=reserved(reserved=3), teacher="Ada, B")), ["instructor"])
        moved = row(reservedSeatSummary=reserved(reserved=3), teacher="Ada, B", meetings=[meeting("TR")])
        self.assertEqual(self.ingest(moved), ["meeting"])

    def test_removed_section_is_cancelled(self):
        self.ingest(row(), row("2"))
        self.assertEqual(self.ingest(row("2")), ["cancelled"])
        self.assertEqual(self.db.query(Section).count(), 1)

    def test_one_empty_answer_never_wipes_a_course(self):
        self.ingest(row())
        answers = iter([[], [row()]])
        self.banner.search_courses.side_effect = lambda codes, term: next(answers)
        self.assertEqual(list(ingest_courses(self.db, ["CS111"], TERM)), [])
        self.banner.reset.assert_called_once()
        self.assertEqual(self.db.query(Section).count(), 1)
        answers = iter([[], []])
        self.assertEqual([e.kind for e in ingest_courses(self.db, ["CS111"], TERM)], ["cancelled"])

    def test_refresh_is_rate_limited(self):
        self.offerings = [row()]
        for force in (False, False, True):
            refresh_courses(self.db, ["CS111"], TERM, force)
        self.assertEqual(self.banner.search_courses.call_count, 1)
        section = self.section()
        section.availability_updated_at = time.time() - 60
        self.db.commit()
        with patch.dict("app.ingestion.ingest._fetched", clear=True):
            refresh_courses(self.db, ["CS111"], TERM)
            self.assertEqual(self.banner.search_courses.call_count, 1)
            refresh_courses(self.db, ["CS111"], TERM, force=True)
        self.assertEqual(self.banner.search_courses.call_count, 2)

    def test_courses_not_offered_are_not_requested_again_immediately(self):
        refresh_courses(self.db, ["CS999"], TERM)
        refresh_courses(self.db, ["CS999"], TERM)
        self.assertEqual(self.banner.search_courses.call_count, 1)


class Watching(DatabaseTest):
    def setUp(self):
        super().setUp()
        self.offerings = [row(enrolled=30)]
        self.courses("CS111")
        self.watcher = Watcher(self.sessions)
        self.client.post("/api/watches", json={"term": TERM, "crns": ["12345"]})

    def test_polls_and_notifies_only_without_an_open_tab(self):
        save_settings(self.db, desktop_notifications=True)
        with patch("app.watcher.notify") as notify:
            self.offerings = [row(enrolled=29)]
            self.watcher.poll(self.db)
            notify.assert_called_once_with("CS111 Lecture 001", "1 open seat (CRN 12345)")
            self.watcher.browser_seen = time.time()
            self.offerings = [row(enrolled=30)]
            self.watcher.poll(self.db)
            self.assertEqual(notify.call_count, 1)
        self.assertIsNotNone(self.watcher.last_poll)

    def test_notifications_are_off_by_default_and_only_for_watched(self):
        with patch("app.watcher.notify") as notify:
            self.offerings = [row(enrolled=29)]
            self.watcher.poll(self.db)
            save_settings(self.db, desktop_notifications=True)
            self.offerings = [row(enrolled=29), row("99999")]
            self.watcher.poll(self.db)
            self.offerings = [row(enrolled=29), row("99999", enrolled=30)]
            self.watcher.poll(self.db)
            notify.assert_not_called()

    def test_failures_back_off_and_recover(self):
        good = self.banner.search_courses.side_effect
        self.banner.search_courses.side_effect = RuntimeError("down")
        for _ in range(3):
            self.watcher.poll(self.db)
        self.assertEqual(self.watcher.delay(60), 480)
        self.assertIn("Retrying", self.watcher.error)
        self.watcher.failures = 8
        self.assertEqual(self.watcher.delay(60), 600)
        self.banner.search_courses.side_effect = good
        self.watcher.poll(self.db)
        self.assertEqual((self.watcher.delay(60), self.watcher.error), (60, None))

    def test_watch_endpoints(self):
        listing = self.client.get("/api/watches", params={"term": TERM}).json()
        self.assertEqual(listing["watches"], ["12345"])
        self.assertTrue(listing["sections"][0]["watched"])
        self.client.post("/api/watches", json={"term": TERM, "crns": ["12345"]})
        self.assertEqual(self.db.query(Watch).count(), 1)
        self.assertEqual(self.client.post("/api/watches", json={"term": TERM, "crns": ["77777"]}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/watches/{TERM}/12345").json()["watches"], [])

    def test_events_endpoint(self):
        self.offerings = [row(enrolled=29)]
        self.watcher.poll(self.db)
        data = self.client.get("/api/events", params={"term": TERM}).json()
        self.assertEqual([(e["kind"], e["watched"]) for e in data["events"]], [("opened", True)])
        later = self.client.get("/api/events", params={"term": TERM, "after": data["latest_id"]}).json()
        self.assertEqual((later["events"], later["latest_id"]), ([], data["latest_id"]))

    def test_settings(self):
        status = self.client.put("/api/settings", json={"interval": 90}).json()
        self.assertEqual((status["interval"], status["watching"], status["desktop_notifications"]), (90, 1, False))
        self.assertEqual(self.client.put("/api/settings", json={"interval": 5}).status_code, 422)


class Migration(unittest.TestCase):
    def test_old_database_is_upgraded_without_losing_rows(self):
        engine = create_engine("sqlite://")
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE sections (id INTEGER PRIMARY KEY, crn TEXT)"))
            connection.execute(text("CREATE TABLE meetings (id INTEGER PRIMARY KEY)"))
            connection.execute(text("INSERT INTO sections VALUES (1, '12345')"))
        initialize_database(engine)
        initialize_database(engine)
        columns = {c["name"] for c in inspect(engine).get_columns("sections")}
        self.assertLessEqual({"reservedSeatSummary", "instructors", "units_low", "online"}, columns)
        self.assertIn("start_date", {c["name"] for c in inspect(engine).get_columns("meetings")})
        with engine.connect() as connection:
            self.assertEqual(connection.execute(text("SELECT crn, instructors FROM sections")).one(), ("12345", None))
        engine.dispose()
