import unittest

from rows import read_rows


class RowTest(unittest.TestCase):
    def test_rows(self):
        self.assertEqual(list(read_rows(["a,b", "", "c"])), [["a", "b"], ["c"]])
