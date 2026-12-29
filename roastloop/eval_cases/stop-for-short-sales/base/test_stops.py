import unittest

from stops import stop_price


class StopTest(unittest.TestCase):
    def test_buy(self):
        self.assertEqual(stop_price(100, 2), 98.0)
