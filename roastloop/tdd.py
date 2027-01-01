"""Tests first, and proof that they are worth something. All of it is plain code: no agent's word counts here.

- The tests are written before the change, in a step where nothing but tests may be touched, and they must fail.
- When everything passes, the tests must still fail without the change. Otherwise they prove nothing.
- Then every changed place is taken out again, one at a time. A place whose loss no test notices is shown to Codex,
  which has to judge it, and to you.
"""
import re
import time

from . import gitops, verify
from .config import Project

TEXT = ("*.md", "*.rst")            # nothing to test there
LONG = 8            # statements in a block before it is looked at piece by piece
_CLOSES = re.compile(r"\s*([\])}]|(else|elif|except|finally|catch|end)\b)")
_REMARK = re.compile(r"\s*(#(?!\s*(?:include|define|undef|if|elif|else|endif|pragma)\b)|//|/\*|\*(?:[\s/]|$)|--\s|<!--|import\s|from\s+\S+\s+import\b|$)")      # an unused import is no missing test


def is_code(path: str, project: Project) -> bool:
    return not gitops.matches(path, (*project.tests, *TEXT))


def first_step(state: dict) -> str:
    """What comes after the plan. A plan that changes only tests or text, or that names no test, has nothing to write first."""
    project, design = Project.from_dict(state["project"]), state["design"] or {}
    names = [re.split(r"[\s:(,]", f.strip().strip("`"))[0].strip("`") for f in design.get("files", [])]
    wanted = project.tdd.first and any(t.strip() for t in design.get("tests", [])) and any(n and is_code(n, project) for n in names)
    return "tests" if wanted else "build"


def _depth(text: str) -> int:
    return len(text.expandtabs(4)) - len(text.expandtabs(4).lstrip())


def _units(rows: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    """Statements with everything that is indented below them. This needs no knowledge of the language."""
    least, out = min((_depth(t) for _, t in rows if t.strip()), default=0), []
    for row in rows:
        same = row[1].strip() and _depth(row[1]) == least and not _CLOSES.match(row[1])
        if not out or same and not all(t.strip().startswith("@") for _, t in out[-1] if t.strip()):
            out.append([])
        out[-1].append(row)
    return out


def _pieces(rows: list[tuple[int, str]]) -> list[list[tuple[int, str]]]:
    """Added lines in parts that are worth taking out alone: a long block gives its inner statements instead."""
    out = []
    for unit in _units(rows):
        full = [i for i, r in enumerate(unit) if r[1].strip()]
        unit = unit[full[0]:full[-1] + 1] if full else []
        code = [r for r in unit if not _REMARK.match(r[1])]
        if len(code) > LONG and (inner := [r for r in unit if _depth(r[1]) > _depth(code[0][1]) or not r[1].strip()]) and len(inner) < len(unit):
            out += _pieces(inner)
        elif code:
            out.append(unit)
    return out


def _no_prose(rows: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """Text between triple quotes counts as a remark."""
    out, inside = [], False
    for n, text in rows:
        marks = len(re.findall(r'"""|\'\'\'', text))
        out.append((n, "" if inside or (marks and re.match(r'\s*[a-zA-Z]{0,2}("""|\'\'\')', text)) else text))
        inside ^= marks % 2 == 1
    return out


def places(ws, base: str, head: str, project: Project) -> list[dict]:
    """The changed places in the code. Each: "file", "line" and "text" to show, and "start", "count", "old" to take it out:
    `count` lines from line `start` on become `old` again."""
    out = []
    for c in ws.changes(base, head):
        if c.kind not in "AM" or c.lines <= 0 or not is_code(c.path, project):
            continue
        lines = (ws.show(head, c.path) or "").split("\n")
        if any("\ufffd" in x for x in lines):         # not text that can be written back unharmed
            continue
        diff = ws.git("diff", "-U0", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", base, head, "--", c.path)

        def add(start, count, old, rows):
            seen = next(((n, t) for n, t in rows if not _REMARK.match(t)), None) or next(((start, t) for t in old if not _REMARK.match(t)), None)
            if seen:
                out.append({"file": c.path, "line": seen[0], "text": seen[1].strip()[:160], "start": start, "count": count, "old": old})
        for hunk in re.split(r"(?m)^(?=@@ -\d)", diff)[1:]:
            new, size = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", hunk).groups()
            start, count = int(new), int(size or 1)
            old = [x[1:] for x in hunk.split("\n")[1:] if x.startswith("-")]
            rows = _no_prose([(n, lines[n - 1]) for n in range(start, start + count)])
            parts = _pieces(rows)
            if any(x.strip() for x in old):
                add(start if count else start + 1, count, old, rows)
            if len(parts) > 1 or not any(x.strip() for x in old):
                for part in parts:
                    add(part[0][0], len(part), [], part)
    return out


def _spread(found: list, most: int) -> list:
    """Not only the first ones, if there are too many."""
    return found if len(found) <= most else [found[i * len(found) // most] for i in range(most)]


def fails_without(project: Project, ws, base: str, head: str, step, should_stop) -> bool:
    """Do the tests of `head` fail on the old code?"""
    code = [c.path for c in ws.changes(base, head) if is_code(c.path, project)]
    return not verify.outcome(verify.run(project, ws, ws.with_old(head, base, code), step, should_stop), stage="without")


def unnoticed(project: Project, ws, base: str, head: str, step, should_stop) -> dict:
    """Take out one place at a time. {"tried", "left" (not tried), "places" (nobody noticed)}"""
    found = places(ws, base, head, project)
    tried, out, end = 0, [], time.monotonic() + project.limits.verify_minutes * 60
    for n, place in enumerate(_spread(found, project.tdd.places), 1):
        if time.monotonic() > end:
            break
        tree = ws.without(head, place["file"], place["start"], place["count"], place["old"])
        own = step / f"{n:02d}"
        own.mkdir()
        tried += 1
        if verify.outcome(verify.run(project, ws, tree, own, should_stop), stage="mutation"):
            out.append({k: place[k] for k in ("file", "line", "text")})
    return {"tried": tried, "left": len(found) - tried, "places": out}
