import unittest

from alerts import Alert


class Proof(unittest.TestCase):
    def test_alerts_are_separate(self):
        Alert("one").tag("urgent")
        self.assertEqual(Alert("two").tags, [])
