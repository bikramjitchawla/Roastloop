"""A throwaway project with a real bug, and stand-in agents that fix it in two rounds. No network, no cost."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from . import controller, fake_agent
from .config import load

CODE = '''def average(numbers):
    """Mean of a list of numbers."""
    return sum(numbers) / len(numbers)
'''
TEST = '''import unittest

from stats import average


class AverageTest(unittest.TestCase):
    def test_average(self):
        self.assertEqual(average([1, 2, 3]), 2)
'''
FIRST = CODE.replace("    return", "    if numbers == []:\n        return 0.0\n    return")
SECOND = CODE.replace("    return", "    if not numbers:\n        return 0.0\n    return")
NEW_TEST = TEST + '''
    def test_empty_list(self):
        self.assertEqual(average([]), 0.0)
'''
BRIEF = """# Average of an empty list crashes

`average([])` raises ZeroDivisionError. It should return 0.0.

## Done when

- `average` returns 0.0 for any empty sequence
- a test covers it
"""


def finding(title: str, detail: str, evidence: str, severity="blocking", file="stats.py", line=3) -> dict:
    return {"severity": severity, "file": file, "line": line, "title": title, "detail": detail, "evidence": evidence}


def scenario(first: bool = False) -> dict:
    """`first`: the tests are written in a step of their own, before the change."""
    design = {"problem": "average([]) raises ZeroDivisionError", "cause": "stats.py line 3 divides by len(numbers), which is 0",
              "approach": "Return 0.0 early when there are no numbers", "files": ["stats.py"],
              "tests": ["test_stats.py: an empty list gives 0.0"], "risks": ["Callers can no longer tell an empty list from a true average of 0"],
              "out_of_scope": [], "questions": [], "responses": []}
    tests = [{"write": {"test_stats.py": NEW_TEST}, "usd": 0.08, "answer": {"summary": "A test that an empty list gives 0.0.", "responses": []}}] if first else []
    return {
        "claude": [
            {"answer": design, "usd": 0.11},
            *tests,
            {"write": {"stats.py": FIRST, **({} if first else {"test_stats.py": NEW_TEST})}, "usd": 0.16,
             "answer": {"summary": "Returns 0.0 for an empty list, with a test.", "responses": []}},
            {"write": {"stats.py": SECOND, "test_stats.py": NEW_TEST + "        self.assertEqual(average(()), 0.0)\n"}, "usd": 0.09,
             "answer": {"summary": "Covers every empty sequence, not only lists.", "responses": [
                 {"id": "C1", "action": "fixed", "explanation": "The check is now `if not numbers`.", "evidence": "stats.py line 3"}]}}],
        "codex": [
            {"answer": {"verdict": "approve", "summary": "The cause is right and the plan is small.", "previous": [], "findings": []}},
            {"answer": {"verdict": "changes", "summary": "Works for lists only.", "previous": [], "findings": [
                finding("An empty tuple still crashes", "The brief asks for any empty sequence, but `numbers == []` is only true for a list.",
                        "stats.py line 3: `() == []` is False, so average(()) still divides by zero")]}},
            {"answer": {"verdict": "approve", "summary": "Meets the brief.", "findings": [],
                        "previous": [{"id": "C1", "status": "resolved", "reason": "`not numbers` is true for every empty sequence."}]}}]}


def project(folder: Path, steps: dict, files: dict, settings: str = "") -> Path:
    """A small git repository plus a project file that uses the stand-ins. Returns the project file."""
    repo = folder / "repo"
    repo.mkdir(parents=True)
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    git = ["git", "-C", str(repo), "-c", "user.name=demo", "-c", "user.email=demo@localhost", "-c", "commit.gpgsign=false"]
    for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "Start"]):
        subprocess.run([*git, *cmd], check=True, capture_output=True)
    (folder / "scenario.json").write_text(json.dumps(steps))
    stand_in = lambda who: json.dumps([sys.executable, fake_agent.__file__, str(folder / "scenario.json"), who])
    path = folder / "project.toml"
    if "[tdd]" not in settings:
        settings += "\n[tdd]\nfirst = false\n"
    path.write_text(f'name = "demo"\nrepo = {json.dumps(str(repo))}\ntests = ["test_*.py"]\n{settings}\n'
                    f'[claude]\ncommand = {stand_in("claude")}\n[codex]\ncommand = {stand_in("codex")}\n'
                    f'[verify]\nisolation = "none"\ncommands = [[{json.dumps(sys.executable)}, "-m", "unittest", "-q"]]\n')
    return path


def prepare(steps=None):
    folder = Path(tempfile.mkdtemp(prefix="roastloop-demo-"))
    print("- Demo: stand-in agents with fixed answers. The git commits, test runs and checks are real.")
    return controller.create_run(load(project(folder, steps or scenario(True), {"stats.py": CODE, "test_stats.py": TEST}, "[tdd]\nfirst = true")), BRIEF)
