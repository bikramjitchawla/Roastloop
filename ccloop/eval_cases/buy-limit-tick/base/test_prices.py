import unittest

from prices import order_value


class PriceTest(unittest.TestCase):
    def test_value(self):
        self.assertEqual(order_value(10.5, 3), 31.5)
