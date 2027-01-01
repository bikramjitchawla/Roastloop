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
