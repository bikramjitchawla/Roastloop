"""The owner's loopback workspace. The phone and demo boards never install this handler."""
import fcntl
import hashlib
import hmac
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time
import webbrowser
from types import SimpleNamespace

from . import board, cli, config, conversation, controller, discovery, gitops, goals, onboarding, owner, report, roadmap, store, todo
from .store import RunError


def registered():
    return sorted(p.parent.name for p in cli.projects().glob("*/project.toml")
                  if re.fullmatch(r"[a-z0-9][a-z0-9_-]*", p.parent.name))


class Jobs:
    """One active queue per workspace. The existing project lock also excludes CLI workers."""
    def __init__(self):
        self.lock = threading.RLock()
        self.pause = threading.Event()
        self.interrupt = threading.Event()
        self.thread = None
        self.deliveries = {}
        self.closing = False
        self.planning = False
        self.name = ""
        self.message = "Idle"
        self.mode = "idle"
        self.diagnostics = {}
        self.beat = None
        self.tracked_run = None

    def checkpoint(self, project, mode):
        if project:
            self.name = project.name
        self.mode = mode
        self.beat = store.now()
        state = dict(mode=mode, project=self.name, at=self.beat)
        if mode == "queue":
            current = [i["run"] for i in todo.read(self.name)["items"] if i["state"] == "doing"]
            self.tracked_run = state["run"] = current[0] if len(current) == 1 else None
        if project:
            state["config"] = hashlib.sha256(json.dumps(project.to_dict(), sort_keys=True).encode()).hexdigest()
        store.write_atomic(store.home() / "workspace-state.json", json.dumps(state))

    def recover(self):
        """Reattach only to a known waiting run. Do not replay interrupted side effects."""
        try:
            state = json.loads((store.home() / "workspace-state.json").read_text())
            if not isinstance(state, dict) or state.get("project") not in registered():
                return
            self.name = state["project"]
            if state.get("mode") in ("idle", "paused"):
                self.message = "Queue paused" if state["mode"] == "paused" else "Idle"
                return
            self.message = "Interrupted work detected. Review the queue before restarting."
            if state.get("mode") != "queue" or (store.home() / "STOP").exists():
                return
            project = config.load(cli.project_file(self.name))
            digest = hashlib.sha256(json.dumps(project.to_dict(), sort_keys=True).encode()).hexdigest()
            if state.get("config") != digest:
                return
            current = [i for i in todo.read(self.name)["items"] if i["state"] == "doing"]
            if len(current) != 1 or current[0]["run"] != state.get("run"):
                return
            run = store.find(current[0]["run"])
            if (run.state["project"]["name"] != self.name or run.state["status"] not in ("ready", "needs_you")
                    or run.stop_requested() or run.worked_on() or run.audit()):
                return
            self.command(dict(action="start", project=self.name))
        except FileNotFoundError:
            return
        except (ValueError, KeyError, RunError, OSError, config.ConfigError):
            self.message = "Could not recover the last session. Check project status before restarting."

    def _execute(self, project, action, goal):
        finished = threading.Event()

        def heartbeat():
            while not finished.wait(5):
                with self.lock:
                    if not finished.is_set():
                        self.checkpoint(project, self.mode)

        threading.Thread(target=heartbeat, daemon=True).start()
        try:
            if action in ("doctor", "image"):
                args = SimpleNamespace(project=project.name, repo=None)
                with todo.one_at_a_time(project.name):
                    if action == "doctor":
                        lines = []
                        result = cli.cmd_doctor(args, emit=lines.append)
                        self.diagnostics[project.name] = report.clean("\n".join(lines))
                        self.say("Checks need attention" if result else "Setup checks passed")
                    else:
                        result = cli.cmd_image(args)
                        self.say("Image build failed. See workspace.log" if result else "Test image built")
                return
            self.run(project, goal, single=action == "step")
        except (RunError, config.ConfigError, gitops.GitError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
            self.say(f"Stopped: {exc}")
        finally:
            finished.set()
            with self.lock:
                self.checkpoint(project, "paused" if self.pause.is_set() else "idle")

    def approve_and_deliver(self, run, expected):
        """Keep delivery and its stop signal independent of the foreground worker."""
        name = expected["project"]["name"]
        delivery = SimpleNamespace(stop=threading.Event(), message=f"Delivering {name}", parked=None)

        def on_wait(until):
            with self.lock:
                delivery.message = f"Deploy of {name} waits until {until:%H:%M}" if until else f"Deploying {name}"
                if (until and self.name == name and self.mode == "queue" and self.active()
                        and not self.pause.is_set() and any(item["state"] == "doing" and item["run"] == expected["id"]
                                                          for item in todo.read(name)["items"])):
                    delivery.parked = self.thread
                    self.pause.set()  # release the queue lock while waiting for quiet hours

        def deliver():
            error = "Delivery interrupted. Check the run before continuing."
            try:
                cli.cmd_ship(SimpleNamespace(run=expected["id"]), interrupt=delivery.stop, on_wait=on_wait)
                error = ""
            except (RunError, config.ConfigError, gitops.GitError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
                error = f"Approval recorded. Delivery failed: {exc}"
            finally:
                if delivery.parked:
                    delivery.parked.join()
                with self.lock:
                    del self.deliveries[name]
                    if self.name == name and not self.active():
                        self.say(error or f"Delivery of {name} finished")
                    # Resume only the queue we parked, never replace a newer user operation.
                    if (not error and delivery.parked and delivery.parked is self.thread
                            and not delivery.stop.is_set() and not (store.home() / "STOP").exists()):
                        try:
                            self.command(dict(action="start", project=name))
                        except (RunError, config.ConfigError, OSError) as exc:
                            self.say(f"Delivery finished. Queue paused: {exc}")

        with self.lock:
            if self.closing or name in self.deliveries:
                raise RunError("workspace closing or this project already has a delivery")
            if self.active() and self.name == name and (self.mode in ("doctor", "image") or self.interrupt.is_set()):
                raise RunError("finish the active workspace operation before delivery")
            controller.approve(run, expected["head"], expected=expected)
            delivery.thread = threading.Thread(target=deliver, daemon=False)
            self.deliveries[name] = delivery
            try:
                delivery.thread.start()
            except RuntimeError as exc:
                del self.deliveries[name]
                raise RunError(f"Approved. Delivery could not start. Run roastloop ship {expected['id']}") from exc

    def active(self):
        return bool(self.thread and self.thread.is_alive())

    def snapshot(self):
        names = registered()
        items = {n: todo.read(n)["items"] for n in names}
        queues = {n: [{k: i.get(k) for k in ("id", "goal", "title", "state", "run", "note", "why", "files", "done", "review", "risk", "depends_on", "depth", "parent")}
                      for i in items[n] if i["state"] in ("todo", "doing")] for n in names}
        with self.lock:
            deliveries = {name: job.message for name, job in self.deliveries.items()}
            message = self.message if self.active() or not deliveries else next(iter(deliveries.values()))
        return dict(deliveries=deliveries, queues=queues, goals={n: goals.summary(items[n]) for n in names},
                    diagnostics=self.diagnostics.copy(), heartbeat=self.beat, mode=self.mode,
                    active=self.active(), planning=self.planning and self.active(), project=self.name, message=message,
                    stopped=(store.home() / "STOP").exists())

    def command(self, data):
        if not isinstance(data, dict):
            raise RunError("expected an action")
        action, name = data.get("action"), data.get("project")
        with self.lock:
            if self.closing:
                raise RunError("workspace closing")
            if action == "register":
                if self.active():
                    raise RunError("finish the active operation before registering a project")
                onboarding.register(data)
                self.name = name
                self.say(f"Registered {name}. Review {cli.projects() / name} before building the test image.")
                return
            if action == "stop-all":
                store.home().mkdir(mode=0o700, parents=True, exist_ok=True)
                (store.home() / "STOP").touch()
                self.interrupt.set()
                self.pause.set()
                self.checkpoint(None, "paused")
                for delivery in self.deliveries.values():
                    delivery.stop.set()
                self.say("Global STOP is in place")
                return
            if action == "interrupt" and name is None and not self.active() and len(self.deliveries) == 1:
                name = next(iter(self.deliveries))
            if action in ("interrupt", "stop-delivery") and name in self.deliveries:
                self.deliveries[name].stop.set()
                self.deliveries[name].message = f"Stopping delivery of {name}"
                if action == "stop-delivery" or name != self.name or not self.active():
                    return
            if action == "stop-delivery":
                raise RunError("delivery already finished")
            if action in ("pause", "interrupt"):
                if name is not None and name != self.name:
                    raise RunError("select the active project first")
                if self.mode in ("doctor", "image"):
                    raise RunError("setup already running")
                if action == "interrupt":
                    self.interrupt.set()
                    self.say("Stopping active work")
                else:
                    self.say("Pause requested. No further tasks will start.")
                self.pause.set()
                if self.active():
                    self.checkpoint(None, "paused")
                return
            if name not in registered():
                raise RunError("select a registered project")
            if action == "ask":
                activity = self.deliveries[name].message if name in self.deliveries else (
                    self.message if name == self.name else "Idle")
                return conversation.answer(config.load(cli.project_file(name)), data.get("text"), activity)
            if action == "prioritize" and type(data.get("id")) is int:
                if self.active():
                    raise RunError("pause the queue before changing task order")
                todo.prioritize(name, data["id"])
                return
            if action == "remove" and type(data.get("id")) is int:
                with todo.one_at_a_time(name):
                    todo.skip(name, [data["id"]], "removed in workspace")
                return
            if action == "queue":
                todo.add_goal(name, data.get("goal"), data.get("tasks"))
                return
            if action in ("start", "step") and name in self.deliveries:
                raise RunError("wait for this project's delivery before starting its queue")
            if action not in ("start", "step", "plan", "doctor", "image") or self.active():
                raise RunError("unknown action or queue already active")
            if (store.home() / "STOP").exists():
                raise RunError("global STOP is in place")
            project = config.load(cli.project_file(name))
            if project.name != name:
                raise RunError("project folder and configured name must match")
            goal = roadmap.goal_text(data.get("goal")) if action == "plan" else None
            self.planning = bool(goal)
            self.name, self.message = name, "Checking the project" if goal else "Starting"
            if action == "image":
                if project.verify.isolation != "container":
                    raise RunError("this project does not use a container")
                self.message = "Building test image"
            elif action == "doctor":
                self.message = "Checking setup"
            self.interrupt.clear()
            self.pause.clear()
            self.checkpoint(project, "queue" if action == "start" else action)
            self.thread = threading.Thread(target=self._execute, args=(project, action, goal), daemon=False)
            self.thread.start()

    def say(self, text):
        self.message = report.clean(text).strip()

    def _work(self, run):
        run.interrupt = self.interrupt
        if not self.interrupt.is_set():
            cli.work(run)

    def run(self, project, goal=None, single=False):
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
                worker = todo.Worker(project, cli._begin, self._work, self.say)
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
                            if single:
                                self.pause.set()
                                return
                            if result["status"] == "needs review":
                                self.say(result["reason"] + ". Inspect the goal checks.")
                                return
                            continue
                        pending = next((i for i in items if i["state"] == "todo"), None)
                        if pending and pending.get("goal_id") and any(
                                i.get("goal_id") == pending["goal_id"] and i["note"] in ("failed", "rejected")
                                for i in items):
                            raise RunError("An earlier goal task failed or was rejected. Review the queue first.")
                    if self.pause.is_set():
                        break
                    result = worker.look()
                    if single and (worker.did or result == "wait"):
                        self.pause.set()
                        if result == "worked":
                            item = next(i for i in todo.read(project.name)["items"] if i["state"] == "doing")
                            latest = store.find(item["run"])
                            self.say(f"Queue paused · {latest.state['reason'] or latest.state['status']}")
                        elif result == "stopped":
                            self.say("Run stopped. Resume when ready.")
                        return
                    if result in ("over", "stopped"):
                        if result == "stopped":
                            self.say("Run stopped")
                        return
                    if result == "wait":
                        if current and current["run"] != self.tracked_run:
                            with self.lock:
                                if self.mode == "queue" and not self.pause.is_set():
                                    self.checkpoint(project, "queue")
                        self.pause.wait(3)
                self.say("Run stopped" if self.interrupt.is_set() else "Queue paused")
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
        if (self.path not in ("/workspace", "/owner") or not self.allowed() or
                self.headers.get("Origin") != "http://" + self.headers["Host"] or
                self.headers.get("Content-Type") != "application/json" or "Transfer-Encoding" in self.headers):
            return self._json({"error": "request refused"}, 403)
        self.respond(write=True)

    def respond(self, write=False):
        try:
            reply = None
            if write:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 32768:
                    raise RunError("invalid request size")
                data = json.loads(self.rfile.read(size))
                if not isinstance(data, dict):
                    raise RunError("invalid request")
                if self.path == "/owner":
                    reply = self.server.owner.authorize(data, self.headers.get("X-Owner", ""))
                    if reply is None:
                        reply = owner.command(self.server.jobs, data)
                    return self._json(reply)
                if data.get("action") == "scan" and data.get("project") in registered():
                    return self._json(discovery.scan(config.load(cli.project_file(data["project"]))))
                if data == {"action": "quit"}:
                    with self.server.jobs.lock:
                        if self.server.jobs.active() or self.server.jobs.deliveries:
                            raise RunError("pause the queue and wait for delivery to finish first")
                        self.server.jobs.closing = True
                    self._json({"closed": True})
                    return self.server.shutdown()
                reply = self.server.jobs.command(data)
            self._json(dict(self.server.jobs.snapshot(), reply=reply))
        except (ValueError, RunError, config.ConfigError, gitops.GitError, OSError) as exc:
            self._json({"error": report.clean(exc)}, 400)


def server():
    s = board.server(0, Handler)
    s.jobs = Jobs()
    s.owner = owner.Session(s.key)
    return s


def launch():
    url = connect()
    print(url)
    if sys.stdin.isatty() and sys.stdout.isatty() and not any(os.environ.get(m) for m in cli.AGENT_MARKS):
        print("Private one-time owner code (valid for two minutes):", owner.issue(url.split("/#")[1]))
    webbrowser.open(url)
    return 0


def control(action, project, goal=None, now=False, one=False):
    """Send a typed command only to the authenticated loopback workspace."""
    if action != "pause" and not project:
        names = registered()
        if len(names) != 1:
            raise RunError("select a project with --project NAME" if names else "open roastloop to register a project")
        project = names[0]
    if project is not None and project not in registered():
        raise RunError("unknown project")
    operation = {"pause": "interrupt" if now else "pause", "goal": "plan",
                 "resume": "step" if one else "start"}[action]
    payload = {"action": operation, "project": project}
    if action == "goal":
        payload["goal"] = roadmap.goal_text(goal)
    url = connect(start=action != "pause")
    origin, token = url.split("/#")
    connection = http.client.HTTPConnection("127.0.0.1", int(origin.rsplit(":", 1)[1]), timeout=10)
    try:
        connection.request("POST", "/workspace", json.dumps(payload),
                           {"Origin": origin, "X-Board-Key": token, "Content-Type": "application/json"})
        response = connection.getresponse()
        body = json.loads(response.read())
        if response.status != 200:
            raise RunError(body.get("error", "workspace refused the request"))
        print(report.clean(body["message"]))
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise RunError("workspace connection failed. Check the dashboard before retrying") from exc
    finally:
        connection.close()
    return 0


def connect(start=True):
    home = store.home()
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    link = home / "workspace.url"
    with (home / "workspace.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            child = None
        else:
            if not start:
                raise RunError("no workspace worker is running")
            # A detached worker inherits the launcher's agent markers for its lifetime.
            if any(os.environ.get(m) for m in cli.AGENT_MARKS):
                raise RunError("start the workspace from your own terminal with roastloop")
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
                    return url
            time.sleep(.05)
    raise RunError("workspace did not start. Check workspace.log")


if __name__ == "__main__":
    with os.fdopen(int(sys.argv[1]), "a") as held, server() as app:
        path = store.home() / "workspace.url"
        app.jobs.recover()
        store.write_private(path, board.address(app))
        try:
            app.serve_forever()
        finally:
            path.unlink(missing_ok=True)
