"""Which changes may pass without you. You write the rules, roastloop checks them, and the agents never see them.

Off by default. A change that fails a single rule comes to you, with the reason. Nothing an agent says counts here:
every point is read from the commit and the run's own records.
"""
import re

from . import controller, gitops, report
from .config import Project
from .gitops import Workspace


def why_you(run) -> list[str]:
    """Why this finished run needs your own decision. An empty list means that your rules let it pass."""
    s = run.state
    project = Project.from_dict(s["project"])
    rules = project.auto
    if not rules.approve:
        return ["you decide on every change in this project"]
    out = controller.blockers(run)
    if out:
        return out
    ws = Workspace(run.folder, s["branch"])
    changes, removed = ws.changes(s["base"], s["head"]), _removed(ws, s["base"], s["head"])
    if guarded := gitops.protected(changes, project):
        out.append(f"it touches protected files: {', '.join(guarded)}")
    is_test = lambda c: gitops.matches(c.path, project.tests)
    if outside := [c.path for c in changes if c.path not in guarded and not is_test(c) and not gitops.matches(c.path, rules.files)]:
        out.append(f"it touches files outside your rules: {', '.join(outside)}")
    if weaker := [c.path for c in changes if is_test(c) and c.kind != "A" and removed.get(c.path, 1)]:
        out.append(f"it changes or removes lines of existing tests: {', '.join(weaker)}")
    if skipped := [c.path for c in changes if is_test(c) and _skips(ws, s["base"], s["head"], c.path)]:
        out.append(f"it adds a line that can switch a test off: {', '.join(skipped)}")
    if gone := [c.path for c in changes if c.kind == "D"]:
        out.append(f"it deletes files: {', '.join(gone)}")
    if programs := [c.path for c in changes if c.mode == "100755"]:
        out.append(f"it touches files that can be run as programs: {', '.join(programs)}")
    size = sum(max(c.lines, 0) for c in changes)
    if size > rules.max_lines:
        out.append(f"it is {size} lines, and your rules allow {rules.max_lines}")
    if argued := [f["id"] for f in s["findings"] if f.get("ruling") or any(h["said"].startswith("disputed") for h in f["history"])]:
        out.append(f"Claude and Codex argued about {', '.join(argued)}")
    return [report.clean(x) for x in out]


def _skips(ws: Workspace, base: str, head: str, path: str) -> bool:
    added = [x[1:] for x in ws.git("diff", "--text", "-U0", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", base, head, "--", path).split("\n")
             if x.startswith("+") and not x.startswith("+++ ")]
    return any(re.search(r"skip|xfail|\bdisabled?\b|\.only\b|pytestmark", x, re.I) for x in added)


def _removed(ws: Workspace, base: str, head: str) -> dict[str, int]:
    """Lines taken away per file. A binary file counts as changed."""
    out = {}
    for row in ws.git("diff", "--numstat", "-z", "--no-renames", base, head).split("\0"):
        if row:
            _, minus, path = row.split("\t", 2)
            out[path] = 1 if minus == "-" else int(minus)
    return out
