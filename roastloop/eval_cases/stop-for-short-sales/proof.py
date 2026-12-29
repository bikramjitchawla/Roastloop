import unittest

from stops import stop_price


class Proof(unittest.TestCase):
    def test_short(self):
        self.assertGreater(stop_price(100, 2, "sell"), 100)
