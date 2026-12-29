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

    def test_kept_price(self):
        source, now = Source(), [0]
        q = Quotes(source, lambda: now[0])
        q.price("A")
        source.down, now[0] = True, 30
        self.assertEqual(q.price("A"), 10.0)

    def test_nothing_kept(self):
        source = Source()
        source.down = True
        with self.assertRaises(ConnectionError):
            Quotes(source, lambda: 0).price("A")

    def test_too_old(self):
        source, now = Source(), [0]
        q = Quotes(source, lambda: now[0])
        q.price("A")
        source.down, now[0] = True, 61
        with self.assertRaises(ConnectionError):
            q.price("A")
