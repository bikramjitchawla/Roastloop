import unittest

from fees import fee, value


class Proof(unittest.TestCase):
    def test_small_order(self):
        self.assertEqual(fee(100, 100), 3.0)
