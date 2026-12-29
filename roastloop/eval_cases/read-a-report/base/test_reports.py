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
