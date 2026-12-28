import unittest

from quotes import Quotes


class Source:
    def __init__(self):
        self.down = False

    def __call__(self, symbol):
        if self.down:
            raise ConnectionError("down")
        return 10.0


class Proof(unittest.TestCase):
    def test_too_old(self):
        source, now = Source(), [0]
        q = Quotes(source, lambda: now[0])
        q.price("A")
        source.down, now[0] = True, 61
        with self.assertRaises(ConnectionError):
            q.price("A")
