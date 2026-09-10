import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from sqlalchemy import create_engine, inspect, text

import test_local_app
from app.availability import seat_details
from app.database import initialize_database
from app.ingestion.ingest import ingest_subject
from app.models import Section, Meeting
from app.scheduler.bundles import build_bundles
from app.scraper.parser import parse_section


def payload(crn='12345', **changes):
    data = dict(courseReferenceNumber=crn, term='202640', sequenceNumber='001',
                scheduleTypeDescription='Lecture', linkIdentifier='L1',
                maximumEnrollment=30, enrollment=10, seatsAvailable=20,
                faculty=[], meetingsFaculty=[], waitCapacity=10, waitCount=0,
                waitAvailable=10, reservedSeatSummary=None, subject='CS',
                courseNumber='061', courseTitle='Test course', subjectCourse='CS061')
    data.update(changes)
    return data


def reserved(unreserved=0, reserved=20, wait=0):
    return dict(maximumEnrollmentReserved=20, maximumEnrollmentUnreserved=10,
                seatsAvailableReserved=reserved, seatsAvailableUnreserved=unreserved,
                waitAvailableReserved=5, waitCapacityReserved=5,
                waitAvailableUnreserved=wait, waitCapacityUnreserved=10)


class SeatRulesTests(unittest.TestCase):
    def test_reserved_only_is_not_open_or_general_waitlist(self):
        section = parse_section(payload(reservedSeatSummary=reserved()))
        self.assertEqual(seat_details(section)['availability_status'], 'reserved_only')
        course = SimpleNamespace(sections=[section])
        self.assertEqual(build_bundles(course), [])
        self.assertEqual(build_bundles(course, include_waitlist=True), [])
        self.assertEqual(len(build_bundles(course, open_only=False)), 1)

    def test_general_waitlist_is_opt_in(self):
        section = parse_section(payload(reservedSeatSummary=reserved(wait=4)))
        self.assertEqual(seat_details(section)['waitAvailableUnreserved'], 4)
        course = SimpleNamespace(sections=[section])
        self.assertEqual(build_bundles(course), [])
        self.assertEqual(len(build_bundles(course, include_waitlist=True)), 1)

    def test_waitlist_queue_prevents_claiming_open_enrollment(self):
        section = parse_section(payload(waitCount=3, waitAvailable=7))
        self.assertEqual(seat_details(section)['availability_status'], 'waitlist')
        section.waitAvailable = 0
        self.assertEqual(seat_details(section)['availability_status'], 'waitlist_full')

    def test_unknown_reservations_and_stale_counts_fail_closed(self):
        for summary in [{}, {'seatsAvailableUnreserved': '20'}]:
            section = parse_section(payload(reservedSeatSummary=summary))
            self.assertEqual(seat_details(section)['availability_status'], 'unknown')
        section = parse_section(payload())
        section.availability_updated_at = time.time() - 600
        self.assertTrue(seat_details(section)['availability_stale'])
        self.assertEqual(seat_details(section)['availability_status'], 'unknown')

    def test_full_lecture_kept_with_linked_lab_waitlist(self):
        lecture = parse_section(payload(enrollment=30, seatsAvailable=0, waitCapacity=0, waitAvailable=0))
        lab = parse_section(payload('23456', linkIdentifier='B1', enrollment=30, seatsAvailable=0))
        course = SimpleNamespace(sections=[lecture, lab])
        self.assertEqual(build_bundles(course), [])
        self.assertEqual(build_bundles(course, include_waitlist=True), [(lecture, lab)])
        lab.waitAvailable = 0
        self.assertEqual(build_bundles(course, include_waitlist=True), [])


class RefreshTests(unittest.TestCase):
    setUp = test_local_app.LocalAppTests.setUp
    tearDown = test_local_app.LocalAppTests.tearDown
    add_course = test_local_app.LocalAppTests.add_course
    request = test_local_app.LocalAppTests.request

    def test_refresh_updates_existing_crn_and_preserves_other_terms(self):
        self.add_course()
        self.add_course('202630')
        section_id = self.db.query(Section).filter_by(term_code='202640').one().id
        data = payload(enrollment=30, seatsAvailable=0, waitCount=6, waitAvailable=4,
                       reservedSeatSummary=reserved(reserved=0, wait=4))
        with patch('app.ingestion.ingest.BannerClient') as client:
            client.return_value.search_subject.return_value = [data]
            for _ in range(2):
                ingest_subject(self.db, 'CS', '202640')
        self.db.expire_all()
        section = self.db.get(Section, section_id)
        self.assertEqual(section.waitCount, 6)
        self.assertEqual(section.reservedSeatSummary['waitAvailableUnreserved'], 4)
        self.assertEqual(section.seatsAvailable, 0)
        self.assertEqual(len(section.meetings), 0)
        self.assertEqual(self.db.query(Meeting).count(), 1)
        self.assertEqual(self.db.query(Section).count(), 2)
        self.assertEqual(self.db.query(Section).filter_by(term_code='202630').one().seatsAvailable, 20)

    def test_removed_sections_removed_only_from_refreshed_term(self):
        self.add_course()
        self.add_course('202630')
        with patch('app.ingestion.ingest.BannerClient') as client:
            client.return_value.search_subject.return_value = []
            ingest_subject(self.db, 'CS', '202640')
        self.assertEqual(self.db.query(Section).count(), 1)
        self.assertEqual(self.db.query(Meeting).count(), 1)

    def test_refresh_replaces_real_meetings_without_inserting_duplicate_section(self):
        self.add_course()
        meeting = dict(beginTime='1000', endTime='1050', monday=True, tuesday=False,
                       wednesday=False, thursday=False, friday=False, saturday=False,
                       sunday=False, building='CHUNG', room='138', meetingType='LEC')
        with patch('app.ingestion.ingest.BannerClient') as client:
            client.return_value.search_subject.return_value = [payload(meetingsFaculty=[{'meetingTime': meeting}])]
            for _ in range(2):
                ingest_subject(self.db, 'CS', '202640')
        self.assertEqual(self.db.query(Section).count(), 1)
        self.assertEqual(self.db.query(Meeting).count(), 1)
        self.assertEqual(self.db.query(Meeting).one().begin_time.hour, 10)

    def test_refresh_button_and_api_seat_fields(self):
        self.add_course()
        with patch('app.ingestion.ingest.BannerClient') as client:
            client.return_value.search_subject.return_value = [payload(reservedSeatSummary=reserved())]
            response = self.request(refresh_data=True, open_only=False)
        self.assertEqual(response.status_code, 200, response.text)
        section = response.json()['schedules'][0][0][0]
        self.assertEqual(section['availability_status'], 'reserved_only')
        self.assertEqual(section['seatsAvailableUnreserved'], 0)
        self.assertEqual(section['seatsAvailableReserved'], 20)
        self.assertEqual(section['waitAvailableUnreserved'], 0)
        self.assertEqual(self.request().status_code, 404)

    def test_stale_refresh_failure_is_explicit_and_allows_offline_view(self):
        self.add_course()
        self.db.query(Section).one().availability_updated_at = None
        self.db.commit()
        with patch('app.routes.schedule.ingest_subject', side_effect=RuntimeError('offline')):
            self.assertEqual(self.request().status_code, 503)
            response = self.request(open_only=False)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['warnings'])
        self.assertEqual(response.json()['schedules'][0][0][0]['availability_status'], 'unknown')


class MigrationTests(unittest.TestCase):
    def test_existing_database_is_upgraded_without_losing_rows(self):
        engine = create_engine('sqlite://')
        with engine.begin() as connection:
            connection.execute(text('CREATE TABLE sections (id INTEGER PRIMARY KEY, crn TEXT)'))
            connection.execute(text("INSERT INTO sections VALUES (1, '12345')"))
        initialize_database(engine)
        initialize_database(engine)
        self.assertIn('reservedSeatSummary', {c['name'] for c in inspect(engine).get_columns('sections')})
        with engine.connect() as connection:
            self.assertEqual(connection.execute(text('SELECT crn, availability_updated_at FROM sections')).one(), ('12345', None))
        engine.dispose()
