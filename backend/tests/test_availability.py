import time
import unittest

from support import reserved, section
from app.availability import bundle_status, seat_details, seat_safety


def status(s, **kwargs):
    return seat_details(s, **kwargs)["availability_status"]


class SeatRules(unittest.TestCase):
    def test_reserved_only_is_not_open_to_everyone(self):
        s = section(reservedSeatSummary=reserved())
        self.assertEqual(status(s), "reserved_only")
        self.assertEqual(status(s, reserved_ok=True), "open")
        self.assertEqual(bundle_status([s]), "reserved")
        self.assertEqual(bundle_status([s], reserved_ok=True), "open")

    def test_general_waitlist_space_and_queue_exclude_reserved_groups(self):
        d = seat_details(section(reservedSeatSummary=reserved(wait=4)))
        self.assertEqual((d["availability_status"], d["waitAvailableUnreserved"], d["waitQueue"]), ("waitlist", 4, 6))

    def test_queue_prevents_claiming_an_open_seat(self):
        self.assertEqual(status(section(waitCount=3, waitAvailable=7)), "waitlist")
        self.assertEqual(status(section(waitCount=3, waitAvailable=0)), "waitlist_full")

    def test_full_and_over_capacity(self):
        for enrolled in (30, 31):
            s = section(enrolled=enrolled, waitCapacity=0, waitAvailable=0)
            self.assertEqual(status(s), "closed")

    def test_unknown_reservations_and_stale_counts_fail_closed(self):
        for summary in ({}, {"seatsAvailableUnreserved": "20"}):
            self.assertEqual(status(section(reservedSeatSummary=summary)), "unknown")
        s = section()
        s.availability_updated_at = time.time() - 600
        self.assertEqual(status(s), "unknown")
        self.assertEqual(bundle_status([s]), "unknown")

    def test_full_lecture_is_reachable_through_a_linked_waitlist(self):
        lecture = section(enrolled=30, waitCapacity=0, waitAvailable=0)
        lab = section("2", link="B1", kind="Laboratory", enrolled=30)
        self.assertEqual(bundle_status([lecture, lab]), "waitlist")
        lab.waitAvailable = 0
        self.assertEqual(bundle_status([lecture, lab]), "full")

    def test_sections_already_held_do_not_count(self):
        full = section(enrolled=30, waitCapacity=0, waitAvailable=0)
        self.assertEqual(bundle_status([full, section("2")], enrolled={"12345"}), "open")

    def test_safety_orders_plenty_few_waitlist_full(self):
        plenty, few = section(), section(enrolled=29)
        waiting = section(enrolled=30, waitCount=2, waitAvailable=8)
        full = section(enrolled=30, waitCapacity=0, waitAvailable=0)
        scores = [seat_safety(s) for s in (plenty, few, waiting, full)]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(scores[-1], 0)
