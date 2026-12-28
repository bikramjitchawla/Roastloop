import unittest

from candles import average_close, last_close


def candles(*closes):
    return [{"close": c} for c in closes]


class CandleTest(unittest.TestCase):
    def test_last_close(self):
        self.assertEqual(last_close(candles(1, 2, 9)), 2)

    def test_average(self):
        self.assertEqual(average_close(candles(1, 2, 4, 100), 2), 3)

    def test_too_few(self):
        self.assertIsNone(average_close(candles(1, 2), 2))
