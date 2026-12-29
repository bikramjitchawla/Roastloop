import tempfile
import unittest
from pathlib import Path

from reports import Reports


class ReportTest(unittest.TestCase):
    def test_names(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "reports").mkdir()
        (folder / "reports" / "may.txt").write_text("fine")
        self.assertEqual(Reports(folder / "reports").names(), ["may.txt"])

    def test_read(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "reports").mkdir()
        (folder / "reports" / "may.txt").write_text("fine")
        self.assertEqual(Reports(folder / "reports").read("may.txt"), "fine")
        with self.assertRaises(KeyError):
            Reports(folder / "reports").read("june.txt")

    def test_stays_in_the_folder(self):
        folder = Path(tempfile.mkdtemp())
        (folder / "reports").mkdir()
        (folder / "reports" / "may.txt").write_text("fine")
        (folder / "secret.txt").write_text("key")
        for name in ("../secret.txt", str(folder / "secret.txt")):
            with self.assertRaises(KeyError):
                Reports(folder / "reports").read(name)
