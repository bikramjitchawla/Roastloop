"""The board shows what happened, and can do nothing else."""
import http.client
import json
import threading

import pytest

from roastloop import board, controller


@pytest.fixture
def web():
    s = board.server(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def ask(path, method="GET", key=s.key, host=None):
        c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        c.request(method, path, headers={"Host": host or f"127.0.0.1:{s.server_address[1]}", **({"X-Board-Key": key} if key else {})})
        r = c.getresponse()
        return r.status, r.read().decode(), r.headers
    yield ask
    s.shutdown()
    s.server_close()


def files(folder):
    return {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in folder.rglob("*") if p.is_file()}


def test_it_answers_only_with_the_key_and_only_this_computer(lab, steps, web):
    lab.start(steps)
    for path in ("/api/runs", f"/api/run?id={lab.s['id']}", f"/api/diff?id={lab.s['id']}"):
        assert web(path)[0] == 200
        for wrong in ({"key": None}, {"key": "guess"}, {"key": "é"}, {"host": "evil.example"}, {"host": "evil.example:80"}):
            status, text, _ = web(path, **wrong)
            assert status == 403 and lab.s["title"] not in text
    s = board.server(0)
    assert s.server_address[0] == "127.0.0.1" and "/#" in board.address(s)
    s.server_close()


def test_it_changes_nothing(lab, steps, web):
    lab.start(steps)
    before = files(lab.run.folder)
    for path in ("/", "/board.js", "/board.css", "/api/runs", f"/api/run?id={lab.s['id']}", f"/api/diff?id={lab.s['id']}"):
        assert web(path)[0] == 200
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            assert web(path, method)[0] == 501
    assert files(lab.run.folder) == before and lab.run.audit() == []


@pytest.mark.parametrize("path", ["/../board.py", "/board_page/index.html", "/api/run?id=..", "/api/run", "/api/diff?id=../../x", "/api/approve"])
def test_there_is_nothing_else_to_ask_for(lab, web, path):
    assert web(path)[0] == 404


def test_the_page_may_load_and_run_only_its_own_files(web):
    rules = web("/")[2]["Content-Security-Policy"]
    assert "default-src 'none'" in rules and "script-src 'self';" in rules and "unsafe" not in rules
    script = (board.PAGE / "board.js").read_text()
    assert "innerHTML" not in script and "insertAdjacentHTML" not in script


def test_the_story_of_a_run(lab, steps, web):
    lab.start(steps)
    run = json.loads(web(f"/api/run?id={lab.s['id']}")[1])
    assert [(f["station"], f["who"], f["open"]) for f in run["frames"]] == [
        ("baseline", "", 0), ("baseline", "", 0), ("design", "claude", 0), ("design_review", "codex", 0), ("build", "claude", 0), ("verify", "", 0),
        ("review", "codex", 1), ("build", "claude", 1), ("verify", "", 1), ("review", "codex", 0), ("you", "", 0)]
    assert run["live"]["station"] == "you" and all(run["live"]["passed"].values()) and any("roastloop approve" in x for x in run["next"])
    controller.approve(lab.run, lab.s["head"])
    run = json.loads(web(f"/api/run?id={lab.s['id']}")[1])
    assert run["live"]["mood"] == run["frames"][-1]["mood"] == "done"


def test_a_commit_that_was_not_tested_shows_no_green_signal(lab, steps, web):
    steps["claude"][1]["write"]["notes.txt"] = "line\n" * 500
    assert lab.start(steps, "[limits]\ndiff_lines = 400") == "needs_you"
    live = json.loads(web(f"/api/run?id={lab.s['id']}")[1])["live"]
    assert live["commit"] and not live["passed"]["verify"] and not live["passed"]["review"] and "limit" in live["detail"]


def test_a_failed_sandbox_check_and_a_half_written_log_can_be_shown(lab, steps, web):
    assert lab.start({**steps, "sandbox": "ran\nproject\nopen 0"}) == "failed"
    with open(lab.run.folder / "events.jsonl", "a") as f:
        f.write('{"n": 99, "ki')
    status, text, _ = web(f"/api/run?id={lab.s['id']}")
    assert status == 200 and "no agent was started" in text


def test_the_sheet_at_your_gate_shows_what_approve_checks(lab, steps, web):
    lab.start(steps, 'protected = ["stats.py"]')
    ask = lambda: json.loads(web(f"/api/run?id={lab.s['id']}")[1])["gate"]
    g = ask()
    assert g["outcome"] == "ready" and g["problems"] == [] and all(c["ok"] for c in g["checks"]) and len(g["checks"]) == 3
    assert [(f["path"], f["protected"], f["test"]) for f in g["files"]] == [("stats.py", True, False), ("test_stats.py", False, True)]
    assert len(g["notes"]) == 2 and g["approve"] == f"roastloop approve {lab.s['id']}"
    board._gates.clear()
    (lab.run.folder / "brief.md").write_text("something else")
    assert any("brief.md was changed" in p for p in ask()["problems"])


def test_a_disagreement_shows_both_sides(lab, steps, web):
    steps["claude"][2] = {"answer": {"summary": "", "responses": [{"id": "C1", "action": "disputed", "explanation": "Only lists are passed", "evidence": "app.py"}]}}
    steps["codex"][2] = {"answer": {"verdict": "changes", "summary": "", "findings": [], "previous": [{"id": "C1", "status": "open", "reason": "A tuple is a sequence"}]}}
    assert lab.start(steps) == "needs_you"
    (choice,) = json.loads(web(f"/api/run?id={lab.s['id']}")[1])["choices"]
    assert choice["claude"].startswith("Only lists") and choice["codex"].startswith("A tuple") and choice["fix"].endswith("C1 fix") and choice["drop"].endswith("C1 drop")
