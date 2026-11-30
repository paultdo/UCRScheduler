import json
import time
import unittest
from unittest.mock import patch

from support import DatabaseTest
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

    def test_extra_fields_and_missing_answers(self):
        result = parse_rating(search_page([{'avgDifficulty': 3.04, 'wouldTakeAgainPercent': -1}]), 'Rusich, Ryan')
        self.assertEqual(result['difficulty'], 3.0)
        self.assertNotIn('would_take_again', result)

    def test_middle_names_match_only_when_unique(self):
        self.assertEqual(parse_rating(search_page(), 'Rusich, Ryan Michael')['score'], 2.8)
        self.assertEqual(parse_rating(search_page([{}, {'legacyId': 2}]), 'Rusich, Ryan Michael'), {'status': 'ambiguous'})
        self.assertEqual(parse_rating(search_page([{}, {'lastName': 'Rusich Jones'}]), 'Rusich, Ryan M')['score'], 2.8)


class CachingTests(DatabaseTest):
    def test_lookups_are_cached(self):
        with patch('app.professors.fetch_rating', return_value={'status': 'matched', 'score': 4}) as fetch:
            for _ in range(2):
                self.assertEqual(get_professor_ratings(self.db, ['Ada, B'])['Ada, B']['score'], 4)
        fetch.assert_called_once()

    def test_network_failure_keeps_cached_rating_and_labels_stale(self):
        self.db.add(ProfessorCache(name='ryan rusich', expires_at=0, result={'status': 'matched', 'score': 2.8}))
        self.db.commit()
        with patch('app.professors.fetch_rating', return_value={'status': 'unavailable'}):
            result = get_professor_ratings(self.db, ['Ryan Rusich'])
        self.assertEqual((result['Ryan Rusich']['score'], result['Ryan Rusich']['status']), (2.8, 'stale'))

    def test_slow_lookups_are_deferred(self):
        with patch('app.professors.fetch_rating', side_effect=lambda name: time.sleep(0.5)):
            started = time.monotonic()
            result = get_professor_ratings(self.db, ['Slow, Person'], budget=0.05)
        self.assertLess(time.monotonic() - started, 0.4)
        self.assertEqual(result['Slow, Person']['status'], 'deferred')

    def test_placeholders_are_not_looked_up(self):
        self.assertEqual(get_professor_ratings(self.db, ['The Staff', 'TBA']), {})
