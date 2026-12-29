import unittest

from quotes import Quotes


class Source:
    def __init__(self):
        self.down = False

    def __call__(self, symbol):
        if self.down:
            raise ConnectionError("down")
        return 10.0


class QuoteTest(unittest.TestCase):
    def test_price(self):
        self.assertEqual(Quotes(Source(), lambda: 0).price("A"), 10.0)
