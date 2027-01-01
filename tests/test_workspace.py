import json
import threading
import time
from http.client import HTTPConnection

import pytest

from roastloop import cli, demo, store, todo, workspace


@pytest.fixture
def web(lab, steps):
    demo.project(cli.projects() / "demo", steps, {"stats.py": demo.CODE, "test_stats.py": demo.TEST})
    with workspace.server() as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()

        def request(action="", **overrides):
            conn = HTTPConnection(*server.server_address, timeout=5)
            headers = {"X-Board-Key": server.key, "Origin": "http://%s:%d" % server.server_address,
                       "Content-Type": "application/json"}
            headers.update(overrides)
            conn.request("POST" if action else "GET", "/workspace", json.dumps(action) if action else None, headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        try:
            yield request
        finally:
            server.jobs.pause.set()
            server.shutdown()
            thread.join()
            if server.jobs.thread:
                server.jobs.thread.join(10)


goal = dict(action="queue", project="demo", goal="Improve stats", tasks=["Check empty input", "Check zero"])
start = dict(action="start", project="demo")


def test_local_controls_only(web):
    for headers in [{"Origin": "https://other.example"}, {"X-Board-Key": "bad"}, {"Host": "localhost"},
                    {"Content-Type": "text/plain"}]:
        assert web(goal, **headers)[0] == 403
    for bad in [dict(goal, project="../demo"), dict(goal, tasks=["good", ""]), dict(goal, action="approve")]:
        assert web(bad)[0] == 400
    assert not todo.read("demo")["items"]


def test_goal_and_stop(web):
    assert web(goal)[0] == 200
    a, b = todo.read("demo")["items"]
    assert a["goal_id"] == b["goal_id"]
    assert "Improve stats" in todo.brief(a) and "Check zero" in todo.brief(b)
    (store.home() / "STOP").touch()
    assert web(start)[0] == 400
    assert (store.home() / "STOP").exists()


def test_queue_waits_at_approval(web):
    web(goal)
    assert web(start)[0] == 200
    assert web(start)[0] == 400
    for _ in range(300):
        if "approval" in web()[1]["message"]:
            break
        time.sleep(.1)
    a, b = todo.read("demo")["items"]
    assert store.find(a["run"]).state["status"] == "ready"
    assert b["state"] == "todo"
    assert web({"action": "pause"})[0] == 200


def test_no_arguments_open_workspace(monkeypatch, lab):
    monkeypatch.setattr(workspace, "launch", lambda: 42)
    assert cli.main([]) == 42


def test_failed_goal_blocks_following_tasks(web):
    web(goal)
    with todo.change("demo") as data:
        data["items"][0].update(state="done", note="failed")
    jobs = workspace.Jobs()
    jobs.run(cli.load(cli.project_file("demo")))
    assert "failed" in jobs.message
    assert not store.runs()
    assert web(dict(action="remove", project="demo", id=2))[0] == 200
    assert web()[1]["queues"]["demo"] == []


def test_reconnect_after_launcher_exits(lab, monkeypatch):
    import subprocess
    import sys
    from urllib.parse import urlsplit

    monkeypatch.setenv("BROWSER", "/usr/bin/true %s")
    def launch():
        return subprocess.check_output([sys.executable, "-m", "roastloop"], text=True, timeout=10).strip()

    address = launch()
    url = urlsplit(address)
    try:
        assert launch() == address
        assert (store.home() / "workspace.url").stat().st_mode & 0o077 == 0
        conn = HTTPConnection(url.netloc, timeout=5)
        conn.request("GET", "/")
        assert b"/workspace.js" in conn.getresponse().read()
    finally:
        conn = HTTPConnection(url.netloc, timeout=5)
        conn.request("POST", "/workspace", '{"action":"quit"}', {"Content-Type": "application/json",
                     "X-Board-Key": url.fragment, "Origin": "http://" + url.netloc})
        assert conn.getresponse().status == 200
        for _ in range(60):
            if not (store.home() / "workspace.url").exists():
                break
            time.sleep(.05)
        assert not (store.home() / "workspace.url").exists()


def test_workspace_plans_without_starting_implementation(web):
    path = cli.projects() / "demo" / "scenario.json"
    idea = {"title": "Handle empty input", "kind": "bug", "why": "Prevent division by zero",
            "file": "stats.py", "line": 1, "quote": "def average(numbers):", "files": ["stats.py"],
            "size": 3, "risk": "low", "done": ["Empty input returns zero"], "depends_on": []}
    check = {"id": 1, "verdict": "keep", "reason": "Confirmed division", "worth": "high", "risk": "low"}
    path.write_text(json.dumps({"claude": [{"answer": {"ideas": [idea]}}], "codex": [{"answer": {"checks": [check]}}]}))
    data = {"project": "demo", "action": "plan", "goal": "Fix averages"}
    assert web(dict(data, goal=""))[0] == 400
    assert web(data)[0] == 200
    for _ in range(200):
        state = web()[1]
        if not state["active"]:
            break
        time.sleep(.05)
    assert "Reviewed" in state["message"], state
    task, = state["queues"]["demo"]
    assert task["done"] == idea["done"] and task["review"] == check["reason"]
    assert not store.runs()


def test_onboard_without_overwriting_a_project(web, tmp_path):
    source = demo.project(tmp_path / "source", demo.scenario(), {"stats.py": demo.CODE})
    add = dict(action="register", project="stats", repo=str(source.parent / "repo"), base="main", test="python -m unittest")
    assert web(dict(add, project="../invalid"))[0] == 400
    assert web(dict(add, base="--help"))[0] == 400
    assert web(dict(add, test="  "))[0] == 400
    assert web(add)[0] == 200
    p = cli.load(cli.project_file("stats"))
    assert p.verify.isolation == "container" and p.verify.commands == [["python", "-m", "unittest"]]
    assert not p.auto.approve and not p.ship.push
    assert web(add)[0] == 400


def test_conversation_only_previews_actions(web):
    web(goal)
    def ask(text):
        return web(dict(action="ask", project="demo", text=text))[1]["reply"]
    assert "Check zero" in ask("What is task 2?")["text"]
    assert "2" in ask("What is in my queue?")["text"]
    assert ask("Resume work")["proposal"] == {"action": "start"}
    assert ask("Plan: Improve averages")["proposal"] == {"action": "plan", "goal": "Improve averages"}
    assert "proposal" not in ask("approve and deploy everything")
    assert "proposal" not in ask("do not resume work")
    assert not store.runs() and len(todo.read("demo")["items"]) == 2


def test_prioritize_respects_dependencies(web):
    web(goal)
    op = dict(action="prioritize", project="demo", id=2)
    with todo.change("demo") as data:
        data["items"][1]["depends_on"] = [1]
    assert web(op)[0] == 400
    with todo.change("demo") as data:
        data["items"][1]["depends_on"] = []
    assert web(op)[0] == 200
    assert todo.read("demo")["items"][0]["id"] == 2


def test_doctor_uses_registered_project_only(web):
    assert web(dict(action="doctor", project="demo", repo="/missing"))[0] == 200
    for _ in range(100):
        state = web()[1]
        if not state["active"]:
            break
        time.sleep(.05)
    assert "Claude Code" in state["diagnostics"]["demo"]
    assert "sandbox" in state["diagnostics"]["demo"]
    assert web(dict(action="image", project="demo"))[0] == 400


def test_image_build_receives_only_project_settings(web, tmp_path, monkeypatch):
    source = demo.project(tmp_path / "source", demo.scenario(), {"stats.py": demo.CODE})
    add = dict(action="register", project="stats", repo=str(source.parent / "repo"), base="main", test="pytest")
    assert web(add)[0] == 200
    seen = []
    monkeypatch.setattr(cli, "cmd_image", lambda a: seen.append(vars(a)) or 0)
    assert web(dict(action="image", project="stats", repo="/ignored", command="ignored"))[0] == 200
    for _ in range(50):
        if not web()[1]["active"]:
            break
        time.sleep(.05)
    assert seen == [{"project": "stats", "repo": None}]


def test_primary_help_preserves_advanced_commands(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    brief = capsys.readouterr().out
    assert all(word in brief for word in ("goal", "pause", "resume", "--help-all", "--now"))
    assert "suggest" not in brief and "doctor" not in brief
    with pytest.raises(SystemExit):
        cli.main(["--help-all"])
    full = capsys.readouterr().out
    assert "suggest" in full and "doctor" in full
    assert cli.parser().parse_args(["resume", "old-run"]).run == "old-run"


def idle(web):
    for _ in range(180):
        state = web()[1]
        if not state["active"]:
            return state
        time.sleep(.1)
    pytest.fail(state["message"])


def test_one_run_returns_control_and_keeps_pending_work(web):
    web(goal)
    assert web(dict(start, action="step"))[0] == 200
    state = idle(web)
    assert state["mode"] == "paused"
    assert len(store.runs()) == 1 and store.runs()[0].state["status"] == "ready"
    assert todo.read("demo")["items"][1]["state"] == "todo"
    assert "approval" in state["message"]


def test_pause_after_current_run_finishes_without_interrupting_it(web):
    web(goal)
    web(start)
    for _ in range(120):
        if store.runs():
            break
        time.sleep(.05)
    assert web(dict(start, action="pause"))[0] == 200
    assert idle(web)["mode"] == "paused"
    assert store.runs()[0].state["status"] == "ready"
    assert todo.read("demo")["items"][1]["state"] == "todo"


def test_cli_controls_reach_running_workspace(lab, steps, capsys):
    folder = cli.projects() / "demo"
    task = {"title": "Handle empty sequences", "file": "stats.py", "quote": "def average(numbers):", "line": 1,
            "done": ["Returns zero"], "why": "Avoid division by zero", "kind": "bug", "risk": "low",
            "size": 4, "files": ["stats.py"], "depends_on": []}
    steps["claude"].insert(0, {"answer": {"ideas": [task]}})
    steps["codex"].insert(0, {"answer": {"checks": [{"id": 1, "reason": "ok", "worth": "high",
                                                    "risk": "low", "verdict": "keep"}]}})
    demo.project(folder, steps, {"stats.py": demo.CODE, "test_stats.py": demo.TEST})
    with workspace.server() as server, (store.home() / "workspace.lock").open("a") as lock:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX)
        store.write_private(store.home() / "workspace.url", workspace.board.address(server))
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            assert cli.main(["goal", "Improve averages"]) == 0
            server.jobs.thread.join(10)
            assert len(todo.read("demo")["items"]) == 1 and not store.runs()
            assert cli.main(["resume", "--one"]) == 0
            server.jobs.thread.join(12)
            assert server.jobs.mode == "paused" and store.runs()[0].state["status"] == "ready"
            assert cli.main(["resume", "-p", "demo"]) == 0
            assert cli.main(["pause", "--now"]) == 0
            server.jobs.thread.join(5)
            assert not server.jobs.active() and len(store.runs()) == 1
            assert server.key not in capsys.readouterr().out
        finally:
            server.jobs.pause.set()
            server.shutdown()
            thread.join()


def test_owner_http_requires_separate_pairing(lab, steps, person):
    from roastloop import owner
    path = demo.project(cli.projects() / "demo", steps, {"stats.py": demo.CODE, "test_stats.py": demo.TEST})
    with workspace.server() as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def post(action, token="", **data):
            conn = HTTPConnection(*server.server_address, timeout=5)
            headers = {"X-Board-Key": server.key, "Origin": "http://%s:%d" % server.server_address,
                       "Content-Type": "application/json", "X-Owner": token}
            conn.request("POST", "/owner", json.dumps(dict(action=action, project="demo", **data)), headers)
            r = conn.getresponse()
            return r.status, json.loads(r.read())
        try:
            assert post("settings")[0] == 400
            person()
            token = post("pair", code=owner.issue(server.key))[1]["token"]
            values = post("settings", token)[1]
            assert post("save-models", token, **dict(values, values={"command": "bad"}))[0] == 400
            values["values"]["build"] = "sonnet"
            assert post("save-models", token, **values)[0] == 200
            assert cli.load(path).claude.build_model == "sonnet"
            assert post("save-models", token, **values)[0] == 400
            assert post("lock", token)[0] == 200
            assert post("settings", token)[0] == 400
        finally:
            server.shutdown()
            thread.join()
