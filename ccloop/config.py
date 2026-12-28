"""Project settings: one TOML file per project. Unknown keys are errors, so a typo cannot drop a guardrail."""
import re
import tomllib
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

# Never allowed in a change, whatever the project file says. `*` also matches `/`; case is ignored.
ALWAYS_FORBIDDEN = (".env", "*/.env", "*.pem", "*.key", ".git", ".git/*", "*/.git", "*/.git/*",
                    ".claude/*", "*/.claude/*", ".codex/*", "*/.codex/*", ".mcp.json", "*/.mcp.json")
# Allowed, but always pointed out to you and confirmed separately.
ALWAYS_PROTECTED = ("agents.md", "*/agents.md", "claude.md", "*/claude.md", ".github/*")


EFFORTS = ("low", "medium", "high", "xhigh", "max")


class ConfigError(Exception):
    pass


@dataclass
class Limits:
    design_rounds: int = 2          # times Claude may revise the design after a review
    fix_rounds: int = 3             # times Claude may fix the code after a review or a failed test run
    agent_calls: int = 16           # all calls to both agents, retries included
    claude_usd_per_call: float = 3.0
    claude_usd_total: float = 12.0
    call_minutes: float = 20
    verify_minutes: float = 10
    diff_lines: int = 400           # added + removed lines before you are asked
    retries: int = 1                # extra tries when an agent crashes or answers in the wrong format


@dataclass
class Claude:
    command: list[str] = field(default_factory=lambda: ["claude"])
    design_model: str = "claude-opus-5-6"
    build_model: str = "claude-opus-5-6"
    effort: str = "medium"          # how hard it thinks; empty: Claude Code's own default


@dataclass
class Codex:
    command: list[str] = field(default_factory=lambda: ["codex"])
    model: str = "gpt-6.3-astra"    # empty: Codex's own default
    effort: str = "medium"          # empty: the model's own default


@dataclass
class Verify:
    commands: list[list[str]] = field(default_factory=list)
    isolation: str = "container"    # "container", or "none" to run the tests directly on this computer
    image: str = ""
    containerfile: str = ""         # relative to the project file; used by `ccloop image`
    image_files: list[str] = field(default_factory=list)   # the only repo files the image build can see
    engine: str = ""                # empty: podman if installed, else docker
    memory: str = "2g"


@dataclass
class Project:
    name: str
    repo: str
    base: str = "main"
    context: list[str] = field(default_factory=list)       # files beside the project file, given to both agents
    repo_context: list[str] = field(default_factory=lambda: ["AGENTS.md"])  # read from the base commit, if there
    protected: list[str] = field(default_factory=list)
    forbidden: list[str] = field(default_factory=list)
    tests: list[str] = field(default_factory=lambda: ["tests/*"])
    private: list[str] = field(default_factory=list)       # folders no agent may read; `private.py` adds the usual ones
    limits: Limits = field(default_factory=Limits)
    claude: Claude = field(default_factory=Claude)
    codex: Codex = field(default_factory=Codex)
    verify: Verify = field(default_factory=Verify)
    folder: str = ""                # where the project file lives

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        d = dict(d)
        for key, kind in (("limits", Limits), ("claude", Claude), ("codex", Codex), ("verify", Verify)):
            d[key] = _build(kind, d.get(key, {}), key)
        return _build(cls, d, "project")

    def check(self) -> None:
        if not self.verify.commands:
            raise ConfigError("verify.commands is empty: without a check that can fail, the loop has nothing to trust")
        if self.verify.isolation not in ("container", "none"):
            raise ConfigError('verify.isolation must be "container" or "none"')
        if self.verify.isolation == "container" and not self.verify.image:
            raise ConfigError("verify.image is needed when verify.isolation is \"container\"")
        for name in (self.claude.design_model, self.claude.build_model, self.claude.effort, self.codex.model, self.codex.effort):
            if not isinstance(name, str) or not re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._:/\[\]-]*)?", name):
                raise ConfigError(f"not a model or effort name: {name!r}")
        if not self.claude.design_model or not self.claude.build_model:
            raise ConfigError("claude.design_model and claude.build_model are needed")
        if self.claude.effort and self.claude.effort not in EFFORTS:
            raise ConfigError(f"claude.effort must be one of {', '.join(EFFORTS)}")
        for f in fields(self.limits):
            value = getattr(self.limits, f.name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ConfigError(f"limits.{f.name} must be a number, 0 or more")


def _build(kind, values: dict, where: str):
    known = {f.name for f in fields(kind)}
    unknown = sorted(set(values) - known)
    if unknown:
        raise ConfigError(f"unknown setting in [{where}]: {', '.join(unknown)}")
    try:
        return kind(**values)
    except TypeError as e:
        raise ConfigError(f"[{where}]: {e}") from None


def load(path: Path, repo: str | None = None) -> Project:
    path = Path(path).expanduser().resolve()
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"no project file at {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path.name}: {e}") from None
    if "folder" in raw:
        raise ConfigError("unknown setting in [project]: folder")
    if repo:
        raw["repo"] = repo
    project = Project.from_dict({**raw, "folder": str(path.parent)})
    project.repo = str(Path(project.repo).expanduser().resolve())
    project.check()
    return project
