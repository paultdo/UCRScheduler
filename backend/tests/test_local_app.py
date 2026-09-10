import sys
import unittest
import time as clock
from pathlib import Path
from unittest.mock import patch
from datetime import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.database import Base, get_db
from app.main import app
from app.models import Course, Section, Meeting


class LocalAppTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def add_course(self, term='202640', code='CS061'):
        course = self.db.query(Course).filter_by(subjectCourse=code).first()
        if not course:
            course = Course(subject='CS', courseNumber=code[2:], courseTitle='Test course', subjectCourse=code)
            self.db.add(course)
        section = Section(crn='12345', sequenceNumber='001', scheduleTypeDescription='Lecture',
                          maximumEnrollment=30, enrollment=10, seatsAvailable=20, term_code=term,
                          waitCapacity=0, waitCount=0, waitAvailable=0, availability_updated_at=clock.time(),
                          meetings=[Meeting(begin_time=time(9), end_time=time(10), monday=True)])
        course.sections.append(section)
        self.db.commit()

    def request(self, **kwargs):
        kwargs.setdefault('use_rmp', False)
        return self.client.post('/api/schedule', json=dict(courses=['CS061'], term_code='202640',
                                                       primary='latest_start_time', **kwargs))

    def test_cached_course_works_without_network(self):
        self.add_course()
        with patch('app.routes.schedule.ingest_subject', side_effect=AssertionError('Network should not be used')):
            response = self.request()
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['schedules'][0][0][0]['crn'], '12345')

    def test_same_crn_across_terms_and_term_filter(self):
        self.add_course('202630')
        self.add_course('202640')
        response = self.request()
        self.assertEqual(response.status_code, 200, response.text)
        sections = [s for schedule in response.json()['schedules'] for bundle in schedule for s in bundle]
        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]['term_code'], '202640')

    def test_new_term_triggers_fetch(self):
        self.add_course('202630')
        with patch('app.routes.schedule.ingest_subject', side_effect=lambda *a, **k: self.add_course('202640')) as fetch:
            response = self.request()
        fetch.assert_called_once()
        self.assertEqual(response.status_code, 200, response.text)

    def test_upstream_failure_is_actionable(self):
        with patch('app.routes.schedule.ingest_subject', side_effect=RuntimeError('upstream down')):
            response = self.request()
        self.assertEqual(response.status_code, 503)
        self.assertIn('previously fetched courses', response.json()['detail'])

    def test_invalid_preferences_rejected(self):
        self.assertEqual(self.request(secondary=['unknown']).status_code, 422)
        self.assertEqual(self.request(limit=-1).status_code, 422)

    def test_health(self):
        self.assertEqual(self.client.get('/api/health').json()['status'], 'ok')
