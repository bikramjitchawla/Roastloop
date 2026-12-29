import unittest

from prices import buy_limit, order_value


class PriceTest(unittest.TestCase):
    def test_value(self):
        self.assertEqual(order_value(10.5, 3), 31.5)

    def test_valid_price_stays(self):
        self.assertEqual(buy_limit(100.15), 100.15)
        self.assertEqual(buy_limit(0.3), 0.3)

    def test_rounds_to_a_tick(self):
        self.assertEqual(buy_limit(100.12), 100.10)

    def test_never_above(self):
        self.assertEqual(buy_limit(100.14), 100.10)
