"""The eval must be right about the reviewer. Codex is a stand-in here, as everywhere in the tests."""
import json
import sys

import pytest

from roastloop import cli, config, review_eval, store
from roastloop.review_eval import CASES, load_cases, prove, score, share

# Reviews like a person who knows the answers: it blocks a change that adds one of these lines, at that line.
REVIEWER = '''
import json, os, sys
from pathlib import Path
mode, bugs, argv = sys.argv[1], json.loads(Path(sys.argv[2]).read_text()), sys.argv[3:]
if argv[0] == "sandbox":
    print("ran\\nproject"); sys.exit()
if argv[:2] == ["debug", "models"]:
    print("{}"); sys.exit()
prompt = sys.stdin.read()
with open(sys.argv[2] + ".calls", "a") as f:
    f.write(json.dumps({"prompt": prompt, "argv": argv, "cwd": os.getcwd(), "files": sorted(os.listdir("."))}) + "\\n")
if mode == "broken":
    print("usage limit", file=sys.stderr); sys.exit(1)
found = []
for name, line in bugs:
    path = Path(name)
    if mode != "blind" and path.exists() and line in path.read_text() and f"+" in prompt:
        at = next(i for i, x in enumerate(path.read_text().splitlines(), 1) if line in x)
        found = [{"severity": "blocking", "file": name, "line": at + (0 if mode == "good" else 40), "title": "wrong", "detail": "d", "evidence": "e"}]
if mode == "strict":
    found = [{"severity": "blocking", "file": "x.py", "line": 1, "title": "I do not like it", "detail": "d", "evidence": "e"}]
Path(argv[argv.index("-o") + 1]).write_text(json.dumps({"verdict": "changes" if found else "approve", "summary": "", "previous": [], "findings": found}))
print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 90, "output_tokens": 10}}))
'''


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("ROASTLOOP_HOME", str(tmp_path / "home"))
    cases = load_cases()
    (tmp_path / "reviewer.py").write_text(REVIEWER)
    (tmp_path / "bugs").write_text(json.dumps([[c.bug_file, c.bug_line] for c in cases]))

    def go(mode, cases=cases, trials=1, most=100):
        codex = config.Codex(command=[sys.executable, str(tmp_path / "reviewer.py"), mode, str(tmp_path / "bugs")])
        return review_eval.run_eval(codex, cases, trials, most, say=lambda t: None)
    go.cases = cases
    go.calls = lambda: [json.loads(x) for x in (tmp_path / "bugs.calls").read_text().splitlines()]
    return go


@pytest.mark.parametrize("case", load_cases(), ids=lambda c: c.name)
def test_every_case_has_a_proven_answer(case):
    assert prove(case, sys.executable) == []


def test_the_broken_line_is_only_in_the_broken_version():
    for c in load_cases():
        assert c.bug_line in c.files("bad")[c.bug_file] and c.bug_line not in c.files("good")[c.bug_file]


def test_a_good_reviewer_scores_full_marks(run):
    s = run("good")["score"]
    assert (s["caught"]["n"], s["right_place"]["n"], s["false_alarms"]["n"]) == (12, 12, 0)
    assert s["caught"]["of"] == s["false_alarms"]["of"] == 12 and s["tokens"] == 2400


def test_the_score_sees_through_bad_reviewers(run):
    blind, strict, lost = run("blind"), run("strict")["score"], run("wrong place")["score"]
    assert blind["score"]["caught"]["n"] == 0 and "Missed" in review_eval.text(blind) and "pay-again" in review_eval.text(blind)
    assert strict["caught"]["n"] == strict["false_alarms"]["n"] == 12 and strict["right_place"]["n"] == 0
    assert lost["caught"]["n"] == 12 and lost["right_place"]["n"] == 0


def test_codex_cannot_find_out_the_answer(run):
    out = run("good", run.cases[:3])
    for call in run.calls():
        rules = " ".join(call["argv"])
        assert f'"{CASES.parent}" = "deny"' in rules and str(review_eval.results_folder()) in rules
        assert "proof.py" not in call["files"] and "case.toml" not in call["files"]
        told = call["prompt"] + call["cwd"]
        assert not any(w in told for w in ("planted", "eval_case", "bug_line", *[c.name for c in run.cases]))
    assert len({c["cwd"] for c in run.calls()}) == len(out["results"]) == 6


def test_nothing_is_left_among_your_runs(run):
    out = run("good", run.cases[:2])
    assert store.runs() == [] and [p.name for p in store.home().iterdir()] == ["evals"]
    assert json.loads(open(out["path"]).read())["score"] == out["score"] and "caught 2/2" in review_eval.history()


def test_it_keeps_to_the_limit_and_stops_when_codex_does_not_answer(run):
    assert len(run("good", most=5)["results"]) == 5
    out = run("broken")
    assert len(out["results"]) == 2 and out["score"]["no_answer"] == 2 and out["score"]["caught"]["of"] == 0


def test_several_tries_ask_for_a_steady_reviewer():
    row = lambda case, blocked: {"case": case, "version": "bad", "blocked": blocked, "right_place": blocked, "error": "", "tokens": 1}
    s = score([row("a", True), row("a", True), row("b", True), row("b", False)])
    assert s["caught"]["n"] == 3 and (s["always_caught"]["n"], s["always_caught"]["of"]) == (1, 2)


def test_a_small_number_of_cases_gives_a_wide_range():
    few, many = share(12, 12), share(120, 120)
    assert few["high"] == 1.0 and 0.7 < few["low"] < 0.8 and many["low"] > 0.96
    assert share(0, 0)["low"] == 0.0


def test_it_asks_before_it_uses_your_plan(lab, steps, person, capsys, monkeypatch):
    from roastloop import demo
    file = demo.project(lab.folder / "p", steps, {"a.py": ""})
    monkeypatch.setattr(review_eval, "run_eval", lambda *a, **k: pytest.fail("started without a yes"))
    person("no")
    assert cli.main(["eval", str(file)]) == 2 and "24 reviews with gpt-6.3-astra at medium" in capsys.readouterr().out


def test_your_own_cases_are_checked(tmp_path, capsys):
    import shutil
    shutil.copytree(CASES / "order-fee", tmp_path / "mine" / "order-fee")
    assert cli.main(["eval", "--check", "--cases", str(tmp_path / "mine")]) == 0
    shutil.copy(tmp_path / "mine/order-fee/good/fees.py", tmp_path / "mine/order-fee/bad/fees.py")
    assert cli.main(["eval", "--check", "--cases", str(tmp_path / "mine")]) == 2         # the planted line is gone
    assert cli.main(["eval", "--check", "--cases", str(tmp_path / "none")]) == 2


# ---- on the board --------------------------------------------------------------------------------------------------
def test_the_board_shows_what_was_missed_first(run):
    from roastloop import board
    out = run("wrong place", most=100)
    (row,) = board.evals()
    assert row["caught"]["n"] == 12 and row["done"] == row["planned"] == 24 and not row["running"]
    detail = board.eval_detail(row["id"])
    assert [r["group"] for r in detail["reviews"]] == ["elsewhere"] * 12 + ["right"] * 12 and detail["reviews"][0]["planted"]
    run("blind")
    detail = board.eval_detail(board.evals()[0]["id"])
    assert detail["reviews"][0]["group"] == "missed" and all(not r["planted"] for r in detail["reviews"] if r["version"] == "good")
    assert board.eval_detail("../" + row["id"]) is None and out["path"].endswith(row["id"] + ".json")


def test_a_running_eval_is_seen_and_a_crashed_one_is_not_taken_for_one(run, monkeypatch):
    from roastloop import board
    seen, real = [], review_eval.review
    monkeypatch.setattr(review_eval, "review", lambda *a: seen.append(board.evals()) or real(*a))
    run("good", most=3)
    assert [(r["done"], r["planned"], r["running"]) for (r,) in seen] == [(0, 24, True), (1, 24, True), (2, 24, True)]
    assert not board.evals()[0]["running"]
    path = review_eval.results_folder() / (board.evals()[0]["id"] + ".lock")
    path.touch()                    # left behind by a crash: nobody holds it
    assert not board.evals()[0]["running"]


def test_an_eval_without_a_single_review_leaves_nothing(run, monkeypatch):
    def stop(*a):
        raise KeyboardInterrupt
    monkeypatch.setattr(review_eval, "review", stop)
    run("good")
    assert list(review_eval.results_folder().iterdir()) == []


def test_new_instructions_can_be_compared_with_old_ones_on_the_same_cases(run, monkeypatch):
    out = run("good", most=2)
    path = review_eval.results_folder() / "2026-01-01T000000+0000.json"
    old = {**json.loads(open(out["path"]).read()), "cases": "1a725bca9447"}
    del old["instructions"]
    path.write_text(json.dumps(old))                # as it was written before the two were kept apart
    new, before = review_eval.results()
    assert new["cases"] == before["cases"] == review_eval.fingerprint(load_cases()) and new["instructions"] != before["instructions"]
    monkeypatch.setattr(review_eval, "instructions", lambda: "changed")
    assert review_eval.fingerprint(load_cases()) == new["cases"]
