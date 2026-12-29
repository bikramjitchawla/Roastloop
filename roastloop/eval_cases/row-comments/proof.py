import unittest

from report import describe


class Proof(unittest.TestCase):
    def test_report_still_works(self):
        self.assertEqual(describe(["# x", "a,b", "c"]), "2 rows, first: a")
        self.assertEqual(describe([]), "no rows")
