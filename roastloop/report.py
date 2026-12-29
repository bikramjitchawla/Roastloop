"""report.md: the whole run on one page, written for the person who has to decide."""
import json
import shlex
from pathlib import Path

from . import gitops
from .config import Project


def clean(text) -> str:
    """Agents' text on your terminal: no control characters, so it cannot move the cursor or hide a line."""
    return "".join(c if c in "\n\t" or (ord(c) >= 32 and not 127 <= ord(c) <= 159 and c not in _BIDI) else "?" for c in str(text))


_BIDI = "\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def flags(run, ws) -> dict:
    project = Project.from_dict(run.state["project"])
    changes = ws.changes(run.state["base"], run.state["head"])
    return {"changes": changes, "protected": gitops.protected(changes, project),
            "tests": gitops.touched_tests(changes, project)}


def next_steps(run) -> list[str]:
    s, i = run.state, run.state["id"]
    if s["status"] == "ready":
        return [f"Read the change: `roastloop diff {i}`", f"Approve this exact commit: `roastloop approve {i}`",
                f"Or turn it down: `roastloop reject {i} --why \"...\"`"]
    if s["status"] == "approved":
        repo, branch = s["project"]["repo"], s["branch"]
        if s["project"].get("ship", {}).get("push"):
            done = s.get("ship") or {}
            want = bool(s["project"]["ship"]["deploy"])
            out = [f"Pushed: {done['pushed'][:8]}"] if done.get("pushed") else []
            out += [f"Deployed: {done['deployed'][:8]}"] if done.get("deployed") else []
            out += [f"Not finished: {done['problem']}"] if done.get("problem") else []
            return out if done.get("pushed") and (done.get("deployed") or not want) else [*out, f"Push and deploy it: `roastloop ship {i}`" if want else f"Push it: `roastloop ship {i}`"]
        remote = s["project"].get("ship", {}).get("remote", "origin")
        push = lambda name, more="": f"`git -C {shlex.quote(repo)} push {more}{shlex.quote(remote)} {shlex.quote(name)}`"
        if landed := s.get("landed"):
            return [f"It is in your local {landed['branch']}. Nothing was pushed",
                    f"Push it. If {landed['branch']} has an open pull request, this updates it: {push(landed['branch'])}"]
        base = s["project"]["base"]
        return [f"Bring it into your local {base}: `roastloop land {i}`",
                f"Then push {base}. If it has an open pull request, that updates it: {push(base)}",
                f"Only for a new pull request, take the run's own branch instead: `git -C {shlex.quote(repo)} fetch {shlex.quote(str(run.folder / 'repo.git'))} {branch}:{branch}`",
                f"and push that one: {push(branch, '-u ')}",
                f"Before you deploy, confirm the commit: `roastloop check {i} --commit <commit>`",
                "Nothing was merged or deployed."]
    if s["status"] == "needs_you":
        return {"questions": [f"Answer: `roastloop answer {i} \"...\"`"],
                "disagree": [f"Side with Codex: `roastloop rule {i} <finding> fix --note \"...\"`",
                             f"Side with Claude: `roastloop rule {i} <finding> drop --note \"...\"`"],
                "calls": [f"Allow more: `roastloop extend {i} --calls 6`"],
                "tests": [f"Give guidance and one more try: `roastloop answer {i} \"...\"`",
                          "If this cannot be tested, turn it down and set `first = false` under `[tdd]` in the project file for the next run"],
                "budget": [f"Allow more: `roastloop extend {i} --usd 5`"],
                "size": [f"Accept the size: `roastloop extend {i} --lines 300`"],
                "rounds": [f"Give guidance and one more try: `roastloop answer {i} \"...\"`",
                           f"Or settle a finding: `roastloop rule {i} <finding> drop --note \"...\"`"],
                }.get(s["reason_code"], [f"Give guidance and one more try: `roastloop answer {i} \"...\"`"]) + [f"Then: `roastloop resume {i}`"]
    if s["reason_code"] == "setup":
        return ["Start it again with `roastloop start`: nothing was done in this one"]
    if s["status"] in ("stopped", "failed") or run.paused():
        return [f"Continue where it left off: `roastloop resume {i}`"]
    return []


def held(s: dict) -> list[str]:
    """How much of the change a test would notice if it went missing."""
    found = s.get("unnoticed")
    if not found or not found["tried"]:
        return []
    return [f"- **Held by a test:** {found['tried'] - len(found['places'])} of {found['tried']} changed places" + (f" ({found['left']} not tried)" if found["left"] else ""),
            *[f"  - No test notices `{p['file']}:{p['line']}`: `{p['text']}`" for p in found["places"]]]


def text(run, ws) -> str:
    s, f = run.state, flags(run, ws)
    out = [f"# {s['title']}", "", f"- **Run:** {s['id']}", f"- **Status:** {'paused, nobody is working on it' if run.paused() else s['status'].replace('_', ' ')}" + (f" ({s['reason']})" if s["reason"] else ""),
           f"- **Commit:** {s['head']}" + (" (no change yet)" if s["head"] == s["base"] else ""), f"- **Based on:** {s['base']}"]
    if s["head"] != s["base"]:
        good = lambda key: "yes, this commit" if s[key] == s["head"] else "not this commit"
        out += [f"- **Tests passed:** {good('verified')}", *held(s), f"- **Codex reviewed:** {good('reviewed')}"]
    out += [f"- **Used:** {s['calls']} agent calls, about ${s['usd']:.2f} for Claude, {s['tokens']:,} tokens for Codex"]
    if f["changes"]:
        out += ["", "## Files", ""]
        for c in f["changes"]:
            marks = [m for m, on in (("PROTECTED", c.path in f["protected"]), ("existing test edited", c.path in f["tests"])) if on]
            out.append(f"- `{c.path}`: {gitops_kind(c)}" + (f" ({', '.join(marks)})" if marks else ""))
    if s.get("attached"):
        out += ["", "## Reference material", "", *[f"- {a['source']} (copy: `{a['file']}`, sha256 {a['sha256'][:12]})" for a in s["attached"]]]
    if s["design"]:
        out += ["", "## Plan", "", f"- **Cause:** {s['design']['cause']}", f"- **Approach:** {s['design']['approach']}"]
        out += [f"- **Risk:** {r}" for r in s["design"]["risks"]]
        out += [f"- **Left alone:** {r}" for r in s["design"]["out_of_scope"]]
        if s["reason_code"] == "questions":
            out += ["", "## Questions for you", "", *[f"- {q}" for q in s["design"]["questions"]]]
    if s["summary"]:
        out += ["", "## What Claude says it did", "", s["summary"]]
    if s.get("remarks"):
        out += ["", "## What Claude adds (not in the commit message)", "", *[f"- {' '.join(x.split())}" for x in s["remarks"]]]
    if s["findings"]:
        out += ["", "## Findings", ""]
        for x in s["findings"]:
            where = f" `{x['file']}:{x['line']}`" if x["file"] else ""
            out.append(f"- **{x['id']}, {x['severity']}, {x['status'].replace('_', ' ')}:** {x['title']}{where}")
            out += [f"  - Codex: {x['detail']} Evidence: {x['evidence']}", *[f"  - {h['by']}: {h['said']}" for h in x["history"]]]
    if s["test_log"]:
        out += ["", "## Failing tests", "", "```", *s["test_log"].splitlines()[-25:], "```"]
    if s["notes"]:
        out += ["", "## Your decisions", "", *[f"- {n}" for n in s["notes"]]]
    steps = next_steps(run)
    if steps:
        out += ["", "## Next", "", *[f"- {x}" for x in steps]]
    return clean("\n".join(out)) + "\n"


def gitops_kind(c) -> str:
    size = "binary" if c.lines < 0 else f"{c.lines} line{'' if c.lines == 1 else 's'}"
    return {"A": "added", "M": "changed", "D": "deleted"}.get(c.kind, "type changed") + f", {size}"


def write(run, ws) -> None:
    (run.folder / "report.md").write_text(text(run, ws), encoding="utf-8")
