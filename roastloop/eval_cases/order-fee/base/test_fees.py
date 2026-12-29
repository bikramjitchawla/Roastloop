import unittest

from fees import value


class FeeTest(unittest.TestCase):
    def test_value(self):
        self.assertEqual(value(10, 5), 50)
