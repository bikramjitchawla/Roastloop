"""Which changes pass without you, and which never do."""
import pytest

from roastloop import cli, config, controller, demo, rules, store
from roastloop.demo import finding

from test_ship import ready, tip        # noqa: F401  (ready is a fixture)

ON = '[auto]\napprove = true\nfiles = ["stats.py"]\n'


@pytest.fixture
def small(steps):
    """The sample change, with a test file that only gains lines and no argument."""
    return steps


def finish(lab):
    """What `roastloop start` does once the run has ended."""
    return cli.work(lab.run)


def test_a_small_change_inside_the_rules_does_not_come_to_you(lab, small, capsys):
    assert lab.start(small, ON) == "ready"
    assert controller.by_rules(lab.run) == []
    run = store.find(lab.s["id"])
    assert run.state["status"] == "approved" and run.state["approval"]["by"] == "rules" and run.audit() == []
    assert [e["data"]["by"] for e in run.events() if e["kind"] == "approved"] == ["rules"]
    assert cli.main(["check", run.state["id"], "--commit", run.state["head"]]) == 0


def test_without_rules_every_change_comes_to_you(lab, small, capsys):
    lab.start(small)
    assert finish(lab) == 0 and store.find(lab.s["id"]).state["status"] == "ready"
    assert controller.by_rules(lab.run) and store.find(lab.s["id"]).state["status"] == "ready"


def write(**files):
    return lambda s: [step["write"].update({k.replace("__", "."): v for k, v in files.items()}) for step in s["claude"][1:]]


def argue(s):
    s["codex"][1]["answer"]["findings"].append(finding("A second thing", "x", "y"))
    s["claude"][2]["answer"]["responses"].append({"id": "C2", "action": "disputed", "explanation": "no", "evidence": "z"})
    s["codex"][2]["answer"]["previous"].append({"id": "C2", "status": "withdrawn", "reason": "right"})


@pytest.mark.parametrize("settings, change, why", [
    (ON, write(other__py="x = 1\n"), "outside your rules: other.py"),
    ('protected = ["stats.py"]\n' + ON, lambda s: None, "protected files: stats.py"),
    (ON.replace('"stats.py"', '"stats.py", "agents.md"'), write(AGENTS__md="Be kind."), "protected files: AGENTS.md"),
    (ON + "max_lines = 5\n", lambda s: None, "your rules allow 5"),
    (ON, write(test_stats__py=demo.TEST.replace(", 2)", ", 2.0)")), "existing tests: test_stats.py"),
    (ON, write(test_new__py="import unittest\n\n\n@unittest.skip('later')\nclass T(unittest.TestCase):\n    def test_x(self):\n        pass\n"), "switch a test off: test_new.py"),
    (ON.replace('"stats.py"', '"stats.py", "old.py"'), lambda s: s["claude"][1].update(delete=["old.py"]), "deletes files: old.py"),
    (ON, argue, "argued about C2")])
def test_anything_else_comes_to_you_with_the_reason(lab, small, capsys, settings, change, why):
    change(small)
    files = {"stats.py": demo.CODE, "test_stats.py": demo.TEST, "old.py": "x = 1\n"}
    assert lab.start(small, settings, files) == "ready"
    assert finish(lab) == 0
    run = store.find(lab.s["id"])
    assert why in capsys.readouterr().out and run.state["status"] == "ready" and run.state["approval"] is None
    assert any(why in r for e in run.events() if e["kind"] == "needs_your_approval" for r in e["data"]["reasons"])


def test_changed_records_are_never_passed(lab, small):
    lab.start(small, ON)
    (lab.run.folder / "brief.md").write_text("something else")
    assert any("brief.md was changed" in r for r in controller.by_rules(lab.run))
    assert store.find(lab.s["id"]).state["status"] == "ready"


@pytest.mark.parametrize("bad, why", [('files = ["*"]', "everything"), ('files = ["**/*"]', "everything"), ("files = []", "needs auto.files"),
                                      ('files = ["a"]\nmax_lines = 0', "max_lines"), ('files = ["a"]\ndeploy = "yes"', "true or false")])
def test_rules_that_would_let_everything_pass_are_refused(lab, steps, bad, why):
    path = demo.project(lab.folder / "p", steps, {"a.py": ""}, f"[auto]\napprove = true\n{bad}")
    with pytest.raises(config.ConfigError, match=why):
        config.load(path)


def test_the_agents_do_not_learn_the_rules(lab, small):
    lab.start(small, ON.replace('"stats.py"', '"stats.py", "only-the-owner-knows/*"'))
    assert lab.calls() and not any("only-the-owner-knows" in c["prompt"] or "only-the-owner-knows" in " ".join(c["argv"]) for c in lab.calls())


def test_it_is_pushed_but_not_deployed_without_you(lab, ready, person, capsys):     # noqa: F811
    head = ready("\n" + ON)
    assert finish(lab) == 0
    assert tip(ready.server) == head and not ready.target.exists() and "Not deployed" in capsys.readouterr().out
    assert cli.main(["ship", lab.s["id"]]) == 2 and not ready.target.exists()           # no person at a terminal
    person()
    assert cli.main(["ship", lab.s["id"]]) == 0 and ready.target.read_text().startswith(head)


def test_it_is_deployed_too_when_you_allow_that(lab, ready, capsys):                # noqa: F811
    head = ready("\n" + ON + "deploy = true\n")
    assert finish(lab) == 0 and ready.target.read_text().startswith(head)
