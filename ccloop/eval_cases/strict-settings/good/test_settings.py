import unittest

from settings import parse


class SettingsTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse("a = 1\n\nb = x=y"), {"a": "1", "b": "x=y"})

    def test_no_equals(self):
        for bad in ("a", "= 1"):
            with self.assertRaisesRegex(ValueError, "line 1"):
                parse(bad)

    def test_twice(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            parse("a = 1\na = 2")
