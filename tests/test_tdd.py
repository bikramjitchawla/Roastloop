"""Tests first: they must fail before the change, pass after it, and notice when a piece of it is gone.
That nobody can cheat here is in test_guardrails.py."""
import copy

import pytest

from roastloop import board, config, controller, demo, tdd
from roastloop.gitops import Workspace

ON = "[tdd]\nfirst = true"
WEAK = demo.TEST + "\n    def test_empty_list(self):\n        self.assertTrue(True)\n"
SPLIT = demo.CODE.replace("def average(numbers):", "def average(numbers, places=None):").replace(
    "    return sum(numbers) / len(numbers)", "    if not numbers:\n        return 0.0\n    result = sum(numbers) / len(numbers)\n\n\n\n    if places is not None:\n        result = round(result, places)\n    return result")


@pytest.fixture
def steps():
    return copy.deepcopy(demo.scenario(first=True))


def files_of(lab, before, commit):
    return [c.path for c in Workspace(lab.run.folder, lab.s["branch"]).changes(before, commit)]


def events(lab, kind):
    return [e["data"] for e in lab.run.events() if e["kind"] == kind]


def test_the_tests_come_first_and_are_seen_to_fail(lab, steps):
    assert lab.start(steps, ON) == "ready"
    commits = events(lab, "commit")
    assert [c["what"] for c in commits] == ["tests", "build", "fix"]
    assert files_of(lab, lab.s["base"], commits[0]["commit"]) == ["test_stats.py"] and files_of(lab, commits[0]["commit"], commits[1]["commit"]) == ["stats.py"]
    assert all(r["ok"] for r in events(lab, "red"))
    write, build = (c["prompt"] for c in lab.calls("claude")[1:3])
    assert "You write the tests first" in write and "written first and fail today" in build and "ZeroDivisionError" in build
    assert "one at a time. Each time a test failed" in lab.calls("codex")[1]["prompt"]
    assert "Held by a test:** 1 of 1" in (lab.run.folder / "report.md").read_text()


def test_tests_that_pass_today_go_back(lab, steps):
    steps["claude"].insert(1, {"write": {"test_stats.py": WEAK}, "answer": {"summary": "", "responses": []}})
    assert lab.start(steps, ON) == "ready"
    assert "already pass on today's code" in lab.calls("claude")[2]["prompt"]
    assert [r["ok"] for r in events(lab, "red")][:2] == [False, True] and len(events(lab, "commit")) == 4
    ws = Workspace(lab.run.folder, lab.s["branch"])
    assert "assertTrue(True)" not in ws.git("log", "-p", f"{lab.s['base']}..{lab.s['head']}")       # the useless ones are not in the history


def test_a_secret_in_the_tests_step_is_thrown_away_too(lab, steps):
    steps["claude"].insert(1, {"write": {"test_stats.py": "KEY = 'ghp_" + "a1B2" * 9 + "'\n" + demo.NEW_TEST}, "answer": {"summary": "", "responses": []}})
    assert lab.start(steps, ON) == "needs_you" and lab.s["reason_code"] == "secret" and lab.s["head"] == lab.s["base"]
    controller.answer(lab.run, "No keys")
    assert lab.go() == "ready" and events(lab, "commit")[0]["what"] == "tests"


def test_a_place_that_no_test_notices_is_shown_to_codex_and_to_you(lab, steps):
    steps["claude"][2]["write"]["stats.py"] = steps["claude"][3]["write"]["stats.py"] = SPLIT
    assert lab.start(steps, ON) == "ready"
    found = lab.s["unnoticed"]
    assert [(p["file"], p["line"], p["text"]) for p in found["places"]] == [("stats.py", 9, "if places is not None:")] and found["left"] == 0
    assert "For these, no test failed:\n\n- `stats.py` line 9" in lab.calls("codex")[1]["prompt"]
    assert "No test notices `stats.py:9`" in (lab.run.folder / "report.md").read_text()
    assert any("No test notices 1 changed place: stats.py:9" in n for n in board.gate(lab.run)["notes"])


def test_the_number_of_places_is_limited(lab, steps):
    steps["claude"][2]["write"]["stats.py"] = steps["claude"][3]["write"]["stats.py"] = SPLIT
    lab.start(steps, ON + "\nplaces = 1")
    assert lab.s["unnoticed"]["tried"] == 1 and lab.s["unnoticed"]["left"] > 1 and "more were not tried" in lab.calls("codex")[1]["prompt"]


@pytest.mark.parametrize("files, tests, step", [
    (["stats.py", "test_stats.py"], ["an empty list"], "tests"), (["`stats.py`: the early return"], ["x"], "tests"), (["test_stats.py"], ["x"], "build"),
    (["README.md"], ["x"], "build"), (["stats.py"], [], "build"), (["stats.py"], [" "], "build"), (["test_stats.py (new)", "docs/a.md"], ["x"], "build")])
def test_when_there_is_nothing_to_write_first(files, tests, step):
    project = config.Project(name="x", repo="/r", tests=["test_*.py"])
    assert tdd.first_step({"project": project.to_dict(), "design": {"files": files, "tests": tests}}) == step


def test_a_text_change_needs_no_tests(lab, steps):
    steps["claude"] = [{"answer": {**steps["claude"][0]["answer"], "files": ["README.md"], "tests": []}},
                       {"write": {"README.md": "Hello\n"}, "answer": {"summary": "", "responses": []}}]
    steps["codex"] = [steps["codex"][0], {"answer": {"verdict": "approve", "summary": "", "findings": [], "previous": []}}]
    assert lab.start(steps, ON) == "ready" and events(lab, "red") == events(lab, "places") == []


def test_a_change_without_the_tests_it_promised(lab, steps):
    """Tests only for what works already: the plan names tests, so the script wants to see them."""
    steps["claude"][0]["answer"]["files"] = ["README.md"]
    del steps["claude"][1]
    steps["claude"].insert(2, {"write": {"stats.py": demo.FIRST, "test_stats.py": demo.NEW_TEST}, "answer": {"summary": "", "responses": []}})
    assert lab.start(steps, ON) == "ready" and "has no new or changed test" in lab.calls("claude")[2]["prompt"]


def test_remarks_are_no_places(lab, steps):
    text = "# a remark\n" + demo.SECOND
    steps["claude"][2]["write"]["stats.py"] = steps["claude"][3]["write"]["stats.py"] = text
    lab.start(steps, ON)
    ws = Workspace(lab.run.folder, lab.s["branch"])
    assert [p["line"] for p in tdd.places(ws, lab.s["base"], lab.s["head"], controller.Controller(lab.run).project)] == [4]
    for line, remark in (("#include <x>", False), ("#define A", False), ("# note", True), ("*args = 1", False), (" * note", True), ("", True), ("x = 1  # y", False), ("from . import a", True), ("import os", True), ("important = 1", False)):
        assert bool(tdd._REMARK.match(line)) == remark, line


BLOCK = '''@cached
def fee(amount, kind):
    """Text that is no code.

    if this were code: it would be wrong
    """
    if amount < 0:
        raise ValueError(amount)
    rate = RATES[kind]
    if kind == "big":
        rate = rate / 2
    else:
        rate = rate * 1
    # a remark
    log(
        "fee", amount,
    )
    total = amount * rate
    return round(total, 2)


def other():
    return 1
'''


def test_a_long_block_is_taken_apart_and_a_short_one_is_not():
    rows = tdd._no_prose(list(enumerate(BLOCK.split("\n"), 1)))
    assert [(p[0][0], next(t.strip() for _, t in p if not tdd._REMARK.match(t))) for p in tdd._pieces(rows)] == [
        (7, "if amount < 0:"), (9, "rate = RATES[kind]"), (10, 'if kind == "big":'), (15, "log("), (18, "total = amount * rate"), (19, "return round(total, 2)"),
        (22, "def other():")]
    braces = ["function f(a) {", *[f"  step{n}(a);" for n in range(7)], "  if (a) {", "    b();", "  }", "}"]
    parts = tdd._pieces(list(enumerate(braces, 1)))
    assert len(parts) == 8 and [t for _, t in parts[-1]] == ["  if (a) {", "    b();", "  }"]


def test_too_many_places_are_sampled_from_the_whole_change():
    assert tdd._spread(list(range(100)), 4) == [0, 25, 50, 75] and tdd._spread([1, 2], 4) == [1, 2]


def test_taking_out_a_place_gives_the_old_lines_back(lab, steps):
    steps["claude"][2]["write"]["stats.py"] = steps["claude"][3]["write"]["stats.py"] = SPLIT
    lab.start(steps, ON)
    ws, base, head = Workspace(lab.run.folder, lab.s["branch"]), lab.s["base"], lab.s["head"]
    first = tdd.places(ws, base, head, controller.Controller(lab.run).project)[0]
    changed = ws.git("show", f"{ws.without(head, first['file'], first['start'], first['count'], first['old'])}:stats.py")
    assert changed == SPLIT.replace("def average(numbers, places=None):", "def average(numbers):")


def test_new_and_deleted_files_can_be_taken_out(lab, steps):
    lab.start(steps, ON, {"stats.py": demo.CODE, "test_stats.py": demo.TEST, "old.py": "x = 1\n"})
    ws = Workspace(lab.run.folder, lab.s["branch"])
    before = (ws.head(), sorted(p.name for p in ws.tree.iterdir()))
    base, head = lab.s["base"], lab.s["head"]
    tree = ws.with_old(head, base, ["stats.py", "never-there.py"])
    assert ws.git("show", f"{tree}:stats.py") == demo.CODE and "test_empty_list" in ws.git("show", f"{tree}:test_stats.py")
    assert (ws.head(), sorted(p.name for p in ws.tree.iterdir())) == before


def test_it_can_be_switched_off(lab):
    assert lab.start(demo.scenario(), "[tdd]\nfirst = false") == "ready" and events(lab, "red") == events(lab, "places") == []


@pytest.mark.parametrize("text", ["first = 1", "places = -1", "places = true", "tests = 3"])
def test_settings_that_make_no_sense(lab, text):
    with pytest.raises(config.ConfigError):
        lab.start(demo.scenario(), f"[tdd]\n{text}")


def test_the_board_tells_the_story(lab, steps):
    lab.start(steps, ON)
    story = [f["text"] for f in board.frames(lab.run)]
    assert story[4:9] == ["Claude wrote the tests first, in 1 file", "The tests fail without the change, as they should", "Claude made the change, in 1 file",
                          "1 of 1 changed places are held by a test", "The tests pass"] or story[4:9] == [
                          "Claude wrote the tests first, in 1 file", "The tests fail without the change, as they should", "Claude made the change, in 1 file",
                          "The tests pass", "1 of 1 changed places are held by a test"]
    assert "Claude fixed it, in 2 files" in story
    lab.s.update(status="running", stage="tests")
    with lab.run.lock():
        assert board.row(lab.run)["station"] == "build" and "writing the tests first" in board._live(lab.run, 0)["text"]


def test_hanging_new_test_is_rewritten_before_build(lab, steps):
    steps["claude"].insert(1, {"write": {"test_stats.py": demo.TEST + "\nwhile True: pass\n"},
                               "answer": {"summary": "Try a test", "responses": []}})
    assert lab.start(steps, "[limits]\nverify_minutes = 0.025\n" + ON) == "ready"
    assert "the tests do not come to an end" in lab.calls("claude")[2]["prompt"]
    assert "while True" not in Workspace(lab.run.folder, lab.s["branch"]).show(lab.s["head"], "test_stats.py")


def regression_case(lab, failure):
    # The old code hangs or exits only for the new test. Git finds one real replacement.
    old = demo.SECOND.replace("return 0.0", failure)
    scenario = demo.scenario()
    scenario["claude"][1]["write"]["stats.py"] = demo.SECOND
    scenario["codex"][1] = scenario["codex"][0]
    assert lab.start(scenario, "[limits]\nverify_minutes = 0.025",
                     {"stats.py": old, "test_stats.py": demo.TEST}) == "ready"
    return (config.load(lab.file), Workspace(lab.run.folder, lab.s["branch"]), lab.s["base"], lab.s["head"])


def test_timeout_without_the_fix_counts_as_a_failure(lab, tmp_path):
    case = regression_case(lab, "while True: pass")
    assert tdd.fails_without(*case, tmp_path, lambda: False)


@pytest.mark.parametrize("failure", ["while True: pass", "import os; os.kill(os.getpid(), 9)",
                                     "import os; os._exit(137)", "import os; os._exit(143)"])
def test_mutation_hang_or_kill_is_noticed(lab, tmp_path, failure):
    case = regression_case(lab, failure)
    assert tdd.unnoticed(*case, tmp_path, lambda: False) == {"tried": 1, "left": 0, "places": []}
