import unittest

from stops import stop_price


class StopTest(unittest.TestCase):
    def test_buy(self):
        self.assertEqual(stop_price(100, 2), 98.0)

    def test_sell(self):
        self.assertNotEqual(stop_price(100, 2, "sell"), 100)

    def test_unknown_side(self):
        with self.assertRaises(ValueError):
            stop_price(100, 2, "hold")
