"""A run on disk: state.json (where we are), events.jsonl (what happened), and one folder per step.

The event log is a hash chain and records the hash of every file a step produced, so `roastloop audit` can tell
when something was edited afterwards. It is tamper-evident, not tamper-proof: whoever can rewrite the whole
folder can rebuild the chain.
"""
import fcntl
import hashlib
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


class RunError(Exception):
    pass


class Busy(RunError):
    """Another terminal works on this run right now."""


def home() -> Path:
    return Path(os.environ.get("ROASTLOOP_HOME", "~/.roastloop")).expanduser()


def adopt_old_home() -> str:
    """Until December 2026 this was called ccloop. Take its folder over, once: your settings, runs, keys and any STOP file."""
    old, new = Path("~/.ccloop").expanduser(), Path("~/.roastloop").expanduser()
    if "ROASTLOOP_HOME" in os.environ or new.exists() or not old.is_dir() or old.is_symlink():
        return ""
    old.rename(new)
    return f"Moved your settings and runs from {old} to {new}"


def now(exact: str = "seconds") -> str:
    return datetime.now(timezone.utc).isoformat(timespec=exact)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def write_private(path: Path, text: str) -> None:
    """For a key or a token: nobody else on this computer can read it, not even while it is being written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600), "w", encoding="utf-8") as f:
        os.fchmod(f.fileno(), 0o600)
        f.truncate()
        f.write(text)


def _event_hash(event: dict) -> str:
    body = {k: v for k, v in event.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Run:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.state: dict = {}
        self.interrupt = None  # scoped to the worker handling this run

    @classmethod
    def create(cls, folder: Path, state: dict) -> "Run":
        folder.mkdir(parents=True, mode=0o700)
        run = cls(folder)
        run.state = state
        run.save()
        return run

    @classmethod
    def open(cls, folder: Path) -> "Run":
        run = cls(folder)
        run.reload()
        return run

    def reload(self) -> None:
        try:
            self.state = json.loads((self.folder / "state.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise RunError(f"no run at {self.folder}") from None

    def save(self) -> None:
        write_atomic(self.folder / "state.json", json.dumps(self.state, indent=2, ensure_ascii=False))

    # ---- events -----------------------------------------------------------------------------------------
    @property
    def _log(self) -> Path:
        return self.folder / "events.jsonl"

    def events(self) -> list[dict]:
        if not self._log.exists():
            return []
        lines = self._log.read_text(encoding="utf-8").split("\n")
        tail = lines.pop()              # empty, unless a crash cut the last line short
        events = [json.loads(x) for x in lines]
        if tail:
            raise RunError("the event log ends in a half-written line")
        return events

    def repair_log(self) -> bool:
        """Drop a last line that a crash cut short. Complete lines are never touched."""
        if not self._log.exists():
            return False
        data = self._log.read_bytes()
        if not data or data.endswith(b"\n"):
            return False
        with open(self._log, "r+b") as f:
            f.truncate(data.rfind(b"\n") + 1)
        return True

    def event(self, kind: str, **data) -> dict:
        past = self.events()
        event = {"n": len(past) + 1, "at": now(), "kind": kind, "data": data,
                 "prev": past[-1]["hash"] if past else GENESIS}
        event["hash"] = _event_hash(event)
        with open(self._log, "a", encoding="utf-8") as f:
            f.write(json.dumps(event, sort_keys=True, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        return event

    def record_file(self, path: Path) -> None:
        self.event("file", path=str(path.relative_to(self.folder)), sha256=sha256(path))

    def audit(self) -> list[str]:
        """Problems found; an empty list means that the log is intact and every recorded file is unchanged."""
        try:
            events = self.events()
        except (RunError, json.JSONDecodeError) as e:
            return [f"event log unreadable: {e}"]
        problems, prev, files = [], GENESIS, {}
        for i, event in enumerate(events, 1):
            if event.get("n") != i or event.get("prev") != prev or event.get("hash") != _event_hash(event):
                problems.append(f"event {i} was changed, removed or reordered")
                break
            prev = event["hash"]
            if event["kind"] == "file":
                files[event["data"]["path"]] = event["data"]["sha256"]
        for name, digest in files.items():
            path = self.folder / name
            if not path.exists():
                problems.append(f"{name} is missing")
            elif sha256(path) != digest:
                problems.append(f"{name} was changed after it was recorded")
        approval = self.state.get("approval")
        if approval and not any(e["kind"] == "approved" and e["data"].get("commit") == approval["commit"]
                                for e in events):
            problems.append("the approval is not in the event log")
        return problems

    # ---- steps ------------------------------------------------------------------------------------------
    def new_step(self, name: str) -> Path:
        self.state["steps"] += 1
        self.save()
        folder = self.folder / "steps" / f"{self.state['steps']:02d}-{name}"
        folder.mkdir(parents=True)
        return folder

    # ---- one controller at a time, and a way to stop it ---------------------------------------------------
    @contextmanager
    def lock(self):
        with open(self.folder / "lock", "w") as f:
            for left in range(20, -1, -1):      # `worked_on` may be looking at this very moment
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if not left:
                        raise Busy("this run is already being worked on in another terminal") from None
                    time.sleep(0.05)
            yield

    def worked_on(self) -> bool:
        """Does somebody hold the lock? A look that never waits. It holds a shared lock for an instant, which `lock` waits out."""
        try:
            with open(self.folder / "lock") as f:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
                return False
        except BlockingIOError:
            return True
        except OSError:
            return False

    def paused(self) -> bool:
        """The state says "running", but nobody is at work: after a decision of yours, or after a crash."""
        if self.state["status"] != "running" or self.worked_on():
            return False
        self.reload()                           # it may have ended between the two looks
        return self.state["status"] == "running"

    def stop_requested(self) -> bool:
        return ((self.folder / "STOP").exists() or (home() / "STOP").exists()
                or (self.interrupt is not None and self.interrupt.is_set()))


def missed_stops() -> list[str]:
    """Files that look like a STOP file and stop nothing, because the name is not exactly right."""
    if (home() / "STOP").exists() or not home().is_dir():       # on most Macs `stop` is the same file as `STOP`, and works
        return []
    return sorted(p.name for p in home().iterdir() if "".join(c for c in p.name.lower() if c.isalpha()) in
                  ("stop", "stops", "stopall", "stopped", "stopfile", "stopmd", "stoprtf", "stoptext", "stoptxt"))


def runs() -> list[Run]:
    root = home() / "runs"
    found = [Run.open(p.parent) for p in root.glob("*/*/state.json")] if root.exists() else []
    return sorted(found, key=lambda r: r.state["created"])


def find(run_id: str) -> Run:
    matches = [r for r in runs() if r.state["id"].startswith(run_id)]
    if len(matches) != 1:
        raise RunError(f"{'no run' if not matches else 'more than one run'} starts with {run_id!r} (see `roastloop status`)")
    return matches[0]
