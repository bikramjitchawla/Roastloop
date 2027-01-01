"""`roastloop board`: a page on this computer that shows the work as it happens. It can only look.

It never writes to a run, takes no decisions and has no address that changes anything: approving stays a thing you
do in a terminal. It answers this computer only, and only a page that knows the key in the address it printed,
because a run's files are readable by you alone and must not become readable by every program or user here.
With `--phone` there is a second door, with a key of its own, for devices that are signed in as you: see phone.py.
"""
import hmac
import json
import os
import secrets
import signal
import tempfile
import threading
import time
import webbrowser
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import controller, models, phone, qr, report, review_eval, rules, ship, store, todo
from .config import ConfigError, Project
from .gitops import GitError, Workspace

PAGE = Path(__file__).parent / "board_page"
FILES = {"/": ("index.html", "text/html"), "/board.css": ("board.css", "text/css"), "/board.js": ("board.js", "text/javascript")}
STATIONS = ("baseline", "design", "design_review", "build", "verify", "review", "you")
MAX_DIFF = 300_000


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def read_events(run) -> list[dict]:
    """Like Run.events, but a line that is being written right now is simply not there yet."""
    try:
        text = (run.folder / "events.jsonl").read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for line in text.split("\n")[:-1]:
        try:
            out.append(json.loads(line))
        except ValueError:
            break
    return out


def _answer(run, step: str) -> dict:
    try:
        value = json.loads((run.folder / "steps" / Path(step).name / "answer.json").read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def frames(run) -> list[dict]:
    """The run as a list of moments, told from the event log: what the page lists and replays."""
    out = []
    now = {"station": "baseline", "who": "", "open": 0, "commit": "", "mood": "work", "built": False,
           "passed": {"baseline": False, "design_review": False, "verify": False, "review": False}}

    def add(event, text, detail="", **change):
        passed = change.pop("passed", {})
        now.update(change)
        now["passed"] = {**now["passed"], **passed}
        out.append({**now, "at": event["at"], "text": report.clean(text), "detail": report.clean(detail)})

    for e in read_events(run):
        kind, d = e["kind"], e["data"]
        if kind == "created":
            add(e, "You started the run", d.get("title", ""))
        elif kind == "memory":
            add(e, "Reused evidence from verified goals",
                ", ".join(f"{x['file']} at {x['commit'][:8]}" for x in d["sources"]))
        elif kind == "backoff":
            add(e, f"Retrying {d['agent']} in {d['seconds']}s", "Temporary provider error")
        elif kind == "replan":
            add(e, "Repeated failure. Revisiting the design", d["commit"][:8], station="design", mood="work")
        elif kind == "attached":
            add(e, "You attached reference material", d["source"])
        elif kind == "sandbox_check" and not d["ok"]:
            add(e, "The sandbox check failed, so no agent was started", "; ".join(d["problems"]), mood="bad", who="")
        elif kind == "checks":
            first = d["step"].endswith("baseline")
            place = "baseline" if first else "verify"
            text = ("The tests pass before any change" if first else "The tests pass") if d["ok"] else (
                "The tests already fail before any change" if first else "The tests fail")
            add(e, text, station=place, who="", mood="good" if d["ok"] else "bad", passed={place: d["ok"]})
        elif kind == "answer":
            _agent_answer(run, e, now, add)
        elif kind == "commit":
            first, again = d.get("what") == "tests", now["built"]
            now["built"] = again or not first
            add(e, f"Claude {'wrote the tests first, in' if first else 'fixed it, in' if again else 'made the change, in'} {_plural(len(d['files']), 'file')}", ", ".join(d["files"]),
                station="build", who="claude", commit=d["commit"][:8], mood="work", passed={"verify": False, "review": False})
        elif kind == "red":
            add(e, "The tests fail without the change, as they should" if d["ok"] else "The tests pass without the change, so they prove nothing",
                who="", mood="good" if d["ok"] else "bad")
        elif kind == "places" and d["tried"]:
            n = d["tried"] - len(d["unnoticed"])
            add(e, f"{n} of {d['tried']} changed places are held by a test", ", ".join(d["unnoticed"]) and "No test notices " + ", ".join(d["unnoticed"]),
                who="", mood="work" if d["unnoticed"] else "good")
        elif kind in ("change_refused", "secret_refused"):
            add(e, "The change was thrown away", "; ".join(d["problems"]), station="build", mood="bad")
        elif kind == "ruling":
            dropped = d["decision"] == "drop"
            add(e, f"You decided: {d['finding']} {'is not a problem' if dropped else 'must be fixed'}", d.get("note", ""),
                open=max(0, now["open"] - dropped), mood="you")
        elif kind == "owner_note":
            add(e, "You answered", d["text"], mood="you")
        elif kind == "limits_raised":
            add(e, "You raised a limit", mood="you")
        elif kind in ("needs_you", "failed", "stopped"):
            text = {"needs_you": "The run needs you", "failed": "The run failed", "stopped": "The run was stopped"}[kind]
            add(e, text, d.get("reason", ""), who="", mood="bad" if kind == "failed" else "you")
        elif kind == "ready":
            add(e, "Tested and reviewed. It waits at your gate", d.get("reason", ""), station="you", who="", mood="you", open=0,
                passed={"verify": True, "review": True})
        elif kind == "approved":
            add(e, f"{'Your rules' if d.get('by') == 'rules' else 'You'} approved {d['commit'][:8]}", station="you", who="", mood="done", open=0)
        elif kind == "needs_your_approval":
            add(e, "Your rules sent it to you", "; ".join(d["reasons"]), station="you", who="", mood="you")
        elif kind == "landed":
            add(e, f"Brought into your local {d['branch']}", d["commit"][:8], station="you", who="", mood="done")
        elif kind == "pushed":
            add(e, f"Pushed to {d['branch']}", d["commit"][:8], station="you", who="", mood="done")
        elif kind == "deploy_waits":
            add(e, f"The deploy waits until {d['until'][11:16]}", "These are the quiet hours you set", station="you", who="", mood="done")
        elif kind == "deployed":
            add(e, "Deployed" if d["ok"] else "The deploy failed", d["commit"][:8], station="you", who="", mood="done")
        elif kind == "ship_stopped":
            add(e, "Shipping stopped", d["reason"], station="you", who="", mood="done")
        elif kind == "rejected":
            add(e, "You turned the change down", d.get("reason", ""), who="", mood="bad")
    return out


def _agent_answer(run, e: dict, now: dict, add) -> None:
    d, value = e["data"], _answer(run, e["data"]["step"])
    name = {"claude": "Claude", "codex": "Codex"}.get(d["agent"], d["agent"])
    place = {"architect": "design", "design_reviewer": "design_review", "test_writer": "build", "developer": "build", "reviewer": "review"}.get(d["role"], now["station"])
    if not d["ok"]:
        add(e, f"{name} gave no usable answer", "; ".join(d["problems"]), station=place, who=d["agent"], mood="bad")
    elif d["role"] == "architect":
        add(e, "Claude wrote the plan" if not now["open"] else "Claude revised the plan", value.get("approach", ""),
            station=place, who="claude", mood="work")
    elif place in ("design_review", "review"):
        left = sum(f.get("severity") == "blocking" for f in value.get("findings", [])) + sum(p.get("status") == "open" for p in value.get("previous", []))
        what = "plan" if place == "design_review" else "change"
        add(e, f"Codex found {_plural(left, 'problem')} in the {what}" if left else f"Codex approved the {what}", value.get("summary", ""),
            station=place, who="codex", open=left, mood="bad" if left else "good", passed={place: not left})


def _shipped(s: dict) -> str:
    done, wanted = s.get("ship") or {}, s["project"].get("ship") or {}
    if done.get("problem"):
        return "You approved it, but shipping stopped"
    if done.get("deployed"):
        return "Approved, pushed and deployed"
    if done.get("pushed"):
        return "Approved and pushed. The deploy is still to come" if wanted.get("deploy") else "Approved and pushed"
    who = "Your rules" if (s.get("approval") or {}).get("by") == "rules" else "You"
    if s.get("landed"):
        return f"Approved, and in your local {s['landed']['branch']}. Nothing was pushed"
    return f"{who} approved it. Next it is pushed" if wanted.get("push") else f"{who} approved {s['head'][:8]}. Nothing was merged or deployed"


def _live(run, silent: float) -> dict:
    """What is happening right now, in one sentence."""
    s = run.state
    pending = [f for f in s["findings"] if f["severity"] == "blocking" and f["status"] in controller.PENDING]
    commit = s["head"][:8] if s["head"] != s["base"] else ""
    n, who, mood = len(pending), "", "work"
    station = {"settled": "you", "tests": "build"}.get(s["stage"], s["stage"])
    if run.paused():
        text, mood = "Paused. Nobody is working on this run", "you"
    elif s["status"] == "running":
        plan = [f for f in pending if f["about"] == "design"]
        code = [f for f in pending if f["about"] == "code"]
        who, text = {
            "baseline": ("", "Running your tests before any change"),
            "design": ("claude", "Claude is revising the plan" if plan else "Claude is planning the change"),
            "design_review": ("codex", "Codex is checking the plan"),
            "tests": ("claude", "Claude is writing the tests first"),
            "build": ("claude", f"Claude is fixing {_plural(len(code), 'problem')}" if code else
                      "Claude is fixing the failing tests" if s["test_log"] else "Claude is building the change"),
            "verify": ("", f"Running the tests on {commit}"),
            "review": ("codex", "Codex is reviewing the change"),
            "settled": ("", "Finishing up")}[s["stage"]]
        limits = s["project"]["limits"]
        if silent > 60 * (max(limits["call_minutes"], limits["verify_minutes"]) + 2):
            text, who, mood = "Nothing has happened for a while. The run may have been cut off", "", "bad"
    else:
        text = {"ready": "Ready for you. Read the change, then approve it", "needs_you": "This run needs you",
                "approved": _shipped(s), "rejected": "You turned this change down",
                "stopped": "Stopped. It can continue where it left off", "failed": "This run failed"}.get(s["status"], s["status"])
        mood = {"approved": "done", "failed": "bad", "rejected": "bad"}.get(s["status"], "you")
        if s["status"] in ("ready", "approved"):
            station = "you"
    return {"station": station, "who": who, "open": n, "commit": commit, "mood": mood, "text": report.clean(text),
            "detail": f"Continue with roastloop resume {s['id']}" if run.paused() else report.clean(s["reason"] if s["status"] in ("needs_you", "failed", "rejected") else (s.get("ship") or {}).get("problem", "")),
            "passed": {"baseline": bool(s["verified"]), "design_review": s["stage"] not in ("baseline", "design", "design_review"),
                       "verify": bool(commit) and s["verified"] == s["head"],
                       "review": bool(commit) and s["reviewed"] == s["head"] and not n}}


def row(run) -> dict:
    s = run.state
    return {"id": s["id"], "title": report.clean(s["title"]), "project": s["project"]["name"], "status": "paused" if run.paused() else s["status"],
            "station": "you" if s["status"] in ("ready", "approved") or s["stage"] == "settled" else "build" if s["stage"] == "tests" else s["stage"], "created": s["created"]}


def detail(run) -> dict:
    s, limits = run.state, run.state["project"]["limits"]
    past = frames(run)
    marks = [p.stat().st_mtime for p in (run.folder / "state.json", run.folder / "events.jsonl", *run.folder.glob("steps/*")) if p.exists()]
    since = max(marks, default=time.time())
    steps = report.next_steps(run)
    text = lambda v: [report.clean(x) for x in v] if isinstance(v, list) else report.clean(v)
    return {**row(run), "live": _live(run, time.time() - since), "since": since, "frames": past, "next": steps, "gate": gate(run), "choices": choices(run),
            "models": [report.clean(x) for x in models.describe(Project.from_dict(s["project"]))],
            "plan": {k: text(v) for k, v in (s["design"] or {}).items()},
            "findings": [{**{k: report.clean(f[k]) for k in ("id", "title", "detail", "evidence", "file", "line", "severity", "status", "about")},
                          "history": [{"by": h["by"], "said": report.clean(h["said"])} for h in f["history"]]} for f in s["findings"]],
            "limits": [["Agent calls", s["calls"], limits["agent_calls"], ""], ["Claude budget", s["usd"], limits["claude_usd_total"], "$"],
                       ["Plan rounds", s["design_rounds"], limits["design_rounds"], ""], ["Fix rounds", s["fix_rounds"], limits["fix_rounds"], ""]],
            "head": s["head"] if s["head"] != s["base"] else ""}


_gates: dict = {}


def gate(run) -> dict | None:
    """What you need in front of you to decide. The checks are the ones `roastloop approve` makes, not a second opinion."""
    s = run.state
    if s["status"] not in ("ready", "approved", "rejected") or s["head"] == s["base"]:
        return None
    key = (s["id"], s["head"], s["status"])
    made, value = _gates.get(key, (0.0, None))
    if value is None or (s["status"] == "ready" and time.time() - made > 10):       # records can be changed while you read
        marked = report.flags(run, Workspace(run.folder, s["branch"]))
        n = len(marked["changes"])
        notes = [f"{_plural(len(marked['protected']), 'protected file')} in this change: approving asks for a second yes"] if marked["protected"] else []
        notes += [f"{_plural(len(marked['tests']), 'existing test')} edited: check that nothing was made easier"] if marked["tests"] else []
        if (found := s.get("unnoticed")) and found["places"]:
            notes.append(f"No test notices {_plural(len(found['places']), 'changed place')}: " + ", ".join(report.clean(f"{p['file']}:{p['line']}") for p in found["places"]))
        if s["status"] == "ready" and s["project"].get("auto", {}).get("approve"):
            notes = [f"Why it came to you: {x}" for x in rules.why_you(run)] or notes
        value = {"commit": s["head"][:8], "outcome": s["status"], "by": (s.get("approval") or {}).get("by", "you"), "problems": [report.clean(p) for p in controller.blockers(run)] if s["status"] == "ready" else [],
                 "checks": [{"name": "Tests", "text": f"passed on {s['head'][:8]}", "ok": s["verified"] == s["head"]},
                            {"name": "Codex", "text": f"reviewed {s['head'][:8]}", "ok": s["reviewed"] == s["head"]},
                            {"name": "Problems", "text": "none left open", "ok": not any(
                                f["severity"] == "blocking" and f["status"] in controller.PENDING for f in s["findings"])}],
                 "notes": notes, "after": [report.clean(x) for x in ship.plan(Project.from_dict(s["project"]))] if s["status"] == "ready" else [], "size": f"{_plural(n, 'file')}, {_plural(sum(max(c.lines, 0) for c in marked['changes']), 'line')}",
                 "files": [{"path": report.clean(c.path), "what": report.gitops_kind(c), "protected": c.path in marked["protected"], "test": c.path in marked["tests"]}
                           for c in marked["changes"]],
                 "approve": f"roastloop approve {s['id']}", "reject": f"roastloop reject {s['id']} --why \"...\""}
        _gates[key] = (time.time(), value)
    return value


def choices(run) -> list[dict]:
    """The findings that Claude and Codex cannot agree on, with both sides."""
    s = run.state
    if s["status"] != "needs_you" or s["reason_code"] != "disagree":
        return []
    last = lambda f, who: next((report.clean(h["said"]).removeprefix("open. ").removeprefix("disputed. ")
                                  for h in reversed(f["history"]) if h["by"] == who), "")
    return [{"id": f["id"], "title": report.clean(f["title"]), "codex": last(f, "Codex") or report.clean(f["detail"]), "claude": last(f, "Claude"),
             "fix": f"roastloop rule {s['id']} {f['id']} fix", "drop": f"roastloop rule {s['id']} {f['id']} drop"}
            for f in s["findings"] if f.get("contested") and f["status"] in controller.PENDING]


def lists() -> list[dict]:
    """Every project's ideas and tasks, as the page shows them."""
    text = lambda v: [report.clean(x) for x in v] if isinstance(v, list) else report.clean(v) if isinstance(v, str) else v
    keys = ("id", "state", "title", "kind", "why", "file", "line", "size", "risk", "protected", "done", "note", "run")
    out = []
    for name in todo.names():
        items = [{k: text(i[k]) for k in keys} for i in todo.read(name)["items"] if i["state"] != "skipped"]
        ended = [i for i in items if i["state"] == "done"][-5:]
        out.append({"project": report.clean(name), "items": [i for i in items if i["state"] != "done"] + ended[::-1]})
    return [x for x in out if x["items"]]


def _eval_row(o: dict) -> dict:
    s = o["score"]
    return {"id": o["id"], "at": o["at"], "model": report.clean(o["model"] or "the default model"), "effort": report.clean(o["effort"] or "default"), "cases": report.clean(o["cases"]), "instructions": report.clean(o["instructions"]),
            "running": o["running"], "done": len(o["results"]), "planned": o["planned"], "tokens": s["tokens"], "no_answer": s["no_answer"],
            **{k: s[k] for k in ("caught", "right_place", "false_alarms")}}


def evals() -> list[dict]:
    return [_eval_row(o) for o in review_eval.results()[:30]]


def eval_detail(wanted: str) -> dict | None:
    """One result with what Codex said about every change. What it got wrong comes first."""
    o = next((x for x in review_eval.results() if x["id"] == wanted), None)
    if not o:
        return None
    planted = {}
    try:
        cases = review_eval.load_cases()
        if review_eval.fingerprint(cases) == o["cases"]:
            planted = {c.name: f"{c.bug_file} line {c.line()}: {c.bug_line}" for c in cases}
    except (ConfigError, OSError):
        pass
    groups = ("missed", "alarm", "elsewhere", "no_answer", "right")

    def group(r):
        if r["error"]:
            return "no_answer"
        if r["version"] == "good":
            return "alarm" if r["blocked"] else "right"
        return "missed" if not r["blocked"] else "right" if r["right_place"] else "elsewhere"
    rows = [{"case": report.clean(r["case"]), "kind": report.clean(r["kind"]), "version": r["version"], "group": group(r), "error": report.clean(r["error"]),
             "planted": report.clean(planted.get(r["case"], "")) if r["version"] == "bad" else "",
             "findings": [{k: report.clean(f[k]) for k in ("severity", "file", "line", "title", "detail")} for f in r["findings"]]} for r in o["results"]]
    return {**_eval_row(o), "reviews": sorted(rows, key=lambda r: (groups.index(r["group"]), r["case"], r["version"]))}


def diff(run) -> dict:
    s = run.state
    if s["head"] == s["base"]:
        return {"diff": "", "cut": False}
    text = report.clean(Workspace(run.folder, s["branch"]).diff(s["base"], s["head"]))
    return {"diff": text[:MAX_DIFF], "cut": len(text) > MAX_DIFF}


class Handler(BaseHTTPRequestHandler):
    """GET only. There is no other method, so nothing can be changed through it."""
    server_version, sys_version = "roastloop", ""

    def log_message(self, *args) -> None:
        pass

    def _send(self, code: int, body: bytes, kind: str) -> None:
        self.send_response(code)
        for name, value in (("Content-Type", f"{kind}; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                            ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                            ("Cross-Origin-Resource-Policy", "same-origin"),
                            ("Content-Security-Policy", "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                                                        "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, value, code: int = 200) -> None:
        self._send(code, json.dumps(value, ensure_ascii=False).encode(), "application/json")

    def do_GET(self) -> None:
        host = self.headers.get("Host", "")
        if host not in self.server.doors:                   # a web page posing as this address
            return self._json({"error": "not this computer"}, 403)
        key, login = self.server.doors[host]
        if login and self.headers.get(phone.WHO) != login:  # Tailscale writes this, never the visitor
            return self._json({"error": "this board is open to its owner's own devices only"}, 403)
        url = urlsplit(self.path)
        if url.path in FILES:
            name, kind = FILES[url.path]
            return self._send(200, (PAGE / name).read_bytes(), kind)
        if not hmac.compare_digest(self.headers.get("X-Board-Key", "").encode(), key.encode()):
            return self._json({"error": "wrong key: open the address, or scan the code, that `roastloop board` shows"}, 403)
        try:
            if url.path == "/api/runs":
                return self._json([row(r) for r in reversed(store.runs())])
            if url.path == "/api/lists":
                return self._json(lists())
            if url.path == "/api/evals":
                return self._json(evals())
            wanted = parse_qs(url.query).get("id", [""])[0]
            if url.path == "/api/eval" and (found := eval_detail(wanted)):
                return self._json(found)
            run = next((r for r in store.runs() if r.state["id"] == wanted), None)
            if run and url.path in ("/api/run", "/api/diff"):
                return self._json(detail(run) if url.path == "/api/run" else diff(run))
        except (OSError, ValueError, KeyError, GitError, store.RunError) as e:
            return self._json({"error": f"this run could not be read: {type(e).__name__}"}, 500)
        return self._json({"error": "not found"}, 404)


def server(port: int, handler=Handler) -> ThreadingHTTPServer:
    s = ThreadingHTTPServer(("127.0.0.1", port), handler)
    s.daemon_threads = True
    s.key = secrets.token_urlsafe(24)
    s.doors = {f"{name}:{s.server_address[1]}": (s.key, "") for name in ("127.0.0.1", "localhost")}
    return s


def address(s) -> str:
    """The key is behind the `#`, which a browser never sends anywhere."""
    return f"http://127.0.0.1:{s.server_address[1]}/#{s.key}"


def serve(port: int, show: bool, demo: bool, to_phone: bool = False, new_key: bool = False) -> int:
    phone_key = phone.key(new_key) if to_phone else ""      # before a demo moves roastloop's folder
    folder = tempfile.TemporaryDirectory(prefix="roastloop-board-") if demo else None
    if folder:
        os.environ["ROASTLOOP_HOME"] = folder.name
    try:
        s = server(port)
    except OSError as e:
        raise store.RunError(f"port {port} cannot be used ({e.strerror}): is a board already open? Try --port {port + 1}") from None
    if demo:
        threading.Thread(target=_demo, daemon=True).start()
    print(f"- The board: {address(s)}\n- It only shows. Decisions stay in the terminal.\n- Ctrl+C closes it; runs go on.", flush=True)
    if to_phone and threading.current_thread() is threading.main_thread():
        for end in (signal.SIGTERM, signal.SIGHUP):         # a closed terminal must not leave the way in open
            signal.signal(end, signal.default_int_handler)
    try:
        with phone.door(s.server_address[1]) if to_phone else nullcontext() as way:
            if way:
                host, login = way
                s.doors[host] = (phone_key, login)
                _show_code(f"https://{host}/#{phone_key}", login)
            if show:
                webbrowser.open(address(s))
            s.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        s.server_close()
        if folder:
            folder.cleanup()
    return 0


def _show_code(link: str, login: str) -> None:
    code = qr.text(link)
    print(f"- On your phone: switch Tailscale on, then {'scan this' if code else 'open the address below'}.\n\n" + (f"{code}\n\n" if code else "")
          + f"- Or open {link}\n- It works only on devices signed in to Tailscale as {login}, and only while this is running.\n"
          "- The code is a key: do not share a picture of it. `roastloop board --phone --new-key` makes the old one useless.", flush=True)


def _demo() -> None:
    """The stand-in run from `roastloop demo`, slowed down so that it can be watched."""
    from . import demo as sample
    steps = sample.scenario(True)
    for answer in (*steps["claude"], *steps["codex"]):
        answer["sleep"] = 5
    controller.Controller(sample.prepare(steps), lambda text: None).advance()
