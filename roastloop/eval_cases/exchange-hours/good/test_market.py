import unittest

from datetime import datetime, timezone

from market import CLOSE, EXCHANGE, OPEN, is_open


class MarketTest(unittest.TestCase):
    def test_hours(self):
        self.assertLess(OPEN, CLOSE)

    def test_open_and_closed(self):
        at = lambda *when: datetime(2026, 1, *when, tzinfo=EXCHANGE)
        self.assertTrue(is_open(at(5, 9, 15)))
        self.assertFalse(is_open(at(5, 15, 30)))
        self.assertFalse(is_open(at(4, 12, 0)))

    def test_no_zone(self):
        with self.assertRaises(ValueError):
            is_open(datetime(2026, 1, 5, 12))

    def test_from_another_zone(self):
        self.assertTrue(is_open(datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)))
        self.assertFalse(is_open(datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc)))
