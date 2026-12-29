"""Which model does which step, and how hard it thinks: show it, and change it in the project file."""
import json
import re
import subprocess
import tomllib
from pathlib import Path

from . import process
from .config import EFFORTS, ConfigError, Project, load
from .store import write_atomic

# Claude Code cannot list its models. Any other name it accepts can be typed.
CLAUDE = (("claude-opus-5-6", "Opus 5.6, always this version"), ("opus", "the newest Opus"), ("fable", "the newest Fable: stronger, uses more of your plan"),
          ("sonnet", "the newest Sonnet: faster and lighter"), ("haiku", "the newest Haiku: for very small changes"))
# What a person sets, and where it is kept.
KEYS = {"design": ("claude", "design_model"), "build": ("claude", "build_model"), "claude_effort": ("claude", "effort"),
        "review": ("codex", "model"), "codex_effort": ("codex", "effort")}


def codex_models(project: Project) -> list[dict]:
    """What the Codex on this computer offers. Empty when it cannot say (an older Codex)."""
    try:
        p = subprocess.run([*project.codex.command, "debug", "models"], capture_output=True, text=True, timeout=30,
                           env=process.clean_env(("CODEX_HOME",)))
        found = json.loads(p.stdout)["models"] if p.returncode == 0 else []
        return [{"name": m["slug"], "about": m.get("description") or "", "efforts": [e["effort"] for e in m.get("supported_reasoning_levels", [])]}
                for m in found if m.get("visibility") == "list"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return []


def problem(project: Project, known: list[dict]) -> str:
    """Why Codex will not take this project's review model, or ''."""
    c = project.codex
    if not known or not c.model:
        return ""
    match = next((m for m in known if m["name"] == c.model), None)
    if not match:
        return f"your Codex does not offer the model {c.model}: update Codex, or run `roastloop models {project.name}`"
    if c.effort and match["efforts"] and c.effort not in match["efforts"]:
        return f"{c.model} has no effort {c.effort!r}, only {', '.join(match['efforts'])}"
    return ""


def apply(project: Project, wanted: dict) -> Project:
    """For one run only: the project file stays as it is."""
    for what, value in wanted.items():
        section, key = KEYS[what]
        setattr(getattr(project, section), key, value)
    project.check()
    return project


def save(path: Path, wanted: dict) -> None:
    """Change only these values in the project file. Comments and everything else stay."""
    text = path.read_text(encoding="utf-8")
    expected = tomllib.loads(text)
    for what, value in wanted.items():
        section, key = KEYS[what]
        text = _set(text, section, key, value)
        expected.setdefault(section, {})[key] = value
    if tomllib.loads(text) != expected:
        raise ConfigError(f"{path} could not be changed safely: edit it by hand")
    Project.from_dict({**expected, "folder": str(path.parent)}).check()
    write_atomic(path, text)
    load(path)


def _set(text: str, section: str, key: str, value: str) -> str:
    lines = text.splitlines()
    new = f"{key} = {json.dumps(value)}"
    start = next((i for i, x in enumerate(lines) if re.match(rf"\s*\[{section}\]\s*(#.*)?$", x)), None)
    if start is None:
        return text.rstrip("\n") + f"\n\n[{section}]\n{new}\n"
    end = next((i for i in range(start + 1, len(lines)) if re.match(r"\s*\[", lines[i])), len(lines))
    for i in range(start + 1, end):
        if m := re.match(rf"\s*{key}\s*=\s*(\"[^\"]*\"|'[^']*')(\s*#.*)?\s*$", lines[i]):
            lines[i] = new + (m[2] or "")
            break
    else:
        lines.insert(start + 1, new)
    return "\n".join(lines) + "\n"


def describe(project: Project) -> list[str]:
    level = lambda e: f"{e} effort" if e else "its default effort"
    c, x = project.claude, project.codex
    return [f"Plan:   {c.design_model} (Claude, {level(c.effort)})", f"Build:  {c.build_model} (Claude, {level(c.effort)})",
            f"Review: {x.model or 'the default model'} (Codex, {level(x.effort)})"]


def ask(project: Project) -> dict:
    """The questions at the terminal. Enter keeps what is there."""
    known = codex_models(project)
    c, x = project.claude, project.codex
    wanted = {"design": _pick("Claude, for the plan", c.design_model, CLAUDE), "build": _pick("Claude, for building", c.build_model, CLAUDE),
              "claude_effort": _pick("How hard Claude thinks", c.effort, [(e, "") for e in EFFORTS])}
    wanted["review"] = _pick("Codex, for the reviews", x.model, [(m["name"], m["about"]) for m in known])
    efforts = next((m["efforts"] for m in known if m["name"] == wanted["review"]), None) or list(EFFORTS)
    wanted["codex_effort"] = _pick("How hard Codex thinks", x.effort if x.effort in efforts else "medium", [(e, "") for e in efforts])
    return wanted


def _pick(title: str, now: str, options) -> str:
    print(f"\n{title}")
    for i, (name, about) in enumerate(options, 1):
        print(f"  {i:>2}  {name}{'  (now)' if name == now else ''}{': ' + about if about else ''}")
    while True:
        said = input(f"  Number or name, Enter keeps {now or 'the default'}: ").strip()
        if not said:
            return now
        if said.isdigit():
            if 1 <= int(said) <= len(options):
                return options[int(said) - 1][0]
            print("  That number is not in the list.")
            continue
        return said
