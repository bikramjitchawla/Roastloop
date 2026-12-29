import unittest

from fees import fee, value


class FeeTest(unittest.TestCase):
    def test_value(self):
        self.assertEqual(value(10, 5), 50)

    def test_at_most_20(self):
        self.assertEqual(fee(1000, 1000), 20)

    def test_nothing(self):
        self.assertEqual(fee(100, 0), 0)

    def test_small_order(self):
        self.assertEqual(fee(100, 100), 3.0)
