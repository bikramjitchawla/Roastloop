import unittest

from alerts import Alert


class AlertTest(unittest.TestCase):
    def test_text(self):
        self.assertEqual(Alert("hi").text, "hi")

    def test_tag_once(self):
        a = Alert("hi", ["new"])
        a.tag("new")
        a.tag("urgent")
        self.assertEqual(a.tags, ["new", "urgent"])

    def test_alerts_are_separate(self):
        Alert("one").tag("urgent")
        self.assertEqual(Alert("two").tags, [])
