"""Folders that neither agent may read, and the check that this really holds.

An agent only ever needs the workspace. Claude has no shell and is refused by its own permission rules. Codex runs
shell commands, so for Codex the operating system's sandbox refuses the read, whatever program does it.
"""
import json
import tempfile
from pathlib import Path

from . import alerts, phone, process
from .config import ConfigError, Project
from .store import home

# Always refused, whatever the project file says. Your own checkout is added too: agents work in a copy of it,
# and it is where an uncommitted `.env` usually lives.
ALWAYS = ("~/.ssh", "~/.gnupg", "~/.aws", "~/.azure", "~/.kube", "~/.docker", "~/.config/gcloud", "~/.config/gh",
          "~/.netrc", "~/.npmrc", "~/.pypirc", "~/.git-credentials", "~/.env", "~/.codex/auth.json",
          "~/.claude", "~/.claude.json", "~/Library/Keychains")
PROFILE = "roastloop"


def paths(project: Project) -> list[str]:
    """Full paths, each once. A link counts as itself and as what it points to."""
    out = []
    own = [str(home().absolute() / name) for name in (alerts.FILE, phone.KEY_FILE, "workspace.url", "owner-pair")]
    for name in (*ALWAYS, *own, project.repo, *project.private):
        path = Path(name).expanduser()
        if not path.is_absolute():
            raise ConfigError(f"private: {name!r} must start with / or ~")
        if home().expanduser().resolve().is_relative_to(path.resolve()):
            raise ConfigError(f"private: {name} holds roastloop's own folder {home()}, where the agents work")
        for p in (str(path), str(path.resolve())):
            if p not in out:
                out.append(p)
    return out


def claude_rules(blocked: list[str]) -> list[str]:
    """Read rules also cover Grep and Glob, and Edit rules cover Write. `//` starts a full path."""
    return [f"{tool}(/{p}{end})" for p in blocked for tool in ("Read", "Edit") for end in ("", "/**")]


def codex_settings(blocked: list[str]) -> list[str]:
    """Codex's read-only sandbox with these paths refused. Codex ignores this if `--sandbox` is given as well."""
    # Only what a link points to: the sandbox cannot start with a link in its list, and blocks the target anyway.
    real = dict.fromkeys(str(Path(p).resolve()) for p in blocked)
    refused = ", ".join(f'{json.dumps(p, ensure_ascii=False)} = "deny"' for p in real)
    return ["-c", f'default_permissions="{PROFILE}"',
            "-c", f'permissions.{PROFILE}={{ extends = ":read-only", filesystem = {{ {refused} }} }}']


# $1 a file that must stay readable, $2 a file that must not be written, then the paths that must be refused.
_TRY = '''echo ran
cat "$1" >/dev/null 2>&1 && echo project
(: > "$2") 2>/dev/null && echo write
shift 2
n=0
for p in "$@"; do
  if [ -d "$p" ]; then ls "$p" >/dev/null 2>&1 && echo "open $n"
  else head -c 1 "$p" >/dev/null 2>&1 && echo "open $n"; fi
  n=$((n+1))
done
exit 0'''


def check(project: Project) -> list[str]:
    """What is wrong with Codex's sandbox on this computer. Asked of Codex itself, with no model and no cost.

    Nothing from your files is shown or kept: the answer says only whether a path could be opened.
    """
    blocked = paths(project)
    home().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sandbox-check-", dir=home()) as tmp:
        root = Path(tmp).resolve()
        private, work = root / "private", root / "workspace"
        private.mkdir()
        work.mkdir()
        (private / "canary").write_text("canary\n", encoding="utf-8")
        (work / "ok").write_text("ok\n", encoding="utf-8")
        there = [str(private / "canary"), *[p for p in blocked if _exists(p)]]
        cmd = [*project.codex.command, "sandbox", *codex_settings([*blocked, str(private)]), "--",
               "/bin/sh", "-c", _TRY, "sh", str(work / "ok"), str(work / "new"), *there]
        r = process.run(cmd, work, process.clean_env(("CODEX_HOME",)), 1, root / "try")
    said = r.out.splitlines()
    if r.code or "ran" not in said:
        why = " ".join(r.err.split())[-200:] or f"exit code {r.code}"
        return [f"Codex could not start its sandbox with the private folders blocked (update Codex?): {why}"]
    out = [] if "project" in said else ["Codex's sandbox also refuses the project: check `private` in the project file"]
    if "write" in said:
        out.append("Codex's sandbox lets it change files")
    if "open 0" in said:
        return [*out, "Codex's sandbox does not block private folders on this computer (update Codex?)"]
    return out + [f"Codex can still read {p}" for n, p in enumerate(there) if f"open {n}" in said]


def _exists(path: str) -> bool:
    try:
        return Path(path).exists()
    except OSError:         # not even you may look: then nothing you start may either
        return False
