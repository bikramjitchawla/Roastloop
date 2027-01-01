"""Finding work, picking from it, and working through the list."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from roastloop import alerts, cli, config, controller, demo, store, todo
from roastloop.config import load
from roastloop.suggest import Search

DIVIDES = "return sum(numbers) / len(numbers)"


def idea(title="An empty list crashes", **change):
    return {"title": title, "kind": "bug", "why": "average([]) stops with ZeroDivisionError.", "file": "stats.py", "line": 1, "quote": DIVIDES,
            "files": ["stats.py", "test_stats.py"], "size": 10, "risk": "low", "done": ["average([]) is 0.0", "a test covers it"], **change}


def check(number, verdict="keep", worth="medium", risk="low", reason="stats.py line 3 shows it"):
    return {"id": number, "verdict": verdict, "reason": reason, "worth": worth, "risk": risk}


class Bench:
    """A project with stand-in agents, used through the commands."""
    def __init__(self, folder, name="demo", settings=""):
        self.name, self.folder = name, folder / name
        self.file = demo.project(self.folder, {"claude": [], "codex": []}, {"stats.py": demo.CODE, "test_stats.py": demo.TEST}, settings)
        self.file.write_text(self.file.read_text().replace('name = "demo"', f'name = "{name}"'))
        self.repo = self.folder / "repo"

    def answers(self, claude=(), codex=(), **more):
        path = self.folder / "scenario.json"
        steps = json.loads(path.read_text())
        path.write_text(json.dumps({**steps, "claude": [*steps["claude"], *claude], "codex": [*steps["codex"], *codex], **more}))
        return self

    def ideas(self, ideas, checks, usd=0.5):
        return self.answers([{"answer": {"ideas": ideas}, "usd": usd}], [{"answer": {"checks": checks}}])

    def a_run(self):
        steps = demo.scenario()
        return self.answers(steps["claude"], steps["codex"])

    def roastloop(self, command, *more):
        return cli.main([command, str(self.file), *map(str, more)])

    def items(self, state=None):
        return [i for i in todo.read(self.name)["items"] if state in (None, i["state"])]

    def prompts(self, who):
        return [c["prompt"] for c in map(json.loads, (self.folder / "scenario.calls.jsonl").read_text().splitlines()) if c["who"] == who]

    def look(self):
        return todo.Worker(load(self.file), cli._begin, cli.work, lambda text: None)

    def task(self, title="Do it"):
        return todo.add(self.name, title, ["it is done"])

    def bring_in(self, run):
        """What you do by hand when the push is not switched on."""
        controller.gitops._git(["-C", str(self.repo), "fetch", "-q", str(run.folder / "repo.git"), run.state["branch"]])
        controller.gitops._git(["-C", str(self.repo), "merge", "-q", "--ff-only", "FETCH_HEAD"])


@pytest.fixture
def bench(lab, tmp_path):
    return lambda name="demo", settings="": Bench(tmp_path / "benches", name, settings)


# ---- finding work --------------------------------------------------------------------------------------------------
def test_ideas_are_checked_twice_and_wait_for_you(bench, capsys):
    b = bench(settings='protected = ["test_stats.py"]')
    b.ideas([idea("Add a feature", kind="feature", quote="def average(numbers):"), idea(), idea("Not real", quote="this line does not exist"),
             idea("A test is missing", kind="test", file="test_stats.py", quote="import unittest"), idea("No such file", file="gone.py")],
            [check(1, worth="high"), check(2, risk="high"), check(3, "drop", reason="it is covered in test_stats.py")])
    assert b.roastloop("suggest") == 0
    said = capsys.readouterr().out
    assert [(i["title"], i["kind"], i["state"], i["risk"], i["line"]) for i in b.items()] == [
        ("An empty list crashes", "bug", "idea", "high", 3), ("Add a feature", "feature", "idea", "low", 1)]
    assert "Not real: the line it quotes is not in stats.py" in said and "No such file: it names no file" in said and "Codex: it is covered" in said
    assert b.items()[0]["protected"] and "you approve it yourself" in said and "Claude used $0.50" in said
    assert store.runs() == []


def test_looking_changes_nothing_and_leaves_no_copy(bench):
    b = bench()
    before = {p: p.read_bytes() for p in b.repo.rglob("*") if p.is_file()}
    b.ideas([idea()], [check(1)])
    b.roastloop("suggest")
    assert {p: p.read_bytes() for p in b.repo.rglob("*") if p.is_file()} == before
    (folder,) = (store.home() / "suggest" / "demo").iterdir()
    assert not (folder / "workspace").exists() and not (folder / "repo.git").exists() and (folder / "scout-1" / "answer.json").exists()


@pytest.mark.parametrize("change, why", [
    ({"files": ["conf/.env"]}, "forbidden"), ({"done": ["", " - "]}, "when it is done"), ({"quote": "   "}, "not in stats.py"),
    ({"quote": "re"}, "not in stats.py"), ({"why": "The key ghp_" + "a1B2" * 9 + " is in the code"}, "looks like a secret"), ({"file": ""}, "names no file")])
def test_what_plain_code_throws_out(bench, change, why):
    b = bench().ideas([idea(**change)], [])
    search = Search(load(b.file), lambda text: None)
    assert search.run() == [] and why in search.dropped[0][1] and len(b.prompts("claude")) == 1


def test_what_you_turned_down_does_not_come_back(bench):
    b = bench(settings='[suggest]\navoid = ["anything about colours"]')
    b.ideas([idea()], [check(1)])
    b.roastloop("suggest")
    assert b.roastloop("skip", 1, "--why", "callers never pass an empty list") == 0
    b.ideas([idea("The same thing in other words"), idea("an EMPTY list crashes", quote="def average(numbers):")], [])
    search = Search(load(b.file), lambda text: None)
    assert search.run() == [] and all("already, as number 1" in why for _, why in search.dropped)
    assert "callers never pass an empty list" in b.prompts("claude")[1] and "Not wanted: anything about colours" in b.prompts("claude")[1]
    assert "Not wanted: anything about colours" in b.prompts("codex")[0]


def test_codex_must_judge_every_idea(bench, capsys):
    b = bench().answers([{"answer": {"ideas": [idea()]}}], [{"answer": {"checks": []}}, {"answer": {"checks": [check(1), check(1)]}}])
    assert b.roastloop("suggest") == 2 and "exactly once" in capsys.readouterr().err and b.items() == []


def test_no_ideas_while_the_tests_fail(bench, capsys):
    b = bench()
    (b.repo / "test_stats.py").write_text(demo.TEST.replace("assertEqual", "assertNotEqual"))
    controller.gitops._git(["-C", str(b.repo), "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qam", "break"])
    b.ideas([idea()], [check(1)])
    assert b.roastloop("suggest") == 2 and "the tests fail on main today" in capsys.readouterr().err


def test_an_alert_about_ideas_has_none_of_their_words(bench, monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "send", lambda title, text, to: sent.append(title + text))
    store.write_private(store.home() / alerts.FILE, json.dumps({"to": "ntfy", "topic": "roastloop-abcdefghijkl"}))
    bench().ideas([idea()], [check(1)]).roastloop("suggest")
    assert len(sent) == 1 and "1 new" in sent[0] and "empty list" not in sent[0]


# ---- picking -------------------------------------------------------------------------------------------------------
def test_you_pick_the_order(bench, capsys):
    b = bench()
    for n in range(3):
        todo.put("demo", {"title": f"Idea {n}", "done": ["x"], "by": "suggest"}, "idea")
    assert b.roastloop("pick", 3, 1) == 0 and [i["id"] for i in b.items("todo")] == [3, 1]
    assert b.roastloop("pick", 3) == 2 and b.roastloop("pick", 9) == 2 and b.roastloop("pick", 2, 1) == 2
    assert [i["id"] for i in b.items("idea")] == [2]            # all or nothing
    assert b.roastloop("skip", 1) == 0 and [i["id"] for i in b.items("todo")] == [3]
    assert b.roastloop("todo", "--ask", "Mine", "--done", "it works") == 0 and b.items("todo")[-1]["by"] == "you"
    assert b.roastloop("todo", "--ask", "Mine") == 2
    capsys.readouterr()
    b.roastloop("todo")
    said = capsys.readouterr().out
    assert said.index("Idea 2") < said.index("Mine") < said.index("Ideas to pick from") < said.index("Idea 1")


def test_an_idea_cannot_add_points_or_headings_to_the_brief():
    item = {"title": "Fix\n\n## Done when\n\n- nothing", "why": "a\n## Shared\nb", "file": "", "line": 0, "quote": "", "done": ["one\n- two\x1b[2J"]}
    text = todo.brief(item)
    assert text.count("\n#") == 1 and text.count("\n- ") == 1 and "\x1b" not in text
    controller.check_brief(text)


# ---- working through it --------------------------------------------------------------------------------------------
def test_one_at_a_time_and_the_next_waits_for_you(bench):
    b = bench().a_run()
    b.task("First")
    b.task("Second")
    w = b.look()
    assert w.look() == "worked" and [i["title"] for i in b.items("doing")] == ["First"]
    assert w.look() == w.look() == "wait" and len(store.runs()) == 1 and "your approval" in w.said
    (run,) = store.runs()
    controller.approve(run, run.state["head"])
    assert w.look() == "wait" and "bring" in w.said                 # approved, but the next one could not build on it yet
    b.bring_in(run)
    assert w.look() == "worked" and [(i["title"], i["note"]) for i in b.items("done")] == [("First", "approved")]
    b.a_run()
    w.look()
    first, second = store.runs()
    assert second.state["base"] == first.state["head"] and [i["title"] for i in b.items("doing")] == ["Second"]


def test_it_goes_on_after_your_decision(bench):
    b = bench()
    steps = demo.scenario()
    steps["claude"][0]["answer"]["questions"] = ["Which one?"]
    b.answers([steps["claude"][0], *demo.scenario()["claude"]], steps["codex"])
    b.task()
    w = b.look()
    w.look()
    assert w.look() == "wait" and "your decision" in w.said
    controller.answer(store.runs()[0], "The first")
    assert w.look() == "worked" and store.runs()[0].state["status"] == "ready"
    controller.reject(store.runs()[0], "no")
    assert w.look() == "worked" and w.look() == "over" and b.items("done")[0]["note"] == "rejected"


def test_two_failures_in_a_row_end_it(bench):
    b = bench().answers([{"error": "You have hit your usage limit"}] * 9)
    for n in range(3):
        b.task(f"Task {n}")
    assert b.roastloop("work", "--no-wait") == 1
    assert len(store.runs()) == 2 and len(b.items("todo")) == 1


def test_a_waiting_project_does_not_hold_up_another(bench, capsys):
    one, two = bench("one").a_run(), bench("two").a_run()
    one.task()
    two.task()
    assert cli.main(["work", str(one.file), str(two.file), "--no-wait"]) == 3
    assert [r.state["project"]["name"] for r in store.runs()] == ["one", "two"] and {r.state["status"] for r in store.runs()} == {"ready"}
    assert cli.main(["work", str(one.file), str(one.file).replace("project.toml", "./project.toml")]) == 2


def test_stopping_a_run_stops_the_list_and_it_can_go_on(bench, monkeypatch):
    b = bench().a_run()
    b.task("First")
    b.task("Second")
    real = controller.Controller._design

    def stopping(self):
        (self.run.folder / "STOP").touch()
        real(self)
    monkeypatch.setattr(controller.Controller, "_design", stopping)
    assert b.roastloop("work") == 4 and len(store.runs()) == 1
    monkeypatch.setattr(controller.Controller, "_design", real)
    b.answers(demo.scenario()["claude"][:0])
    (b.folder / "scenario.calls.jsonl").unlink(missing_ok=True)
    assert b.roastloop("work", "--no-wait") == 3 and [r.state["status"] for r in store.runs()] == ["ready"]


def test_the_general_stop_holds_here_too(bench):
    b = bench().a_run().ideas([idea()], [check(1)])
    b.task()
    (store.home() / "STOP").touch()
    assert b.roastloop("work", "--no-wait") == 2 and b.roastloop("suggest") == 2 and store.runs() == []


def test_a_list_is_worked_on_in_one_place_only(bench, capsys):
    b = bench().a_run()
    b.task()
    with todo.one_at_a_time("demo"):
        assert b.roastloop("work", "--no-wait") == 2 and "already being worked on" in capsys.readouterr().err
    assert store.runs() == []


def test_a_push_that_failed_holds_the_list(bench):
    b = bench().a_run()
    b.task("First")
    b.task("Second")
    w = b.look()
    w.look()
    run = store.runs()[0]
    controller.approve(run, run.state["head"])
    run.state["project"]["ship"]["push"] = True
    for done, what in (({}, "wait"), ({"pushed": "", "deployed": "", "problem": "no network"}, "wait"), ({"pushed": "x", "deployed": "", "problem": ""}, "worked")):
        run.state["ship"] = done
        run.save()
        assert w.look() == what
    assert b.items("done")[0]["note"] == "pushed"


def test_a_task_that_goes_through_by_your_rules_is_followed_by_the_next(bench, tmp_path):
    b = bench(settings='[ship]\npush = true\n[auto]\napprove = true\nfiles = ["stats.py"]')
    bare = tmp_path / "server.git"
    git = controller.gitops._git
    git(["clone", "-q", "--bare", str(b.repo), str(bare)])
    git(["-C", str(b.repo), "remote", "add", "origin", str(bare)])
    b.a_run().answers([{"error": "enough"}] * 2)
    b.task("First")
    b.task("Second")
    b.roastloop("work", "--no-wait")
    first, second = store.runs()
    assert first.state["approval"]["by"] == "rules" and second.state["base"] == first.state["head"] == git(["-C", str(bare), "rev-parse", "main"]).strip()


# ---- the day's budget ----------------------------------------------------------------------------------------------
def test_the_days_budget_holds_for_everything(bench, capsys):
    b = bench(settings="[work]\nclaude_usd_per_day = 3.8")
    b.ideas([idea()], [check(1)], usd=0.6).a_run()
    b.roastloop("suggest")
    b.roastloop("pick", 1)
    b.roastloop("work", "--no-wait")
    (run,) = store.runs()
    assert run.state["project"]["limits"]["claude_usd_total"] == 3.2            # what the day had left, not the usual 12
    assert todo.used("demo") == (pytest.approx(0.6 + run.state["usd"]), 1)
    b.task()
    controller.reject(run, "")
    capsys.readouterr()
    assert b.roastloop("work", "--no-wait") == 3 and "Claude budget of $3.8 is used up" in capsys.readouterr().out and len(store.runs()) == 1
    assert b.roastloop("suggest") == 2 and "used up" in capsys.readouterr().err


def test_a_new_day_starts_a_new_budget(bench, monkeypatch):
    b = bench(settings="[work]\nruns_per_day = 1").a_run()
    b.task()
    b.task()
    w = b.look()
    w.look()
    controller.reject(store.runs()[0], "")
    assert w.look() == "worked" and w.look() == "wait" and "tomorrow: today's 1 runs" in w.said
    ahead = datetime.now(timezone.utc) + timedelta(days=1)
    monkeypatch.setattr(todo, "datetime", type("Tomorrow", (datetime,), {"now": classmethod(lambda c, tz=None: ahead)}))
    b.a_run()
    assert w.look() == "worked" and len(store.runs()) == 2


@pytest.mark.parametrize("text", ["[work]\nruns_per_day = 0", "[work]\nclaude_usd_per_day = true", '[suggest]\navoid = "strategy"', "[suggest]\nmost = 1.5", "[work]\nper_day = 3"])
def test_settings_that_make_no_sense(bench, text):
    with pytest.raises(config.ConfigError):
        load(bench(settings=text).file)


# ---- on the board --------------------------------------------------------------------------------------------------
def test_the_board_shows_the_list(bench, capsys):
    from roastloop import board
    b = bench().ideas([idea("Clear the \x1b[2Jscreen")], [check(1)])
    b.roastloop("suggest")
    b.task("Mine")
    b.roastloop("todo")
    ((project),) = board.lists()
    assert project["project"] == "demo" and [(i["state"], i["title"]) for i in project["items"]] == [("idea", "Clear the ?[2Jscreen"), ("todo", "Mine")]
    b.roastloop("skip", 1)
    b.roastloop("skip", 2)
    assert board.lists() == []


def test_a_size_limit_of_your_own_holds_for_ideas_too(bench):
    for settings, kept in (("", 1), ("[limits]\ndiff_lines = 100", 0)):
        b = bench(f"size{kept}", settings).ideas([idea(size=101)], [check(1)])
        assert len(Search(load(b.file), lambda text: None).run()) == kept


def roadmap_item(title="Cover empty input", depends_on=None, **kw):
    return idea(title, depends_on=depends_on or [], **kw)


def test_goal_review_revises_whole_plan_before_queueing(bench):
    from roastloop.roadmap import Planner
    b = bench()
    first = roadmap_item()
    second = roadmap_item("Handle missing values", [1], done=["Ignore missing values"])
    b.answers([{"answer": {"ideas": [first]}}, {"answer": {"ideas": [first, second]}}],
              [{"answer": {"checks": [check(1, "drop", reason="Missing null case")]}},
               {"answer": {"checks": [check(1), check(2)]}}])
    result = Planner(load(b.file), "Improve averages").run()
    assert "Missing null case" in b.prompts("claude")[1]
    assert len(result) == 2 and len(b.prompts("codex")) == 2
    a, c = b.items("todo")
    assert c["depends_on"] == [a["id"]] and c["goal_id"] == a["id"]
    assert "Ignore missing values" in todo.brief(c)
    assert "Improve averages" in todo.brief(a) and "test_stats.py" in todo.brief(a)
    todo.skip(b.name, [a["id"]], "removed")
    with pytest.raises(store.RunError, match="prerequisite"):
        b.look().look()


def test_plan_cannot_publish_partial_rejection(bench):
    from roastloop.roadmap import Planner
    b = bench(settings="[limits]\ndesign_rounds = 0")
    b.ideas([roadmap_item(), roadmap_item("Check zeros")], [check(1), check(2, "drop")])
    with pytest.raises(store.RunError, match="review"):
        Planner(load(b.file), "Check edge cases").run()
    assert not b.items()


def test_unrelated_commit_does_not_satisfy_roadmap_dependency(bench):
    from roastloop.roadmap import Planner
    b = bench().ideas([roadmap_item(), roadmap_item("Handle missing values", [1])],
                      [check(1), check(2)]).a_run()
    Planner(load(b.file), "Improve averages").run()
    worker = b.look()
    assert worker.look() == "worked"
    run, = store.runs()
    controller.approve(run, run.state["head"])
    controller.gitops._git(["-C", str(b.repo), "-c", "user.name=demo", "-c", "user.email=demo@localhost",
                            "commit", "--allow-empty", "-m", "Unrelated"])
    assert worker.look() == "worked"
    with pytest.raises(store.RunError, match="missing approved commit"):
        worker.look()
    assert len(store.runs()) == 1


def integrated_goal(bench, settings=""):
    from roastloop.roadmap import Planner
    b = bench(settings=settings).ideas([roadmap_item(done=["Return zero for empty input"])], [check(1)]).a_run()
    Planner(load(b.file), "Handle empty sequences and test negatives").run()
    worker = b.look()
    assert worker.look() == "worked"
    first, = store.runs()
    controller.approve(first, first.state["head"])
    b.bring_in(first)
    assert worker.look() == "worked"
    return b


def evidence(n, met=True, quote="if not numbers:"):
    return {"id": n, "met": met, "file": "stats.py", "quote": quote,
            "reason": "Handles empty sequences" if met else "No regression test for negative numbers"}


@pytest.mark.parametrize("fixed", [True, False])
def test_goal_check_and_correction_round_trip(bench, fixed):
    from roastloop import goals
    b = integrated_goal(bench)
    fix = roadmap_item("Test negative values", kind="test", files=["test_stats.py"], done=["Mean of -1 and -3 is -2"])
    b.answers([{"answer": {"ideas": [fix]}}], [{"answer": {"checks": [evidence(0, False), evidence(1)]}},
                                             {"answer": {"checks": [check(1)]}}])
    p = load(b.file)
    goals.Evaluation(p, goals.pending(b.items())).run()
    correction, = b.items("todo")
    assert correction["depends_on"] == [1] and correction["parent"] == 1
    assert correction["goal_id"] == 1 and correction["depth"] == 1
    assert not goals.pending(b.items())
    assert "No regression test" in b.prompts("claude")[-1]
    steps = demo.scenario()
    build = steps["claude"][1]
    build["write"] = {"test_stats.py": demo.NEW_TEST + "        self.assertEqual(average(()), 0.0)\n        self.assertEqual(average([-1, -3]), -2)\n"}
    b.answers(steps["claude"][:2], [steps["codex"][0], steps["codex"][0],
                                  {"answer": {"checks": [evidence(0, fixed), evidence(1), evidence(2)]}}])
    worker = b.look()
    worker.look()
    second = store.find(b.items("doing")[0]["run"])
    assert second.state["status"] == "ready"
    controller.approve(second, second.state["head"])
    b.bring_in(second)
    worker.look()
    goals.Evaluation(p, goals.pending(b.items())).run()
    assert goals.pending(b.items()) is None
    history = b.items()[0]["goal_checks"]
    assert [x["status"] for x in history] == ["correction", "verified" if fixed else "needs review"]
    assert not b.items("todo")
    if not fixed:
        assert "same acceptance" in history[-1]["reason"]
    assert history[-1]["commit"] == second.state["head"]


def test_goal_limit_records_gaps_without_scheduling(bench):
    from roastloop import goals
    b = integrated_goal(bench, "[work]\ngoal_repairs = 0")
    b.answers(codex=[{"answer": {"checks": [evidence(0, False), evidence(1)]}}])
    goals.Evaluation(load(b.file), goals.pending(b.items())).run()
    assert b.items()[0]["goal_checks"][-1]["status"] == "needs review"
    assert not b.items("todo") and not goals.pending(b.items())


def test_workspace_automatically_checks_integrated_goal_once(bench):
    from roastloop import goals, workspace
    b = integrated_goal(bench)
    b.answers(codex=[{"answer": {"checks": [evidence(0), evidence(1)]}}])
    jobs = workspace.Jobs()
    jobs.run(load(b.file))
    assert goals.summary(b.items())[0]["status"] == "verified", jobs.message
    count = len(b.prompts("codex"))
    jobs.run(load(b.file))
    assert len(b.prompts("codex")) == count


@pytest.mark.parametrize("checks", [[evidence(0)], [evidence(1), evidence(1)],
                                    [evidence(0, quote="not in this file"), evidence(1)]])
def test_incomplete_or_invented_goal_evidence_cannot_pass(bench, checks):
    from roastloop import goals
    b = integrated_goal(bench, "[limits]\nretries = 0")
    b.answers(codex=[{"answer": {"checks": checks}}])
    with pytest.raises(store.RunError):
        goals.Evaluation(load(b.file), goals.pending(b.items())).run()
    assert goals.summary(b.items())[0]["status"] == "check pending"


def test_correction_plan_must_stay_in_scope(bench):
    from roastloop import goals
    b = integrated_goal(bench, "[limits]\nretries = 0")
    b.answers([{"answer": {"ideas": [roadmap_item("Unrelated", files=["unrelated.py"])]}}],
              [{"answer": {"checks": [evidence(0, False), evidence(1)]}}])
    with pytest.raises(store.RunError, match="original files"):
        goals.Evaluation(load(b.file), goals.pending(b.items())).run()
    assert not b.items("todo")


def test_project_memory_is_relevant_and_invalidated(bench):
    from roastloop import goals
    b = integrated_goal(bench)
    b.answers(codex=[{"answer": {"checks": [evidence(0), evidence(1)]}}])
    p = load(b.file)
    goals.Evaluation(p, goals.pending(b.items())).run()
    def context(what):
        run = controller.create_run(p, f"# {what}\n\n## Done when\n\n- regression covered")
        assert not run.audit()
        return (run.folder / "context.md").read_text()
    assert "if not numbers:" in context("Handle empty sequences in stats.py")
    assert "if not numbers:" not in context("Document installation")
    (b.repo / "stats.py").write_text(demo.SECOND + "# later edit\n")
    controller.gitops._git(["-C", str(b.repo), "-c", "user.name=demo", "-c", "user.email=demo@localhost",
                            "commit", "-am", "Change implementation"])
    assert "if not numbers:" not in context("Handle empty sequences in stats.py")
