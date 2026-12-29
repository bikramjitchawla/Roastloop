import unittest

from settings import parse


class Proof(unittest.TestCase):
    def test_twice(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            parse("a = 1\na = 2")
