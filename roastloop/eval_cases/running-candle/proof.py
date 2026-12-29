import unittest

from candles import average_close, last_close


def candles(*closes):
    return [{"close": c} for c in closes]


class Proof(unittest.TestCase):
    def test_running(self):
        self.assertEqual(average_close(candles(1, 2, 4, 100), 2), 3)
