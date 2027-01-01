"""The owner's loopback workspace. The phone and demo boards never install this handler."""
import fcntl
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser

from . import board, cli, config, gitops, goals, report, roadmap, store, todo
from .store import RunError


def registered():
    return sorted(p.parent.name for p in cli.projects().glob("*/project.toml")
                  if re.fullmatch(r"[a-z0-9][a-z0-9_-]*", p.parent.name))


class Jobs:
    """One active queue per workspace. The existing project lock also excludes CLI workers."""
    def __init__(self):
        self.lock = threading.Lock()
        self.pause = threading.Event()
        self.thread = None
        self.closing = False
        self.planning = False
        self.name = ""
        self.message = "Idle"

    def active(self):
        return bool(self.thread and self.thread.is_alive())

    def snapshot(self):
        names = registered()
        items = {n: todo.read(n)["items"] for n in names}
        queues = {n: [{k: i.get(k) for k in ("id", "goal", "title", "state", "run", "note", "why", "files", "done", "review", "risk", "depends_on", "depth", "parent")}
                      for i in items[n] if i["state"] in ("todo", "doing")] for n in names}
        return dict(queues=queues, goals={n: goals.summary(items[n]) for n in names},
                    active=self.active(), planning=self.planning and self.active(), project=self.name, message=self.message,
                    stopped=(store.home() / "STOP").exists())

    def command(self, data):
        if not isinstance(data, dict):
            raise RunError("expected an action")
        action, name = data.get("action"), data.get("project")
        with self.lock:
            if self.closing:
                raise RunError("workspace closing")
            if action == "pause":
                self.pause.set()
                return
            if name not in registered():
                raise RunError("select a registered project")
            if action == "remove" and type(data.get("id")) is int:
                with todo.one_at_a_time(name):
                    todo.skip(name, [data["id"]], "removed in workspace")
                return
            if action == "queue":
                todo.add_goal(name, data.get("goal"), data.get("tasks"))
                return
            if action not in ("start", "plan") or self.active():
                raise RunError("unknown action or queue already active")
            if (store.home() / "STOP").exists():
                raise RunError("global STOP is in place")
            project = config.load(cli.project_file(name))
            if project.name != name:
                raise RunError("project folder and configured name must match")
            goal = roadmap.goal_text(data.get("goal")) if action == "plan" else None
            self.planning = bool(goal)
            self.name, self.message = name, "Checking the project" if goal else "Starting"
            self.pause.clear()
            self.thread = threading.Thread(target=self.run, args=(project, goal), daemon=False)
            self.thread.start()

    def say(self, text):
        self.message = report.clean(text).strip()

    def run(self, project, goal=None):
        try:
            with todo.one_at_a_time(project.name):
                if goal:
                    if any(i.get("goal") == goal and i["state"] in todo.OPEN for i in todo.read(project.name)["items"]):
                        raise RunError("this goal is already in the queue")
                    if project.verify.isolation == "container":
                        cli._need_image(project)
                    planner = roadmap.Planner(project, goal, self.say, self.pause.is_set)
                    tasks = planner.run()
                    self.say(f"Reviewed and queued {len(tasks)} tasks. Claude estimate ${planner.usd:.2f}. Select Start queue to run.")
                    return
                worker = todo.Worker(project, cli._begin, cli.work, self.say)
                while not self.pause.is_set():
                    if (store.home() / "STOP").exists():
                        raise RunError("global STOP is in place")
                    items = todo.read(project.name)["items"]
                    current = next((i for i in items if i["state"] == "doing"), None)
                    if current and store.find(current["run"]).stop_requested():
                        raise RunError("run stopped. Resume it in your terminal")
                    if not current:
                        if batch := goals.pending(items):
                            if why := todo.left(project)[1]:
                                self.say(f"Goal check pending until tomorrow: {why}")
                                self.pause.wait(todo.WAIT)
                                continue
                            result = goals.Evaluation(project, batch, self.say, self.pause.is_set).run()
                            if result["status"] == "needs review":
                                self.say(result["reason"] + ". Inspect the goal checks.")
                                return
                            continue
                        pending = next((i for i in items if i["state"] == "todo"), None)
                        if pending and pending.get("goal_id") and any(
                                i.get("goal_id") == pending["goal_id"] and i["note"] in ("failed", "rejected")
                                for i in items):
                            raise RunError("An earlier goal task failed or was rejected. Review the queue first.")
                    result = worker.look()
                    if result in ("over", "stopped"):
                        if result == "stopped":
                            self.say("Run stopped")
                        return
                    if result == "wait":
                        self.pause.wait(3)
                self.say("Queue paused")
        except (RunError, config.ConfigError, gitops.GitError, OSError, ValueError) as exc:
            self.say(f"Stopped: {exc}")
        except Exception:
            self.say("Worker stopped unexpectedly. Check workspace.log")
            raise


class Handler(board.Handler):
    def allowed(self):
        return self.headers.get("Host") == "127.0.0.1:%d" % self.server.server_port and hmac.compare_digest(
            self.headers.get("X-Board-Key", "").encode(), self.server.key.encode())

    def do_GET(self):
        if self.headers.get("Host") not in self.server.doors:
            return self._json({"error": "wrong host"}, 403)
        if self.path == "/":
            page = (board.PAGE / "index.html").read_text().replace("</body>", '<script src="/workspace.js"></script></body>')
            return self._send(200, page.encode(), "text/html")
        if self.path == "/workspace.js":
            return self._send(200, (board.PAGE / "workspace.js").read_bytes(), "text/javascript")
        if self.path == "/workspace":
            if not self.allowed():
                return self._json({"error": "open the link from roastloop"}, 403)
            return self.respond()
        return super().do_GET()

    def do_POST(self):
        self.connection.settimeout(5)
        if (self.path != "/workspace" or not self.allowed() or
                self.headers.get("Origin") != "http://" + self.headers["Host"] or
                self.headers.get("Content-Type") != "application/json" or "Transfer-Encoding" in self.headers):
            return self._json({"error": "request refused"}, 403)
        self.respond(write=True)

    def respond(self, write=False):
        try:
            if write:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 32768:
                    raise RunError("invalid request size")
                data = json.loads(self.rfile.read(size))
                if data == {"action": "quit"}:
                    with self.server.jobs.lock:
                        if self.server.jobs.active():
                            raise RunError("pause the queue and wait for the run to finish first")
                        self.server.jobs.closing = True
                    self._json({"closed": True})
                    return self.server.shutdown()
                self.server.jobs.command(data)
            self._json(self.server.jobs.snapshot())
        except (ValueError, RunError, config.ConfigError, OSError) as exc:
            self._json({"error": report.clean(exc)}, 400)


def server():
    s = board.server(0, Handler)
    s.jobs = Jobs()
    return s


def launch():
    home = store.home()
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    link = home / "workspace.url"
    with (home / "workspace.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            child = None
        else:
            link.unlink(missing_ok=True)
            log = os.open(home / "workspace.log", os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
            with os.fdopen(log, "a") as output:
                child = subprocess.Popen([sys.executable, "-m", "roastloop.workspace", str(lock.fileno())],
                                         stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                                         pass_fds=(lock.fileno(),), start_new_session=True, umask=0o077)
        for _ in range(100):
            if child and child.poll() is not None:
                break
            if link.exists():
                url = link.read_text().strip()
                if re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/#[A-Za-z0-9_-]{32}", url):
                    print(url)
                    webbrowser.open(url)
                    return 0
            time.sleep(.05)
    raise RunError("workspace did not start. Check workspace.log")


if __name__ == "__main__":
    with os.fdopen(int(sys.argv[1]), "a") as held, server() as app:
        path = store.home() / "workspace.url"
        store.write_private(path, board.address(app))
        try:
            app.serve_forever()
        finally:
            path.unlink(missing_ok=True)
