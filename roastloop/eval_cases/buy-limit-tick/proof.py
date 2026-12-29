import unittest

from prices import buy_limit, order_value


class Proof(unittest.TestCase):
    def test_never_above(self):
        self.assertLessEqual(buy_limit(100.14), 100.14)
