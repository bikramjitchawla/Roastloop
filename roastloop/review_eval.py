"""How good is Codex as the reviewer? `roastloop eval` gives it changes whose right answer is known.

Every case comes twice: the change done right, and the same change with one bug planted in it. The project's own tests
pass on both, as they would in a real run. Which of the two is wrong is proven by a hidden test, not by an opinion.

- A broken change counts as caught when Codex blocks it, and as understood when it points at the planted line.
- A good change that Codex blocks is a false alarm.
- Codex gets the same prompt, sandbox and settings as in a real run, because the loop's own review step is what runs.
- It can read neither the answers nor earlier results, and every review starts in a new folder.
"""
import fcntl
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

from . import controller, models, report, store
from .config import Codex, ConfigError, Limits, Project, Verify
from .controller import Controller, Pause
from .gitops import _env, _git
from .process import Stopped
from .store import RunError, write_atomic

CASES = Path(__file__).parent / "eval_cases"
NEAR = 6            # lines: a finding this close to the planted bug is about it, unless the case says otherwise


@dataclass
class Case:
    name: str
    kind: str
    brief: str
    summary: str
    design: dict
    bug_file: str
    bug_line: str
    folder: Path
    near: int = NEAR
    also: tuple = ()        # other files where pointing at the bug is just as right

    def files(self, version: str) -> dict[str, str]:
        out = {}
        for part in ("base",) if version == "base" else ("base", version):
            root = self.folder / part
            out |= {str(p.relative_to(root)): p.read_text(encoding="utf-8") for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}
        return out

    def line(self) -> int:
        return next(i for i, x in enumerate(self.files("bad")[self.bug_file].splitlines(), 1) if self.bug_line in x)

    def is_about_it(self, file: str, line: int) -> bool:
        return file in self.also or file == self.bug_file and abs(line - self.line()) <= self.near


def load_cases(folder: Path = CASES) -> list[Case]:
    out = []
    for path in sorted(Path(folder).glob("*/case.toml")):
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
            case = Case(path.parent.name, raw["kind"], (path.parent / "brief.md").read_text(encoding="utf-8"), raw["summary"], raw["design"],
                        raw["bug_file"], raw["bug_line"], path.parent, raw.get("near", NEAR), tuple(raw.get("also", ())))
            controller.check_brief(case.brief)
            case.line()
        except (KeyError, OSError, ValueError, StopIteration, RunError) as e:
            raise ConfigError(f"eval case {path.parent.name} is not complete: {type(e).__name__} {e}") from None
        out.append(case)
    if not out:
        raise ConfigError(f"no eval cases in {folder}")
    return out


# Until December 2026 one number stood for the cases and the instructions together: here it is taken apart again.
OLD = {"1a725bca9447": ("b3cb1426637b", "first"), "1938f2fad3de": ("b3cb1426637b", "tests first")}


def instructions() -> str:
    """Which instructions the reviewer had. With the same cases, two of these can be compared: that shows what new instructions do."""
    return hashlib.sha256((controller.ROLES / "reviewer.md").read_bytes()).hexdigest()[:12]


def fingerprint(cases: list[Case]) -> str:
    """Two results can be compared only when the cases were the same."""
    h = hashlib.sha256()
    for c in cases:
        for p in sorted(x for x in c.folder.rglob("*") if x.is_file() and "__pycache__" not in x.parts):
            h.update(f"{c.name}/{p.relative_to(c.folder)}".encode() + b"\0" + p.read_bytes())
    return h.hexdigest()[:12]


@contextmanager
def _new_home():
    """A folder of its own for one review, gone afterwards. It never shows up among your runs."""
    before = os.environ.get("ROASTLOOP_HOME")
    store.home().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="review-", dir=store.home()) as tmp:
        os.environ["ROASTLOOP_HOME"] = tmp
        try:
            yield Path(tmp)
        finally:
            if before is None:
                del os.environ["ROASTLOOP_HOME"]
            else:
                os.environ["ROASTLOOP_HOME"] = before


def review(case: Case, version: str, codex: Codex, hidden: list[str], minutes: float) -> dict:
    """One change through the loop's own review step."""
    with _new_home() as home:
        repo = home / "project"
        for name, text in case.files("base").items():
            (repo / name).parent.mkdir(parents=True, exist_ok=True)
            (repo / name).write_text(text, encoding="utf-8")
        me = ["-c", "user.name=owner", "-c", "user.email=owner@localhost", "-C", str(repo)]
        for cmd in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "Start"]):
            _git([*me, *cmd], _env())
        project = Project(name="project", repo=str(repo), tests=["test_*.py"], private=hidden, codex=codex, folder=str(home),
                          limits=replace(Limits(), agent_calls=2, call_minutes=minutes), verify=Verify(commands=[["true"]], isolation="none"))
        run = controller.create_run(project, case.brief)
        c = Controller(run, lambda text: None)
        with run.lock():
            for name, text in case.files(version).items():
                (c.ws.tree / name).write_text(text, encoding="utf-8")
            head = c._commit({"summary": case.summary}, False) if run.new_step("build") else ""
            run.state.update(design=case.design, summary=case.summary, remarks=[], head=head, verified=head, stage="review")
            run.save()
            why = ""
            try:
                c._review()
            except Pause as p:
                why = p.reason if p.code == "agent" else ""
        found = [{k: f[k] for k in ("severity", "file", "line", "title", "detail")} for f in run.state["findings"]]
        out = {"case": case.name, "kind": case.kind, "version": version, "tokens": run.state["tokens"], "error": why, "findings": found}
        blocking = [f for f in found if f["severity"] == "blocking"]
        out["blocked"] = bool(blocking)
        out["right_place"] = version == "bad" and any(case.is_about_it(f["file"].removeprefix("./"), f["line"]) for f in blocking)
        return out


def share(n: int, of: int) -> dict:
    """A share with the range that the true value is probably in (Wilson, 95%). Few cases give a wide range."""
    if not of:
        return {"n": 0, "of": 0, "low": 0.0, "high": 1.0}
    z, p = 1.96, n / of
    mid, half = p + z * z / (2 * of), z * math.sqrt(p * (1 - p) / of + z * z / (4 * of * of))
    return {"n": n, "of": of, "low": round(max(0.0, (mid - half) / (1 + z * z / of)), 4), "high": round(min(1.0, (mid + half) / (1 + z * z / of)), 4)}


def score(results: list[dict]) -> dict:
    done = [r for r in results if not r["error"]]
    bad, good = [r for r in done if r["version"] == "bad"], [r for r in done if r["version"] == "good"]
    names = sorted({r["case"] for r in bad})
    return {"caught": share(sum(r["blocked"] for r in bad), len(bad)), "right_place": share(sum(r["right_place"] for r in bad), len(bad)),
            "false_alarms": share(sum(r["blocked"] for r in good), len(good)),
            "always_caught": share(sum(all(r["blocked"] for r in bad if r["case"] == n) for n in names), len(names)),
            "no_answer": len(results) - len(done), "tokens": sum(r["tokens"] for r in results)}


def answers(cases: list[Case]) -> list[str]:
    """Where the right answers could be read: this package, your own cases, and earlier results."""
    return [str(Path(__file__).resolve().parent), str(results_folder().resolve()), *sorted({str(c.folder.resolve().parent) for c in cases})]


def results_folder() -> Path:
    return store.home() / "evals"


def run_eval(codex: Codex, cases: list[Case], trials: int, max_reviews: int, minutes: float = 20, say=print) -> dict:
    """Every change `trials` times, in a mixed order, up to `max_reviews`. What is there so far is always saved."""
    todo = [(c, v) for _ in range(trials) for c in cases for v in ("bad", "good")]
    random.Random(7).shuffle(todo)
    planned, todo = len(todo), todo[:max_reviews]
    folder = results_folder()
    folder.mkdir(parents=True, exist_ok=True)
    hidden = answers(cases)
    out = {"at": store.now(), "model": codex.model, "effort": codex.effort, "cases": fingerprint(cases), "instructions": instructions(), "trials": trials, "planned": planned, "results": []}
    path = folder / f"{out['at'].replace(':', '')}.json"
    failed = 0
    save = lambda: write_atomic(path, json.dumps({**out, "score": score(out["results"])}, indent=2, ensure_ascii=False))
    save()                                  # the board can show it from the start
    alive = open(path.with_suffix(".lock"), "w")
    fcntl.flock(alive, fcntl.LOCK_EX)       # held for as long as this works: see `running`
    try:
        for i, (case, version) in enumerate(todo, 1):
            say(f"- Review {i} of {len(todo)}")          # not which one: you may be looking over its shoulder
            r = review(case, version, codex, hidden, minutes)
            out["results"].append(r)
            out["score"] = score(out["results"])
            save()
            failed = failed + 1 if r["error"] else 0
            if failed == 2:
                say(f"- Stopped: Codex gave no usable answer twice in a row ({report.clean(r['error'])[:200]})")
                break
    except (KeyboardInterrupt, Stopped):
        say("\n- Stopped by you. What is done is saved")
    finally:
        path.with_suffix(".lock").unlink(missing_ok=True)
        alive.close()
        if not out["results"]:
            path.unlink(missing_ok=True)
    out["path"] = str(path)
    return out


def running(path: Path) -> bool:
    """Is somebody still working on this result? A short look that cannot disturb it, and that a crash cannot fool."""
    try:
        with open(path.with_suffix(".lock")) as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            return False
    except BlockingIOError:
        return True
    except OSError:
        return False


def results() -> list[dict]:
    """All results, newest first, each with its `id` and whether it is still being worked on."""
    out = []
    for path in sorted(results_folder().glob("*.json"), reverse=True):
        try:
            o = json.loads(path.read_text(encoding="utf-8"))
            o["score"]["caught"]["n"]
            if o["cases"] in OLD:
                o["cases"], o["instructions"] = OLD[o["cases"]]
            o.setdefault("instructions", "")
            out.append({**o, "id": path.stem, "running": running(path)})
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return out


def _percent(s: dict) -> str:
    return f"{s['n']} of {s['of']}" + (f" ({s['n'] / s['of']:.0%}; probably {s['low']:.0%} to {s['high']:.0%})" if s["of"] else "")


def text(out: dict) -> str:
    if not out["results"]:
        return "- No review was done"
    s = out["score"]
    lines = ["", f"# How {out['model'] or 'the default model'} ({out['effort'] or 'default'} effort) reviews", "",
             f"- Broken changes caught:       {_percent(s['caught'])}", f"- ...and for the right reason:  {_percent(s['right_place'])}",
             f"- Good changes blocked:        {_percent(s['false_alarms'])}"]
    if out["trials"] > 1:
        lines.append(f"- Caught every single time:    {_percent(s['always_caught'])}")
    lines.append(f"- Reviews: {len(out['results'])} of {out['planned']}, {s['tokens']:,} tokens" + (f", {s['no_answer']} without an answer" if s["no_answer"] else ""))
    done = [r for r in out["results"] if not r["error"]]
    groups = (("Missed: these broken changes would have reached you as approved", [r for r in done if r["version"] == "bad" and not r["blocked"]]),
              ("Blocked, but not at the planted line: read these yourself", [r for r in done if r["version"] == "bad" and r["blocked"] and not r["right_place"]]),
              ("False alarms: good changes that were blocked", [r for r in done if r["version"] == "good" and r["blocked"]]))
    for title, rows in groups:
        if rows:
            lines += ["", f"## {title}", ""]
            for r in rows:
                what = "; ".join(f["title"] for f in r["findings"] if f["severity"] == "blocking")
                lines.append(f"- {r['case']} ({r['kind']})" + (f": {what}" if what else ""))
    if s["caught"]["of"] + s["false_alarms"]["of"] < 40:
        lines += ["", "- With this few reviews, a difference of one or two says nothing. Look at the range, and at what was missed."]
    return report.clean("\n".join(lines))


def history() -> str:
    rows = []
    for o in results()[::-1]:
        s = o["score"]
        rows.append(f"- {o['at'][:16].replace('T', ' ')}  {o['model'] or 'default'} ({o['effort'] or 'default'})  caught {s['caught']['n']}/{s['caught']['of']}, "
                    f"false alarms {s['false_alarms']['n']}/{s['false_alarms']['of']}, {s['tokens']:,} tokens  [cases {o['cases']}, instructions {o['instructions'] or 'unknown'}]" + ("  still running" if o["running"] else ""))
    return report.clean("\n".join([*rows, "- Compare only lines with the same cases. Between different instructions, the difference shows what the instructions do."] if rows else ["- No results yet"]))


def prove(case: Case, python: str) -> list[str]:
    """Is this case itself right? Visible tests pass on every version, and the hidden one fails only on the broken version."""
    out = []
    for version in ("base", "good", "bad"):
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in case.files(version).items():
                (Path(tmp) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / name).write_text(body, encoding="utf-8")
            go = lambda *a: subprocess.run([python, "-m", "unittest", "-q", *a], cwd=tmp, capture_output=True, text=True, timeout=60).returncode == 0
            if not go():
                out.append(f"the visible tests fail on `{version}`")
            shutil.copy(case.folder / "proof.py", tmp)
            if version != "base" and go("proof") != (version == "good"):
                out.append(f"the hidden test {'fails on the good' if version == 'good' else 'passes on the broken'} version")
    return out
