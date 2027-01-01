"""After your approval: push the approved commit, bring your checkout up to date, deploy.

This is plain code that you switch on per project. The agents have no part in it: they have no shell, no network
and no credentials, before or after the approval. Only one thing can be shipped, the exact commit you approved:

- It is pushed as it is. If the branch on the server has moved, nothing is merged by guesswork: the result would be
  a commit that nobody tested, reviewed or approved.
- It is deployed from a fresh copy of that commit, never from your working folder with whatever is lying there.
- Not in the hours you set aside, and not if something newer has reached the branch meanwhile.
"""
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import gitops, process
from .config import ConfigError, Project
from .gitops import GitError
from .store import Run, RunError

# What git needs to reach your server as you. Nothing of it is ever given to an agent.
YOURS = ("SSH_AUTH_SOCK", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS", "GIT_CONFIG_GLOBAL", "GIT_SSH_COMMAND", "GH_TOKEN", "GITHUB_TOKEN")
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _git(args: list[str], minutes: float = 3) -> str:
    env = {**process.clean_env(YOURS), "GIT_TERMINAL_PROMPT": "0"}
    try:
        p = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "protocol.ext.allow=never", *args], env=env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=minutes * 60)
    except subprocess.TimeoutExpired:
        raise GitError(f"git {args[-1]}: no answer within {minutes:g} minutes") from None
    if p.returncode:
        raise GitError(p.stderr.strip()[-500:] or f"git ended with {p.returncode}")
    return p.stdout


def _checkout(project: Project) -> list[str]:
    return ["-c", f"safe.directory={project.repo}", "-C", project.repo]


def branch(project: Project) -> str:
    full, _ = gitops.resolve(project.repo, project.base)
    if not full.startswith("refs/heads/"):
        raise ConfigError(f"ship.push needs `base` to be a local branch, not {project.base}")
    return full


def remote_tip(project: Project, ref: str) -> str:
    said = _git([*_checkout(project), "ls-remote", project.ship.remote, ref]).split()
    if not said:
        raise GitError(f"{project.ship.remote} has no {ref.removeprefix('refs/heads/')}")
    return said[0]


def _has(project: Project, old: str, new: str) -> bool:
    """Is `old` part of `new`, as far as your checkout knows?"""
    try:
        gitops._git([*_checkout(project), "merge-base", "--is-ancestor", old, new])
        return True
    except GitError:
        return False


def catch_up(project: Project, commit: str) -> str:
    """Move your local branch forward to `commit`. Only a plain step forward, and never over unsaved work."""
    ref = branch(project)
    name = ref.removeprefix("refs/heads/")
    here = gitops._git([*_checkout(project), "rev-parse", "--symbolic-full-name", "HEAD"]).strip()
    if here == ref:
        if gitops._git([*_checkout(project), "status", "--porcelain", "--untracked-files=no"]).strip():
            return f"your checkout has unsaved changes, so {name} was not updated there: run `git pull` when they are committed"
        _git([*_checkout(project), "fetch", "-q", project.ship.remote, ref])
        _git([*_checkout(project), "merge", "-q", "--ff-only", commit])
    else:
        _git([*_checkout(project), "fetch", "-q", project.ship.remote, f"{ref}:{ref}"])
    return ""


def before_start(project: Project) -> str:
    """Start from what is on the server, or the approved commit could not be pushed at the end."""
    if not project.ship.push:
        return ""
    ref = branch(project)
    name, theirs = ref.removeprefix("refs/heads/"), remote_tip(project, ref)
    _, mine = gitops.resolve(project.repo, ref)
    if mine == theirs:
        return ""
    if _has(project, theirs, mine):
        raise RunError(f"your {name} has commits that are not on {project.ship.remote}. Push them first: they would go out with this change without a review")
    if note := catch_up(project, theirs):
        raise RunError(f"{name} is behind {project.ship.remote}, and {note}")
    return f"{name} was behind {project.ship.remote}: pulled up to {theirs[:8]}"


def quiet_until(project: Project, now: datetime | None = None) -> datetime | None:
    """The end of the quiet hours we are in, or None."""
    now = now or datetime.now(ZoneInfo(project.ship.timezone) if project.ship.timezone else None).astimezone()
    if project.ship.timezone:
        now = now.astimezone(ZoneInfo(project.ship.timezone))
    ends = [now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=stop)
            for days, start, stop in map(parse_quiet, project.ship.quiet)
            if now.weekday() in days and start <= now.hour * 60 + now.minute < stop]
    return max(ends, default=None)


def parse_quiet(text: str) -> tuple[set[int], int, int]:
    """"Mon-Fri 08:30-16:45" as days and minutes of the day."""
    m = re.fullmatch(r"(\w{3})(?:-(\w{3}))? ([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-4]):([0-5]\d)", str(text))
    names = [d.lower() for d in (m[1], m[2] or m[1])] if m else []
    if not m or not set(names) <= set(DAYS):
        raise ConfigError(f'ship.quiet: write it like "Mon-Fri 08:30-16:45", not {text!r}')
    first, last = map(DAYS.index, names)
    start, stop = int(m[3]) * 60 + int(m[4]), int(m[5]) * 60 + int(m[6])
    if stop <= start or stop > 1440:
        raise ConfigError(f"ship.quiet: {text!r} must end later on the same day")
    return {(first + i) % 7 for i in range((last - first) % 7 + 1)}, start, stop


def plan(project: Project) -> list[str]:
    """What your approval will set off, for the screen where you give it."""
    s = project.ship
    out = [f"push it to {project.base} on {s.remote}, and update your checkout"] if s.push else []
    if s.deploy:
        out.append(f"deploy it with `{s.deploy[0]}`" + (f", not during {' or '.join(s.quiet)}" if s.quiet else ""))
    return out


def held_back(run: Run) -> bool:
    """Your rules approved this, and they do not let such a change be deployed without you."""
    p, approval = run.state["project"], run.state.get("approval") or {}
    return approval.get("by") == "rules" and bool(p["ship"]["deploy"]) and not p["auto"]["deploy"]


def ship(run: Run, say=print, sleep=None, deploy: bool | None = None, *, on_wait=None) -> None:
    """Do what is still to be done. Safe to call again: finished parts are not repeated.

    `deploy=True` is your own word for a deploy that the rules hold back."""
    with run.lock():
        run.reload()
        project, approval = Project.from_dict(run.state["project"]), run.state.get("approval")
        if run.state["status"] != "approved" or not approval or approval["commit"] != run.state["head"]:
            raise RunError("only an approved run can be shipped")
        if not project.ship.push:
            raise RunError("shipping is not switched on for this run: set [ship] in the project file, for the next run")
        if problems := run.audit():
            raise RunError("not shipped: " + "; ".join(problems))
        done = run.state.setdefault("ship", {"pushed": "", "deployed": "", "problem": ""})
        done["problem"] = ""
        try:
            _push(run, project, approval["commit"], done, say)
            if project.ship.deploy and held_back(run) and not deploy:
                say(f"- Not deployed: your rules allow only the push. To deploy it: roastloop ship {run.state['id']}")
            elif project.ship.deploy:
                _deploy(run, project, approval["commit"], done, say, sleep, on_wait)
        except (GitError, RunError) as e:
            done["problem"] = str(e)
            run.save()
            run.event("ship_stopped", reason=str(e))
            raise RunError(f"{e}\n- What is done stays done. Continue with: roastloop ship {run.state['id']}") from None


def land(run: Run) -> str:
    """Move the local branch that the run started from forward to the approved commit. Returns the branch's name.

    Nothing is merged by guesswork and nothing is pushed: either the branch is where the run left it, or this refuses."""
    with run.lock():
        run.reload()
        project, approval = Project.from_dict(run.state["project"]), run.state.get("approval")
        if run.state["status"] != "approved" or not approval or approval["commit"] != run.state["head"]:
            raise RunError("only an approved run can be brought into your branch")
        if problems := run.audit():
            raise RunError("not brought in: " + "; ".join(problems))
        commit, (ref, tip) = approval["commit"], gitops.resolve(project.repo, project.base)
        name = ref.removeprefix("refs/heads/")
        if not ref.startswith("refs/heads/"):
            raise RunError(f"{project.base} is not a local branch. Make one from it with `git switch`, and give that to `--base` next time")
        if tip != commit:
            if tip != run.state["base"]:
                raise RunError(f"{name} has moved since this run started (it is at {tip[:8]}, not {run.state['base'][:8]}). The mix of both was never tested or approved: start a new run")
            if gitops._git([*_checkout(project), "status", "--porcelain", "--untracked-files=no"]).strip():
                raise RunError(f"your checkout {project.repo} has uncommitted changes: commit or stash them first")
            _git([*_checkout(project), "fetch", "-q", "--no-tags", "--no-write-fetch-head", str(run.folder / "repo.git"), f"refs/heads/{run.state['branch']}"])
            if gitops._git([*_checkout(project), "rev-parse", f"{commit}^{{tree}}"]).strip() != approval["tree"]:
                raise RunError("the approved commit does not hold what was approved")
            if gitops._git([*_checkout(project), "rev-parse", "--symbolic-full-name", "HEAD"]).strip() == ref:
                _git([*_checkout(project), "merge", "-q", "--ff-only", commit])
            else:
                _git([*_checkout(project), "branch", "-q", "-f", "--no-track", name, commit])     # git refuses if another worktree uses it
            if gitops.resolve(project.repo, ref)[1] != commit:
                raise RunError(f"{name} is not at {commit[:8]}: look at your checkout")
        if (run.state.get("landed") or {}).get("commit") != commit:
            run.state["landed"] = {"commit": commit, "branch": name}
            run.save()
            run.event("landed", commit=commit, branch=name)
        return name


def _push(run: Run, project: Project, commit: str, done: dict, say) -> None:
    if done["pushed"] == commit:
        return
    ref, own = branch(project), f"--git-dir={run.folder / 'repo.git'}"
    name, url = ref.removeprefix("refs/heads/"), _git([*_checkout(project), "remote", "get-url", "--push", project.ship.remote]).strip()
    theirs = remote_tip(project, ref)
    if theirs not in (run.state["base"], commit):
        raise RunError(f"{name} on {project.ship.remote} has moved since this run started ({theirs[:8]}). The mix of both was never tested or approved: start a new run")
    if theirs != commit:
        if run.stop_requested():
            raise RunError("stopped before the push")
        say(f"- Pushing {commit[:8]} to {name}")
        _git([own, "push", "-q", url, f"{commit}:{ref}"])       # without force: git itself refuses anything but a step forward
    if remote_tip(project, ref) != commit:
        raise RunError(f"{project.ship.remote} does not show {commit[:8]} on {name}")
    done["pushed"] = commit
    run.save()
    run.event("pushed", commit=commit, branch=name)
    try:
        note = catch_up(project, commit)
    except GitError as e:
        note = f"your checkout was not updated: {e}"
    say(f"- Pushed.{' But ' + note if note else ' Your checkout is up to date.'}")


def _deploy(run: Run, project: Project, commit: str, done: dict, say, sleep, on_wait) -> None:
    if done["deployed"] == commit:
        return
    if until := quiet_until(project):
        say(f"- The deploy waits for the quiet hours to end at {until:%H:%M}. Leave this open, or press Ctrl+C and run `roastloop ship {run.state['id']}` later")
        run.event("deploy_waits", until=until.isoformat())
        if sleep is None:
            sleep = run.interrupt.wait if run.interrupt is not None else time.sleep
        while until := quiet_until(project):
            if on_wait:
                on_wait(until)
            if run.stop_requested():
                raise RunError("stopped before the deploy")
            sleep(15)
        if on_wait:
            on_wait(None)
    if run.stop_requested():
        raise RunError("stopped before the deploy: a STOP file is in place")
    if (tip := remote_tip(project, branch(project))) != commit:
        raise RunError(f"something newer ({tip[:8]}) is on {project.base}, so {commit[:8]} was not deployed")
    step = run.new_step("deploy")
    fresh = step / "checkout"
    try:
        gitops._git(["clone", "-q", "--no-hardlinks", "--no-checkout", str(run.folder / "repo.git"), str(fresh)])
        gitops._git(["-C", str(fresh), "checkout", "-q", "--detach", commit])
        if run.stop_requested():
            raise RunError("stopped before the deploy")
        say(f"- Deploying {commit[:8]}")
        r = process.run([os.path.expanduser(x) for x in project.ship.deploy], fresh, process.clean_env(YOURS), project.ship.deploy_minutes, step / "deploy")
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    run.event("deployed", commit=commit, ok=not r.code and not r.timed_out, exit=r.code, seconds=r.seconds)
    if r.code or r.timed_out:
        why = f"no end within {project.ship.deploy_minutes:g} minutes" if r.timed_out else " ".join((r.err or r.out).split())[-300:] or f"exit code {r.code}"
        raise RunError(f"the deploy failed, and the server may be half updated: {why}. The full log is {step / 'deploy.out'}")
    done["deployed"] = commit
    run.save()
    say(f"- Deployed.{' ' + r.out.strip().splitlines()[-1].strip() if r.out.strip() else ''}")
