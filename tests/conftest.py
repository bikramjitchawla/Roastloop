import copy
import json
import subprocess

import pytest

from roastloop import cli, controller, demo, store
from roastloop.config import load


class Lab:
    """One small project, stand-in agents with given answers, and a run."""
    def __init__(self, folder):
        self.folder, self.run, self.said = folder, None, []

    def start(self, steps, settings="", files=None, brief=demo.BRIEF):
        files = files or {"stats.py": demo.CODE, "test_stats.py": demo.TEST}
        self.file = demo.project(self.folder / "p", steps, files, settings)
        self.repo = self.folder / "p" / "repo"
        self.run = controller.create_run(load(self.file), brief)
        return self.go()

    def go(self):
        self.run = store.find(self.run.state["id"])
        return controller.Controller(self.run, self.said.append).advance()

    @property
    def s(self):
        return self.run.state

    def calls(self, who=None):
        path = self.folder / "p" / "scenario.calls.jsonl"
        found = [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []
        return [c for c in found if who in (None, c["who"])]

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True, text=True).stdout

    def finding(self, name):
        return next(f for f in self.s["findings"] if f["id"] == name)


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setenv("ROASTLOOP_HOME", str(tmp_path / "home"))
    for mark in cli.AGENT_MARKS:
        monkeypatch.delenv(mark, raising=False)
    return Lab(tmp_path)


@pytest.fixture
def steps():
    return copy.deepcopy(demo.scenario())


@pytest.fixture
def person(monkeypatch):
    """Someone at a terminal who types these lines."""
    def typing(*lines):
        left = list(lines)
        monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
        monkeypatch.setattr("sys.stdout.isatty", lambda: True, raising=False)
        monkeypatch.setattr("builtins.input", lambda prompt="": left.pop(0))
    return typing
