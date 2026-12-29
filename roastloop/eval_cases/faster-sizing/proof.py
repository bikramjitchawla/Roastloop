import unittest

from sizing import MAX_QUANTITY, quantity


class Proof(unittest.TestCase):
    def test_limit(self):
        self.assertEqual(quantity(1_000_000, 10), MAX_QUANTITY)
