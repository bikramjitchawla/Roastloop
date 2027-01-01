"""Run the project's own checks on a clean export of one exact commit.

The code under test was written by an agent, so by default it runs in a container with no network, no
credentials and only the export mounted. Nothing the agents say about tests is used anywhere.
"""
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from . import process
from .config import ConfigError, Project

TAIL = 150      # log lines handed to the agents


class Inconclusive(Exception):
    """A test command did not produce a trustworthy pass or failure."""


def outcome(result: dict, *, stage: str) -> bool:
    """Only a candidate or an individual mutation can fail by hanging.

    A baseline or red check needs a conclusive result before proceeding.
    A timeout can itself cause a negative exit code, so check it first.
    """
    for check in result["checks"]:
        if check["timed_out"]:
            if stage in ("verify", "mutation"):
                return False
            raise Inconclusive("verification timed out")
        if check["exit"] < 0 or check["exit"] in (125, 126, 127, 137, 143):
            raise Inconclusive(f"verification command could not finish (exit {check['exit']})")
    return result["ok"]


def engine(project: Project) -> str:
    name = project.verify.engine or next((e for e in ("podman", "docker") if shutil.which(e)), "")
    if not name or not shutil.which(name):
        raise ConfigError("tests need podman or docker (or set verify.isolation = \"none\" to run them unprotected)")
    return name


def container_command(project: Project, export: Path, name: str, eng: str, cmd: list[str]) -> list[str]:
    user = ["--userns=keep-id"] if Path(eng).name == "podman" else [f"--user={os.getuid()}:{os.getgid()}"]
    return [eng, "run", "--rm", f"--name={name}", "--network=none", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--pids-limit=512", f"--memory={project.verify.memory}",
            "--read-only", "--tmpfs=/tmp:rw,size=512m", *user, "--env=HOME=/tmp", "--env=PYTHONDONTWRITEBYTECODE=1",
            f"--volume={export}:/work:rw", "--workdir=/work", "--entrypoint=", project.verify.image, *cmd]


def run(project: Project, workspace, commit: str, step: Path, should_stop) -> dict:
    """{"ok": bool, "commit": ..., "checks": [...], "log": text for the agents}; full output stays in `step`."""
    export = step / "export"
    workspace.export(commit, export)
    checks, log = [], []
    try:
        for i, cmd in enumerate(project.verify.commands, 1):
            on_kill = lambda: None
            if project.verify.isolation == "container":
                eng, name = engine(project), f"roastloop-{uuid.uuid4().hex[:12]}"
                full, env = container_command(project, export, name, eng, cmd), process.clean_env(("XDG_RUNTIME_DIR", "DOCKER_HOST"))
                on_kill = lambda: process.run([eng, "kill", name], step, env, 1, step / f"kill-{i}")
                r = process.run(full, step, env, project.limits.verify_minutes, step / f"check-{i}", "", should_stop, on_kill)
            else:
                with tempfile.TemporaryDirectory(prefix="roastloop-") as tmp:
                    env = {**process.clean_env(), "HOME": tmp, "TMPDIR": tmp, "PYTHONDONTWRITEBYTECODE": "1"}
                    r = process.run(cmd, export, env, project.limits.verify_minutes, step / f"check-{i}", "", should_stop)
            checks.append({"command": " ".join(cmd), "exit": r.code, "seconds": r.seconds, "timed_out": r.timed_out})
            text = (r.out + r.err).splitlines()
            log += [f"$ {' '.join(cmd)}", *text[-TAIL:], f"[exit {r.code}{', timed out' if r.timed_out else ''}]"]
            if r.code or r.timed_out:
                break
    finally:
        shutil.rmtree(export, ignore_errors=True)
    ok = len(checks) == len(project.verify.commands) and all(c["exit"] == 0 and not c["timed_out"] for c in checks)
    return {"ok": ok, "commit": commit, "checks": checks, "log": "\n".join(log)}
