"""Register a local checkout using the CLI template, with no command execution from chat."""
import re
import shlex
from pathlib import Path
from types import SimpleNamespace

from . import cli, gitops
from .store import RunError


def register(data):
    name, repo, base, test = (data.get(k) for k in ("project", "repo", "base", "test"))
    if not all(isinstance(s, str) and s.strip() and len(s) <= 1024 and s.isprintable() for s in (name, repo, base, test)):
        raise RunError("fill in the project, absolute repository path, branch and test command")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
        raise RunError("use up to 64 lowercase letters, digits, - or _ for the project name")
    if base.startswith("-") or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._/-]*", base):
        raise RunError("enter a local branch name")
    root = Path(repo).expanduser()
    if not root.is_absolute() or not root.is_dir():
        raise RunError("select an existing absolute repository path")
    root = root.resolve()
    top = gitops._git(["-C", str(root), "rev-parse", "--show-toplevel"]).strip()
    if Path(top).resolve() != root or gitops.resolve(str(root), base)[0] != "refs/heads/" + base:
        raise RunError("use the root of a Git checkout and an existing local branch")
    if not shlex.split(test)[0].strip():
        raise RunError("enter a test command")
    cli.cmd_init(SimpleNamespace(name=name, repo=str(root), base=base, test=test))
