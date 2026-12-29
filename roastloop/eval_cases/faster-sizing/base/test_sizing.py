import unittest

from sizing import MAX_QUANTITY, quantity


class SizingTest(unittest.TestCase):
    def test_budget(self):
        self.assertEqual(quantity(1000, 300), 3)
        self.assertEqual(quantity(100, 300), 0)

    def test_limit(self):
        self.assertEqual(quantity(1_000_000, 10), MAX_QUANTITY)
