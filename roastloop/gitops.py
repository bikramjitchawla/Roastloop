"""The private copy an agent works in.

`repo.git` is a separate clone that no agent is told about; `workspace/` is a plain folder without any `.git`.
Your own checkout is only ever read. Git runs with hooks, fsmonitor and your global settings switched off, so
nothing an agent writes into the workspace can make git run a program.
"""
import os
import shutil
import subprocess
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from .config import ALWAYS_FORBIDDEN, ALWAYS_PROTECTED, Project

OFF = ["-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "commit.gpgsign=false",
       "-c", "core.autocrlf=false", "-c", "core.quotePath=false", "-c", "protocol.ext.allow=never"]


class GitError(Exception):
    pass


def _env(**extra) -> dict:
    keep = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL")}
    return {**keep, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", **extra}


def _git(args: list[str], env: dict | None = None) -> str:
    p = subprocess.run(["git", *OFF, *args], capture_output=True, env=env or _env())
    if p.returncode:
        raise GitError(f"git {args[0] if args else ''}: {p.stderr.decode(errors='replace').strip()[-600:]}")
    return p.stdout.decode(errors="replace")


def resolve(repo: str, ref: str) -> tuple[str, str]:
    """(full ref name, commit) of `ref` in your checkout."""
    if ref.startswith("-"):
        raise GitError(f"not a branch name: {ref}")
    safe = ["-c", f"safe.directory={repo}", "-C", repo]
    commit = _git([*safe, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"]).split()[-1]
    full = _git([*safe, "rev-parse", "--symbolic-full-name", ref]).strip()
    if not full.startswith("refs/"):
        raise GitError(f"base must be a branch, not {ref!r}")
    return full, commit


def owner(repo: str) -> dict:
    """The name and address you commit with, from your own git settings. Reading a setting runs nothing."""
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "XDG_CONFIG_HOME", "GIT_CONFIG_GLOBAL")}
    said = {}
    for key in ("name", "email"):
        p = subprocess.run(["git", "-c", f"safe.directory={repo}", "-C", repo, "config", "--get", f"user.{key}"],
                           capture_output=True, text=True, env=env)
        said[key] = p.stdout.strip() if p.returncode == 0 else ""
    return said if all(said.values()) else {"name": "roastloop", "email": "roastloop@localhost"}


def matches(path: str, patterns) -> bool:
    return any(fnmatchcase(path.lower(), p.lower()) for p in patterns)


@dataclass
class Change:
    path: str
    kind: str       # A added, M modified, D deleted, T type changed
    mode: str       # mode after the change
    lines: int      # added + removed; -1 for a binary file


class Workspace:
    def __init__(self, run_folder: Path, branch: str):
        self.git_dir = Path(run_folder) / "repo.git"
        self.tree = Path(run_folder) / "workspace"
        self.branch = branch

    def git(self, *args: str, env: dict | None = None) -> str:
        return _git([f"--git-dir={self.git_dir}", f"--work-tree={self.tree}", *args], env)

    @classmethod
    def create(cls, run_folder: Path, branch: str, repo: str, base_ref: str, commit: str) -> "Workspace":
        ws = cls(run_folder, branch)
        ws.tree.mkdir()
        _git(["init", "-q", "--bare", str(ws.git_dir)])
        ws.git("config", "core.bare", "false")
        ws.git("-c", f"safe.directory={repo}", "fetch", "-q", "--no-tags", "--update-shallow", repo,
               f"+{base_ref}:refs/roastloop/base")
        if ws.git("rev-parse", "refs/roastloop/base").strip() != commit:
            raise GitError("the base branch moved while the run was starting; start again")
        ws.git("update-ref", f"refs/heads/{branch}", commit)
        ws.git("symbolic-ref", "HEAD", f"refs/heads/{branch}")
        ws.reset(commit)
        return ws

    def head(self) -> str:
        return self.git("rev-parse", f"refs/heads/{self.branch}").strip()

    def reset(self, commit: str) -> None:
        """Back to exactly this commit; anything half-written, ignored or nested is removed."""
        for item in self.tree.iterdir():
            shutil.rmtree(item) if item.is_dir() and not item.is_symlink() else item.unlink()
        self.git("reset", "-q", "--hard", commit)

    def nested_git(self) -> list[str]:
        found = []
        for folder, dirs, files in os.walk(self.tree):
            found += [str((Path(folder) / n).relative_to(self.tree)) for n in [*dirs, *files] if n.lower() == ".git"]
            dirs[:] = [d for d in dirs if d.lower() != ".git"]
        return found

    def stage(self) -> list[Change]:
        self.git("add", "-A", "--", ".")
        return self._changes("--cached", "HEAD")

    def differs(self, base: str) -> bool:
        """Is anything staged that is not in `base` already?"""
        return bool(self._changes("--cached", base))

    def changes(self, base: str, head: str) -> list[Change]:
        return self._changes(base, head)

    def _changes(self, *what: str) -> list[Change]:
        raw = self.git("diff", "--raw", "-z", "--no-renames", "--abbrev=40", *what).split("\0")
        counts = {}
        for row in self.git("diff", "--numstat", "-z", "--no-renames", *what).split("\0"):
            if row:
                added, removed, path = row.split("\t", 2)
                counts[path] = -1 if added == "-" else int(added) + int(removed)
        out = []
        for meta, path in zip(raw[0::2], raw[1::2]):
            _, mode, _, _, kind = meta.lstrip(":").split()
            out.append(Change(path, kind[0], mode, counts.get(path, 0)))
        return out

    def commit_on(self, base: str, message: str, author: dict, keep: str) -> str:
        """What is staged, as one single commit on top of `base`. Earlier rounds stay in the run's own repository, under
        refs/roastloop/rounds/."""
        who = _env(GIT_AUTHOR_NAME=author["name"], GIT_AUTHOR_EMAIL=author["email"],
                   GIT_COMMITTER_NAME=author["name"], GIT_COMMITTER_EMAIL=author["email"])
        commit = self.git("commit-tree", self.git("write-tree").strip(), "-p", base, "-m", message, env=who).strip()
        self.git("update-ref", f"refs/roastloop/rounds/{keep}", commit)
        self.git("update-ref", f"refs/heads/{self.branch}", commit)
        return commit

    def diff(self, base: str, head: str) -> str:
        return self.git("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", base, head)

    def added_lines(self) -> str:
        """For the secret scan. `--text`, so that a .gitattributes in the change cannot hide a file from it."""
        return self.git("diff", "--cached", "--text", "-U0", "--no-color", "--no-ext-diff", "--no-textconv",
                        "--no-renames", "--src-prefix=a/", "--dst-prefix=b/", "HEAD")

    def show(self, commit: str, path: str) -> str | None:
        try:
            return self.git("show", f"{commit}:{path}")
        except GitError:
            return None

    def _tree(self, start: str, change) -> str:
        """The id of a changed copy of `start`. Neither the branch nor the workspace is touched."""
        index = self.git_dir / "variant-index"
        env = _env(GIT_INDEX_FILE=str(index))
        try:
            self.git("read-tree", start, env=env)
            change(env)
            return self.git("write-tree", env=env).strip()
        finally:
            index.unlink(missing_ok=True)

    def with_old(self, head: str, base: str, paths: list[str]) -> str:
        """`head`, with these files as they were in `base`."""
        def change(env):
            for path in paths:
                old = self.git("ls-tree", "-z", base, "--", path).split("\0")[0]
                if old:
                    mode, _, blob = old.split("\t")[0].split()
                    self.git("update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}", env=env)
                else:
                    self.git("update-index", "--force-remove", "--", path, env=env)
        return self._tree(head, change)

    def without(self, head: str, path: str, start: int, count: int, old: list[str]) -> str:
        """`head`, where `count` lines of this file from line `start` on are the `old` ones again."""
        lines = (self.show(head, path) or "").split("\n")
        lines[start - 1:start - 1 + count] = old
        file = self.git_dir / "piece"
        with open(file, "w", encoding="utf-8", newline="") as f:
            f.write("\n".join(lines))
        blob = self.git("hash-object", "-w", "--no-filters", str(file)).strip()
        file.unlink()
        mode = self.git("ls-tree", "-z", head, "--", path).split()[0]
        return self._tree(head, lambda env: self.git("update-index", "--add", "--cacheinfo", f"{mode},{blob},{path}", env=env))

    def export(self, commit: str, dest: Path) -> None:
        """Exactly what is in `commit`, with no .git: what the tests run on."""
        dest.mkdir(parents=True)
        index = self.git_dir / "export-index"
        env = _env(GIT_INDEX_FILE=str(index))
        try:
            self.git("read-tree", commit, env=env)
            self.git("checkout-index", "-a", "-f", f"--prefix={dest}/", env=env)
        finally:
            index.unlink(missing_ok=True)


def forbidden(changes: list[Change], project: Project) -> list[str]:
    rules = (*ALWAYS_FORBIDDEN, *project.forbidden)
    out = [f"{c.path}: not allowed in a change" for c in changes if matches(c.path, rules)]
    out += [f"{c.path}: links and nested repositories are not allowed" for c in changes if c.mode in ("120000", "160000")]
    return out


def is_protected(path: str, project: Project) -> bool:
    # What you run on your computer to deploy, with your keys, is never just another file.
    own = [x.removeprefix("./") for x in project.ship.deploy if not x.startswith(("/", "~", "-"))]
    return matches(path, (*ALWAYS_PROTECTED, *project.protected, *own))


def protected(changes: list[Change], project: Project) -> list[str]:
    return sorted(c.path for c in changes if is_protected(c.path, project) or c.lines < 0)


def touched_tests(changes: list[Change], project: Project) -> list[str]:
    """Tests that already existed and were edited or deleted: the easy way to make a failing test pass."""
    return sorted(c.path for c in changes if c.kind != "A" and matches(c.path, project.tests))
