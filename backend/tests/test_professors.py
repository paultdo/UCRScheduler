import json
import time
import unittest
from unittest.mock import patch

import test_local_app
from app.models import Section
from app.professors import ProfessorCache, fetch_rating, get_professor_ratings, parse_rating


def search_page(teachers=None, school=1076):
    store = {'school': {'__typename': 'School', 'legacyId': school}}
    for index, changes in enumerate(teachers if teachers is not None else [{}]):
        store[str(index)] = dict(__typename='Teacher', firstName='Ryan', lastName='Rusich',
                                 avgRating=2.8, numRatings=73, legacyId=466958,
                                 school={'__ref': 'school'})
        store[str(index)].update(changes)
    return '<script>window.__RELAY_STORE__ = ' + json.dumps(store) + ';</script>'


class RatingParserTests(unittest.TestCase):
    def test_banner_comma_name_matches_ucr_professor(self):
        result = parse_rating(search_page(), 'Rusich, Ryan')
        self.assertEqual(result['score'], 2.8)
        self.assertEqual(result['url'], 'https://www.ratemyprofessors.com/professor/466958')
        self.assertEqual(result['num_ratings'], 73)

    def test_wrong_school_and_similar_names_are_not_matched(self):
        self.assertEqual(parse_rating(search_page(school=1077), 'Rusich, Ryan')['status'], 'not_found')
        self.assertEqual(parse_rating(search_page(), 'Rusich, Richard')['status'], 'not_found')

    def test_ambiguous_names_are_not_scored(self):
        self.assertEqual(parse_rating(search_page([{}, {}]), 'Ryan Rusich'), {'status': 'ambiguous'})

    def test_missing_data_is_unavailable_not_no_match(self):
        with patch('app.professors.requests.get') as get:
            get.return_value.text = '<html>Service unavailable</html>'
            self.assertEqual(fetch_rating('Ryan Rusich'), {'status': 'unavailable'})

    def test_empty_search_is_not_found(self):
        self.assertEqual(parse_rating(search_page([]), 'Ryan Rusich'), {'status': 'not_found'})

    def test_zero_reviews_are_unrated_and_invalid_scores_are_rejected(self):
        self.assertEqual(parse_rating(search_page([{'numRatings': 0, 'avgRating': 0}]), 'Ryan Rusich')['status'], 'unrated')
        for value in [0, 6, float('nan'), '5', True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_rating(search_page([{'avgRating': value}]), 'Ryan Rusich')


class AutomaticRatingTests(unittest.TestCase):
    setUp = test_local_app.LocalAppTests.setUp
    tearDown = test_local_app.LocalAppTests.tearDown
    add_course = test_local_app.LocalAppTests.add_course
    request = test_local_app.LocalAppTests.request

    def test_automatic_ratings_rank_before_limit_and_manual_override_wins(self):
        self.add_course()
        first = self.db.query(Section).one()
        first.instructor = 'Rusich, Ryan'
        first.course.sections.append(Section(crn='54321', sequenceNumber='002', scheduleTypeDescription='Lecture',
            maximumEnrollment=30, enrollment=10, seatsAvailable=20, term_code='202640', instructor='Other, Teacher',
            waitCapacity=0, waitCount=0, waitAvailable=0, availability_updated_at=time.time()))
        self.db.commit()
        def result(name):
            return dict(status='matched', score=2.8 if name == 'Rusich, Ryan' else 4.8,
                        url='https://www.ratemyprofessors.com/professor/466958', num_ratings=73)
        with patch('app.professors.fetch_rating', side_effect=result) as fetch:
            response = self.client.post('/api/schedule', json=dict(courses=['CS061'], term_code='202640',
                primary='highest_professor_rating', limit=1))
            self.assertEqual(response.status_code, 200, response.text)
            section = response.json()['schedules'][0][0][0]
            self.assertEqual(section['instructor'], 'Other, Teacher')
            self.assertEqual(section['professor_rating_source'], 'rmp')
            self.assertEqual(fetch.call_count, 2)
            override = self.client.post('/api/schedule', json=dict(courses=['CS061'], term_code='202640',
                primary='highest_professor_rating', limit=1, professor_ratings={'rusich, ryan': 5}))
            self.assertEqual(override.status_code, 200, override.text)
            section = override.json()['schedules'][0][0][0]
            self.assertEqual(section['instructor'], 'Rusich, Ryan')
            self.assertEqual(section['professor_rating_source'], 'manual')
            self.assertEqual(fetch.call_count, 2)

    def test_network_failure_keeps_cached_rating_and_labels_stale(self):
        self.db.add(ProfessorCache(name='ryan rusich', expires_at=0,
                                  result={'status': 'matched', 'score': 2.8}))
        self.db.commit()
        with patch('app.professors.fetch_rating', return_value={'status': 'unavailable'}):
            result = get_professor_ratings(self.db, ['Ryan Rusich'])
        self.assertEqual(result['Ryan Rusich']['score'], 2.8)
        self.assertEqual(result['Ryan Rusich']['status'], 'stale')

    def test_network_failure_does_not_prevent_schedules(self):
        self.add_course()
        self.db.query(Section).one().instructor = 'Ryan Rusich'
        self.db.commit()
        with patch('app.professors.fetch_rating', return_value={'status': 'unavailable'}):
            response = self.request(use_rmp=True)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['warnings'])
        self.assertIsNone(response.json()['schedules'][0][0][0]['professor_rating'])
