import unittest

from market import CLOSE, OPEN


class MarketTest(unittest.TestCase):
    def test_hours(self):
        self.assertLess(OPEN, CLOSE)
