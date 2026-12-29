"""How Claude Code and Codex are started. Neither can run a program that changes anything.

Claude  has no shell at all: it reads, searches and, in the build step only, edits files in the workspace.
Codex   runs in its read-only sandbox, without web search.
Neither can read the private folders in `private.py`, or your own checkout.
Both start without your MCP servers, hooks, skills or personal settings (so no broker or cloud tools), without
saved sessions, and with a cleaned environment. All they know is what is in the prompt and the workspace.
"""
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import private, process
from .config import Project

CLAUDE_ENV = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR")
CODEX_ENV = ("CODEX_HOME", "CODEX_API_KEY", "OPENAI_API_KEY")


@dataclass
class Answer:
    value: object = None            # the structured answer, not yet checked against the schema
    error: str = ""                 # why there is none
    usd: float = 0.0
    tokens: int = 0
    seconds: float = 0.0
    denied: list = field(default_factory=list)


def claude_command(project: Project, schema: dict, edit: bool, model: str, usd: float) -> list[str]:
    return [*project.claude.command, "-p", "--output-format", "json", "--json-schema", json.dumps(schema),
            "--model", model, *(["--effort", project.claude.effort] if project.claude.effort else []),
            "--tools", "Read,Grep,Glob,Edit,Write" if edit else "Read,Grep,Glob",
            "--permission-mode", "acceptEdits" if edit else "dontAsk", "--permission-prompts", "none",
            "--disallowedTools", *private.claude_rules(private.paths(project)),
            "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence",
            "--max-budget-usd", f"{usd:.2f}"]


def codex_command(project: Project, schema_file: Path, answer_file: Path, workspace: Path) -> list[str]:
    model = ["--model", project.codex.model] if project.codex.model else []
    if project.codex.effort:
        model += ["-c", f"model_reasoning_effort={json.dumps(project.codex.effort)}"]
    # No `--sandbox read-only` here: it would switch the private folders off. The settings below are that same
    # sandbox plus those folders, and `private.check` proves both before any agent starts.
    return [*project.codex.command, "exec", *private.codex_settings(private.paths(project)),
            "-c", 'approval_policy="never"', "-c", 'web_search="disabled"', "--ephemeral", "--ignore-user-config",
            # The workspace's AGENTS.md may have been edited by Claude in this run. The copy from the base commit is
            # in the prompt already; Codex must not also read the edited one.
            "--ignore-rules", "-c", "project_doc_max_bytes=0", "--skip-git-repo-check", "--color", "never", "--json", *model,
            "-C", str(workspace), "--output-schema", str(schema_file), "-o", str(answer_file), "-"]


def ask_claude(project: Project, prompt: str, schema: dict, workspace: Path, log: Path, edit: bool, model: str,
               usd: float, should_stop) -> Answer:
    r = process.run(claude_command(project, schema, edit, model, usd), workspace, process.clean_env(CLAUDE_ENV),
                    project.limits.call_minutes, log, prompt, should_stop)
    a = Answer(seconds=r.seconds)
    try:
        data = json.loads(r.out)
        if isinstance(data, list):
            data = [x for x in data if x.get("type") == "result"][-1]
        a.usd = float(data.get("total_cost_usd") or 0)
        a.denied = data.get("permission_denials") or []
    except (ValueError, IndexError, AttributeError, TypeError):
        data = {}
    if r.timed_out:
        a.error = f"no answer within {project.limits.call_minutes} minutes"
    elif r.code or not isinstance(data, dict) or data.get("is_error") or not data:
        a.error = _short(data.get("result") or r.err or r.out or f"exit code {r.code}")
    elif "structured_output" not in data:
        a.error = "answered without the requested format"
    else:
        a.value = data["structured_output"]
    return a


def ask_codex(project: Project, prompt: str, schema: dict, workspace: Path, log: Path, should_stop) -> Answer:
    schema_file, answer_file = log.with_name(log.name + ".schema.json"), log.with_name(log.name + ".last.json")
    schema_file.write_text(json.dumps(schema), encoding="utf-8")
    r = process.run(codex_command(project, schema_file, answer_file, workspace), workspace,
                    process.clean_env(CODEX_ENV), project.limits.call_minutes, log, prompt, should_stop)
    a = Answer(seconds=r.seconds)
    said = ""
    for line in r.out.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        if e.get("type") == "turn.completed":
            u = e.get("usage") or {}
            a.tokens += int(u.get("input_tokens") or 0) + int(u.get("output_tokens") or 0)
        elif e.get("type") in ("error", "turn.failed"):
            detail = e.get("message") or (e.get("error") or {})
            said = detail.get("message", "") if isinstance(detail, dict) else str(detail)
    if r.timed_out:
        a.error = f"no answer within {project.limits.call_minutes} minutes"
    elif r.code:
        a.error = _short(said or r.err or f"exit code {r.code}")
    else:
        try:
            a.value = json.loads(answer_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            a.error = "answered without the requested format"
    return a


def _short(text) -> str:
    return " ".join(str(text).split())[-400:]
