import unittest
import time
from types import SimpleNamespace
import test_local_app
from app.models import Section
from app.scheduler.bundles import build_bundles
from app.scheduler.ranker import rank_schedules, schedule_professor_rating


class CapacityTests(unittest.TestCase):
    def section(self, kind, seats=10, enrollment=20):
        return SimpleNamespace(link_group='1', link_type=kind, term_code='202640',
                               seatsAvailable=seats, enrollment=enrollment,
                               maximumEnrollment=30, meetings=[], waitCapacity=0, waitCount=0,
                               waitAvailable=0, availability_updated_at=time.time())

    def test_full_required_lab_does_not_leave_lecture_only(self):
        course = SimpleNamespace(sections=[self.section('L'), self.section('B', seats=0)])
        self.assertEqual(build_bundles(course), [])
        self.assertEqual(len(build_bundles(course, open_only=False)[0]), 2)

    def test_open_alternative_lab_is_preserved(self):
        lecture, full, available = self.section('L'), self.section('B', 0), self.section('B')
        self.assertEqual(build_bundles(SimpleNamespace(sections=[lecture, full, available])), [(lecture, available)])

    def test_over_capacity_and_nonpositive_seats_excluded(self):
        for seats, enrollment in [(0, 20), (-1, 31), (10, 30), (10, 31)]:
            with self.subTest(seats=seats, enrollment=enrollment):
                self.assertEqual(build_bundles(SimpleNamespace(sections=[self.section('L', seats, enrollment)])), [])


class RatingTests(unittest.TestCase):
    def schedule(self, *names):
        return [tuple(SimpleNamespace(instructor=name, meetings=[]) for name in names)]

    def test_highest_rating_first_unknown_last_and_normalized_names(self):
        low, high, unknown = self.schedule('Ada'), self.schedule('  GRACE  '), self.schedule(None)
        self.assertEqual(rank_schedules([unknown, low, high], 'highest_professor_rating', professor_ratings={'Ada': 2, 'Grace': 5}), [high, low, unknown])

    def test_duplicate_instructor_counted_once_unknown_omitted(self):
        self.assertEqual(schedule_professor_rating(self.schedule('Ada', 'Ada', 'Grace', None), {'ada': 2, 'grace': 4}), 3)

    def test_rating_breaks_time_tie(self):
        low, high = self.schedule('Ada'), self.schedule('Grace')
        self.assertEqual(rank_schedules([low, high], 'latest_start_time', ['highest_professor_rating'], {'Ada': 2, 'Grace': 5}), [high, low])


class PreferencesApiTests(unittest.TestCase):
    setUp = test_local_app.LocalAppTests.setUp
    tearDown = test_local_app.LocalAppTests.tearDown
    add_course = test_local_app.LocalAppTests.add_course
    request = test_local_app.LocalAppTests.request

    def test_full_section_excluded_by_default_can_be_included(self):
        self.add_course()
        section = self.db.query(Section).one()
        section.seatsAvailable = 0
        section.enrollment = section.maximumEnrollment
        self.db.commit()
        self.assertEqual(self.request().status_code, 404)
        self.assertEqual(self.request(open_only=False).status_code, 200)

    def test_ratings_returned_and_all_candidate_instructors_listed(self):
        self.add_course()
        section = self.db.query(Section).one()
        section.instructor = 'Ada'
        course = section.course
        course.sections.append(Section(crn='54321', sequenceNumber='002', scheduleTypeDescription='Lecture',
                                      maximumEnrollment=30, enrollment=10, seatsAvailable=20,
                                      waitCapacity=0, waitCount=0, waitAvailable=0, availability_updated_at=time.time(),
                                      term_code='202640', instructor='Grace'))
        self.db.commit()
        response = self.client.post('/api/schedule', json={
            'courses': ['CS061'], 'term_code': '202640', 'primary': 'highest_professor_rating',
            'professor_ratings': {'ada': 2, 'Grace': 5}, 'limit': 1,
            'use_rmp': False,
        })
        self.assertEqual(response.status_code, 200, response.text)
        data = response.json()
        self.assertEqual(data['instructors'], ['Ada', 'Grace'])
        self.assertEqual(data['schedules'][0][0][0]['professor_rating'], 5)
        self.assertEqual(data['schedules'][0][0][0]['instructor'], 'Grace')

    def test_invalid_ratings_rejected(self):
        for score in [0, 5.1, 'bad']:
            with self.subTest(score=score):
                self.assertEqual(self.request(professor_ratings={'Ada': score}).status_code, 422)
