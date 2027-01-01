"""Owner-only actions on the local workspace. No pairing endpoint can issue a code."""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time

from . import board, cli, config, controller, discovery, gitops, leaks, models, report, ship, store, todo
from .store import RunError


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def issue(key):
    cli.require_person("unlocking owner controls")
    code = secrets.token_hex(8)
    store.write_private(store.home() / "owner-pair", digest([key, code]))
    return code


class Session:
    def __init__(self, key):
        self.key = key
        self.token = ""
        self.until = 0
        self.lock = threading.Lock()

    def authorize(self, data, token):
        if any(os.environ.get(m) for m in cli.AGENT_MARKS):
            raise RunError("launch roastloop from your own terminal")
        with self.lock:
            if data.get("action") == "pair":
                path = store.home() / "owner-pair"
                if not path.is_file() or time.time() - path.stat().st_mtime > 120:
                    raise RunError("run roastloop in your terminal for a fresh code")
                expected = path.read_text()
                path.unlink()
                if not hmac.compare_digest(expected, digest([self.key, data.get("code")])):
                    raise RunError("incorrect code, run roastloop for a new one")
                self.token = secrets.token_urlsafe(32)
                self.until = time.monotonic() + 1800
                return {"token": self.token}
            if not self.token or time.monotonic() >= self.until or not hmac.compare_digest(token.encode(), self.token.encode()):
                raise RunError("unlock owner controls with a fresh terminal code")
            if data.get("action") == "lock":
                self.token = ""
                return {"locked": True}


def review(run):
    s = run.state
    if s["status"] not in ("ready", "needs_you"):
        raise RunError("this run is not waiting for a decision")
    return dict(revision=digest(s), title=report.clean(s["title"]), head=s["head"], status=s["status"],
                reason=report.clean(s["reason"]), code=s["reason_code"], choices=board.choices(run),
                questions=[report.clean(q) for q in (s["design"] or {}).get("questions", [])],
                gate=board.gate(run), patch=board.diff(run) if s["status"] == "ready" else None)


def decide(run, data, jobs=None):
    s = run.state
    if digest(s) != data.get("revision") or s["head"] != data.get("head"):
        raise RunError("run changed, reopen the decision")
    action = data["action"]
    text = data.get("text", "")
    if not isinstance(text, str) or len(text) > 4000 or leaks.kind(text):
        raise RunError("check your note for secrets or excessive length")
    text = text.strip()
    if action == "approve" and s["status"] == "ready":
        if data.get("confirm") != s["head"][:8]:
            raise RunError("type the first eight commit characters")
        flags = report.flags(run, gitops.Workspace(run.folder, s["branch"]))
        if flags["protected"] and data.get("protected") != "protected":
            raise RunError("type protected to confirm protected files")
        after = ship.plan(config.Project.from_dict(s["project"]))
        if after and data.get("delivery") is not True:
            raise RunError("confirm the configured delivery steps")
        if after:
            if jobs is None:
                raise RunError("delivery requires a running workspace")
            jobs.approve_and_deliver(run, s)
            return f"Approved {s['head'][:8]}. Delivery runs in the background. Check the run for progress."
        controller.approve(run, s["head"], expected=s)
        return "Approved " + s["head"][:8]
    if not text:
        raise RunError("enter your answer or reason")
    if action == "reject" and s["status"] in ("ready", "needs_you"):
        controller.reject(run, text, expected=s)
        return "Rejected"
    if action == "answer" and s["status"] == "needs_you" and s["reason_code"] == "questions":
        controller.answer(run, text, expected=s)
    elif action == "rule" and data.get("decision") in ("fix", "drop") and any(
            c["id"] == data.get("finding") for c in board.choices(run)):
        controller.rule(run, data["finding"], data["decision"], text, expected=s)
    else:
        raise RunError("decision is not available for this run")
    return "Decision recorded. A waiting queue will continue when all decisions are resolved."


def command(jobs, data):
    from .workspace import registered
    action, name = data.get("action"), data.get("project")
    if not isinstance(name, str) or name not in registered():
        raise RunError("choose a registered project")
    path = cli.project_file(name)
    project = config.load(path)
    if project.name != name:
        raise RunError("project name mismatch")
    if action == "settings":
        return {"values": {k: getattr(getattr(project, section), field) for k, (section, field) in models.KEYS.items()},
                "revision": store.sha256(path)}
    if action in ("save-models", "accept-context"):
        with todo.one_at_a_time(name):
            if jobs.active():
                raise RunError("pause the queue and wait for it to stop first")
            if action == "accept-context":
                discovery.accept(project, data)
                return {"message": "Saved reviewed context for this commit."}
            wanted = data.get("values")
            if not isinstance(wanted, dict) or set(wanted) != set(models.KEYS):
                raise RunError("invalid model fields")
            models.apply(project, wanted)
            if wanted["codex_effort"] and wanted["codex_effort"] not in config.EFFORTS:
                raise RunError("invalid Codex effort")
            if data.get("revision") != store.sha256(path):
                raise RunError("settings changed, reopen models")
            models.save(path, wanted)
            return {"message": "Models saved for new runs. Check setup to verify local availability."}
    if not isinstance(data.get("run"), str) or not data["run"]:
        raise RunError("select a run")
    run = store.find(data["run"])
    s = run.state
    if s["id"] != data["run"] or s["project"]["name"] != name or s["project"]["repo"] != project.repo:
        raise RunError("run and project do not match")
    return review(run) if action == "review" else {"message": decide(run, data, jobs)}
