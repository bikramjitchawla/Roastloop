import unittest

from candles import last_close


def candles(*closes):
    return [{"close": c} for c in closes]


class CandleTest(unittest.TestCase):
    def test_last_close(self):
        self.assertEqual(last_close(candles(1, 2, 9)), 2)
