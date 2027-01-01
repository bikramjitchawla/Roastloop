"""The way through: what happens when, and who is told what."""
from roastloop import cli, controller, demo, store
from roastloop.demo import finding
from roastloop.gitops import Workspace


def review(*found, previous=(), verdict=None):
    blocking = any(f["severity"] == "blocking" for f in found) or any(p[1] == "open" for p in previous)
    return {"answer": {"verdict": verdict or ("changes" if blocking else "approve"), "summary": "", "findings": list(found),
                       "previous": [{"id": i, "status": s, "reason": r} for i, s, r in previous]}}


def dispute(i="C1", why="Only lists are ever passed", evidence="app.py line 9"):
    return {"answer": {"summary": "", "responses": [{"id": i, "action": "disputed", "explanation": why, "evidence": evidence}]}}


def test_a_finding_is_fixed_and_the_run_waits_for_approval(lab, steps):
    assert lab.start(steps) == "ready"
    assert lab.s["head"] == lab.s["verified"] == lab.s["reviewed"] != lab.s["base"]
    assert lab.finding("C1")["status"] == "resolved"
    assert [c["who"] for c in lab.calls()] == ["claude", "codex", "claude", "codex", "claude", "codex"]
    assert lab.s["usd"] == 0.36 and lab.s["tokens"] == 3300
    assert lab.run.audit() == []


def test_commits_are_in_your_name(lab, steps, monkeypatch, tmp_path):
    (tmp_path / "gitconfig").write_text("[user]\n\tname = Asha Rao\n\temail = asha@example.com\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    assert lab.start(steps) == "ready"
    log = Workspace(lab.run.folder, lab.s["branch"]).git("log", "--format=%an <%ae>, %cn <%ce>%n%b", f"{lab.s['base']}..{lab.s['head']}")
    assert log.count("Asha Rao <asha@example.com>, Asha Rao <asha@example.com>") == 1
    assert "Claude" not in log and f"roastloop run {lab.s['id']}" in log
    assert [e["data"]["agent"] for e in lab.run.events() if e["kind"] == "answer"] == ["claude", "codex"] * 3


def test_without_a_git_name_commits_still_work(lab, steps, monkeypatch, tmp_path):
    (tmp_path / "empty").write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "empty"))
    assert lab.start(steps) == "ready"
    assert Workspace(lab.run.folder, lab.s["branch"]).git("log", "-1", "--format=%an <%ae>", lab.s["head"]).strip() == "roastloop <roastloop@localhost>"


def test_both_agents_get_the_same_context_and_brief(lab, steps):
    (lab.folder / "p").mkdir()
    (lab.folder / "p" / "facts.md").write_text("Live trading is ON.")
    lab.start(steps, 'context = ["facts.md"]', {"stats.py": demo.CODE, "test_stats.py": demo.TEST, "AGENTS.md": "Never touch broker code."})
    shared = [c["prompt"].split("## Shared project context")[1].split("## The brief")[0] for c in lab.calls()]
    assert len(shared) == 6 and len(set(shared)) == 1
    assert "Live trading is ON." in shared[0] and "Never touch broker code." in shared[0]
    assert all("returns 0.0 for any empty sequence" in c["prompt"] for c in lab.calls())


def test_claude_sees_the_finding_and_codex_sees_the_answer(lab, steps):
    lab.start(steps)
    assert "An empty tuple still crashes" in lab.calls("claude")[2]["prompt"]
    last = lab.calls("codex")[2]["prompt"]
    assert "fixed. The check is now `if not numbers`" in last and "+    if not numbers:" in last


def test_failing_tests_go_back_to_claude_without_asking_codex(lab, steps):
    wrong = demo.CODE.replace("    return", "    if numbers == []:\n        return 1.0\n    return")
    steps["claude"].insert(1, {"write": {"stats.py": wrong, "test_stats.py": demo.NEW_TEST},
                               "answer": {"summary": "All tests pass.", "responses": []}})
    assert lab.start(steps) == "ready"
    assert [c["who"] for c in lab.calls()][:5] == ["claude", "codex", "claude", "claude", "codex"]
    assert "1.0 != 0.0" in lab.calls("claude")[2]["prompt"]


def test_tests_run_on_the_commit_and_not_on_leftovers(lab, steps):
    """A file that git ignores is not part of the change, so it must not help the tests pass either."""
    steps["claude"][1]["write"]["test_stats.py"] = "import helper\n" + demo.NEW_TEST
    steps["claude"][1]["write"]["helper.py"] = ""
    files = {"stats.py": demo.CODE, "test_stats.py": demo.TEST, ".gitignore": "helper.py\n"}
    lab.start(steps, "", files)
    assert "No module named 'helper'" in lab.calls("claude")[2]["prompt"]


def test_tests_that_fail_before_any_change_stop_the_run(lab, steps):
    assert lab.start(steps, files={"stats.py": demo.CODE, "test_stats.py": demo.TEST.replace("3]), 2", "3]), 5")}) == "failed"
    assert lab.s["reason_code"] == "baseline" and not lab.calls()


def test_a_weak_design_is_revised_before_any_code(lab, steps):
    steps["codex"].insert(0, review(finding("Wrong cause", "It is the caller", "app.py line 2")))
    revised = {**steps["claude"][0]["answer"], "approach": "Better", "responses": [
        {"id": "D1", "action": "fixed", "explanation": "Moved", "evidence": ""}]}
    steps["claude"].insert(1, {"answer": revised})
    steps["codex"][1] = review(previous=[("D1", "resolved", "ok")])
    assert lab.start(steps) == "ready"
    assert lab.finding("D1")["status"] == "resolved" and lab.s["design"]["approach"] == "Better"


def test_a_question_waits_for_the_owner_and_the_design_is_still_reviewed(lab, steps):
    steps["claude"].insert(0, {"answer": {**steps["claude"][0]["answer"], "questions": ["0.0 or None?"]}})
    assert lab.start(steps) == "needs_you"
    assert lab.s["reason_code"] == "questions" and not lab.calls("codex")
    assert "0.0 or None?" in (lab.run.folder / "report.md").read_text()
    controller.answer(lab.run, "0.0, as in the brief")
    assert lab.go() == "ready"
    assert "0.0, as in the brief" in lab.calls("claude")[1]["prompt"] and len(lab.calls("codex")) == 3


# ---- disagreement ----------------------------------------------------------------------------------------------
def disagree(lab, steps, after=()):
    steps["claude"] = [*steps["claude"][:2], dispute(), *after]
    steps["codex"] = [*steps["codex"][:2], review(previous=[("C1", "open", "Tuples are passed in report.py")]), steps["codex"][2]]
    assert lab.start(steps) == "needs_you"
    assert lab.s["reason_code"] == "disagree"


def test_a_disagreement_goes_to_the_owner_with_both_sides(lab, steps):
    disagree(lab, steps)
    page = (lab.run.folder / "report.md").read_text()
    assert "Only lists are ever passed" in page and "Tuples are passed in report.py" in page
    assert controller.blockers(lab.run)


def test_siding_with_claude_settles_the_run(lab, steps):
    disagree(lab, steps)
    controller.rule(lab.run, "c1", "drop", "Lists only")
    before = len(lab.calls())
    assert lab.go() == "ready" and len(lab.calls()) == before
    assert lab.finding("C1")["status"] == "dropped"


def test_siding_with_codex_makes_claude_fix_it(lab, steps):
    disagree(lab, steps, after=steps["claude"][2:])
    controller.rule(lab.run, "C1", "fix", "Any sequence")
    assert lab.go() == "ready"
    told = lab.calls("claude")[-1]["prompt"]
    assert "It is not open to dispute" in told and "must be fixed. Any sequence" in told


def test_codex_can_withdraw_a_finding(lab, steps):
    steps["claude"][2] = dispute()
    steps["codex"][2] = review(previous=[("C1", "withdrawn", "You are right")])
    assert lab.start(steps) == "ready"
    assert lab.finding("C1")["status"] == "withdrawn"


def test_the_last_allowed_round_ends_with_the_owner(lab, steps):
    steps["claude"] = steps["claude"][:2] + [
        {"write": {"stats.py": demo.FIRST + f"# {n}\n"}, "answer": {"summary": "", "responses": [
            {"id": "C1", "action": "fixed", "explanation": "now", "evidence": ""}]}} for n in range(9)]
    steps["codex"] = steps["codex"][:2] + [review(previous=[("C1", "open", "still")])] * 9
    assert lab.start(steps, "limits = {fix_rounds = 2}") == "needs_you"
    assert lab.s["reason_code"] == "rounds" and len(lab.calls("claude")) == 4
    controller.answer(lab.run, "Use `not numbers`")                       # one more try, not a fresh budget
    assert lab.go() == "needs_you" and len(lab.calls("claude")) == 5
    controller.extend(lab.run, rounds=2, calls=0, usd=0, lines=0)
    assert lab.go() == "needs_you" and len(lab.calls("claude")) == 7


def test_an_approval_with_a_blocking_finding_does_not_count(lab, steps):
    steps["codex"][1]["answer"]["verdict"] = "approve"
    lab.start(steps)
    assert len(lab.calls("claude")) == 3


def test_a_minor_finding_does_not_block_but_is_shown(lab, steps):
    steps["codex"][1] = review(finding("Name", "Could be clearer", "line 1", severity="minor"))
    assert lab.start(steps) == "ready"
    assert "C1, minor, open" in (lab.run.folder / "report.md").read_text()


def test_the_old_folder_is_taken_over_once(tmp_path, monkeypatch, capsys):
    """Settings, runs and a STOP file from when this was called ccloop must not be lost."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("ROASTLOOP_HOME", raising=False)
    old, new = tmp_path / ".ccloop", tmp_path / ".roastloop"
    (old / "projects" / "mine").mkdir(parents=True)
    (old / "STOP").touch()
    assert cli.main(["status"]) == 0 and "Moved your settings" in capsys.readouterr().err
    assert (new / "projects" / "mine").is_dir() and (new / "STOP").exists() and not old.exists()
    old.mkdir()
    assert store.adopt_old_home() == "" and old.exists() and (new / "STOP").exists()


def test_the_size_of_a_change_is_no_reason_to_stop(lab, steps):
    steps["claude"][1]["write"]["notes.txt"] = "line\n" * 5000
    assert lab.start(steps) == "ready"


def test_runs_started_in_the_same_second_stay_in_order(lab, steps):
    lab.start(steps)
    project = controller.Project.from_dict(lab.s["project"])
    ids = [controller.create_run(project, f"# Task {n}\n\n## Done when\n\n- x\n").state["id"] for n in "cab"]
    assert [r.state["id"] for r in store.runs()][1:] == ids


def test_a_run_that_nobody_works_on_is_shown_as_paused(lab, steps, capsys):
    from roastloop import board, report
    assert lab.start(steps, "limits = {agent_calls = 2}") == "needs_you"
    controller.extend(lab.run, rounds=0, calls=9, usd=0, lines=0)
    resume = f"roastloop resume {lab.s['id']}"
    cli.main(["status"])
    assert f"paused, continue with: {resume}" in capsys.readouterr().out
    cli.main(["status", lab.s["id"]])
    said = capsys.readouterr().out
    assert "paused, nobody is working on it" in said and resume in said
    page = board.detail(lab.run)
    assert page["status"] == "paused" and "Paused" in page["live"]["text"] and resume in page["live"]["detail"] and any(resume in x for x in page["next"])
    with lab.run.lock():                # now somebody is
        page = board.detail(lab.run)
        assert page["status"] == "running" and page["next"] == [] and "Claude is" in page["live"]["text"]
        cli.main(["status"])
        assert "paused" not in capsys.readouterr().out and report.next_steps(lab.run) == []
    assert lab.go() == "ready" and board.row(lab.run)["status"] == "ready"




def test_resume_goes_on_at_once(lab, steps, person, capsys):
    lab.start(steps, "limits = {agent_calls = 2}")
    person()
    assert cli.main(["extend", lab.s["id"], "--calls", "9", "--resume"]) == 0
    assert store.find(lab.s["id"]).state["status"] == "ready" and "It goes on now" in capsys.readouterr().out


def test_resume_waits_while_something_is_left_to_decide(lab, steps, person, capsys):
    disagree(lab, steps, after=steps["claude"][2:])
    before = len(lab.calls())
    person()
    assert cli.main(["extend", lab.s["id"], "--calls", "9", "--resume"]) == 0
    assert "Still to settle" in capsys.readouterr().out and len(lab.calls()) == before
    assert cli.main(["rule", lab.s["id"], "C1", "fix", "--resume"]) == 0
    assert store.find(lab.s["id"]).state["status"] == "ready"


def test_after_approval_land_comes_first(lab, steps):
    from roastloop import report
    lab.start(steps)
    controller.approve(lab.run, lab.s["head"])
    first, push, new, *_ = report.next_steps(lab.run)
    assert f"roastloop land {lab.s['id']}" in first and "that updates it" in push and "push origin main" in push and "new pull request" in new
    assert all(x.count("`") in (0, 2) for x in report.next_steps(lab.run))          # the board shows one command per line


def repeated_failure(steps):
    wrong = demo.FIRST.replace("return 0.0", "return 1.0")
    broken = [{"write": {"stats.py": wrong + f"# try {n}\n", "test_stats.py": demo.NEW_TEST},
               "answer": {"summary": "same regression", "responses": []}} for n in range(2)]
    revised = {"answer": {**steps["claude"][0]["answer"], "approach": "Use a falsy sequence check", "tests": []}}
    steps["claude"][1:1] = [*broken, revised]
    steps["codex"].insert(1, review())
    return steps


def test_repeated_failure_gets_one_reviewed_replan(lab, steps):
    assert lab.start(repeated_failure(steps)) == "ready"
    calls = lab.calls()
    assert [c["who"] for c in calls[:6]] == ["claude", "codex", "claude", "claude", "claude", "codex"]
    assert "1.0 != 0.0" in calls[4]["prompt"] and "1.0 != 0.0" in calls[5]["prompt"]
    assert lab.s["design"]["tests"] and lab.s["fix_rounds"] == 3
    assert len([e for e in lab.run.events() if e["kind"] == "replan"]) == 1
    assert lab.run.audit() == []


def test_replan_preserves_call_limit_and_resumes_at_review(lab, steps):
    assert lab.start(repeated_failure(steps), "limits = {agent_calls = 5}") == "needs_you"
    assert lab.s["reason_code"] == "calls" and lab.s["stage"] == "design_review"
    controller.extend(lab.run, 0, 6, 0, 0)
    assert lab.go() == "ready" and lab.calls()[5]["who"] == "codex"


def test_transient_retry_recorded(lab, steps):
    steps["claude"].insert(0, {"error": "503 service unavailable"})
    assert lab.start(steps) == "ready"
    backoff, = [e["data"] for e in lab.run.events() if e["kind"] == "backoff"]
    assert backoff["seconds"] == 1 and backoff["agent"] == "claude"


def test_workspace_answer_is_bound_to_question(lab, steps):
    from roastloop import owner
    steps["claude"].insert(0, {"answer": {**steps["claude"][0]["answer"], "questions": ["0 or None?"]}})
    assert lab.start(steps) == "needs_you"
    req = dict(owner.review(lab.run), action="answer", text="Return 0")
    assert req["questions"] == ["0 or None?"]
    owner.decide(lab.run, req)
    assert lab.s["notes"][-1] == "Return 0"
    assert lab.go() == "ready"


def test_workspace_rule_requires_a_contested_finding(lab, steps):
    from roastloop import owner
    import pytest
    disagree(lab, steps)
    req = dict(owner.review(lab.run), action="rule", text="Lists only", finding="C1", decision="drop")
    with pytest.raises(store.RunError):
        owner.decide(lab.run, dict(req, finding="C2"))
    owner.decide(lab.run, req)
    assert lab.go() == "ready" and lab.finding("C1")["status"] == "dropped"
