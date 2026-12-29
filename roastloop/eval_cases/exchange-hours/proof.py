import unittest

from datetime import datetime, timezone

from market import CLOSE, EXCHANGE, OPEN, is_open


class Proof(unittest.TestCase):
    def test_from_another_zone(self):
        self.assertTrue(is_open(datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)))
        self.assertFalse(is_open(datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc)))
