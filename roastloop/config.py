"""Project settings: one TOML file per project. Unknown keys are errors, so a typo cannot drop a guardrail."""
import re
import tomllib
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from zoneinfo import ZoneInfo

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
    agent_calls: int = 18           # all calls to both agents, retries included
    claude_usd_per_call: float = 3.0
    claude_usd_total: float = 12.0
    call_minutes: float = 20
    verify_minutes: float = 10
    diff_lines: int = 0             # added + removed lines before you are asked; 0: never ask because of the size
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
    containerfile: str = ""         # relative to the project file; used by `roastloop image`
    image_files: list[str] = field(default_factory=list)   # the only repo files the image build can see
    engine: str = ""                # empty: podman if installed, else docker
    memory: str = "2g"


@dataclass
class Ship:
    """What happens by itself after your approval. Nothing, unless you switch it on."""
    push: bool = False              # push the approved commit to `base` on the remote, and update your checkout
    remote: str = "origin"
    deploy: list[str] = field(default_factory=list)        # run in a fresh copy of the approved commit, after the push
    quiet: list[str] = field(default_factory=list)         # no deploy in these hours: "Mon-Fri 08:30-16:45"
    timezone: str = ""              # for `quiet`; empty: this computer's
    deploy_minutes: float = 10


@dataclass
class Auto:
    """Which changes pass without you. None, unless you switch it on."""
    approve: bool = False
    files: list[str] = field(default_factory=list)         # only changes to these files (and tests that only gain lines)
    max_lines: int = 60
    deploy: bool = False            # may such a change also be deployed? Otherwise it is only pushed


@dataclass
class Tdd:
    """Tests first."""
    first: bool = True              # tests are written and seen to fail before the change, and must fail without it
    places: int = 12                # how many changed places are taken out again to see if a test notices; 0: none


@dataclass
class Suggest:
    """What `roastloop suggest` looks for."""
    avoid: list[str] = field(default_factory=list)         # in your own words: what you do not want suggested
    most: int = 5                   # ideas shown each time


@dataclass
class Work:
    """How much of the to-do list may be done in one day."""
    claude_usd_per_day: float = 10.0        # everything Claude does for this project counts, also what you start by hand
    runs_per_day: int = 5
    memory: bool = True            # recall relevant evidence from verified goals
    goal_repairs: int = 2           # follow-up tasks per reviewed workspace goal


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
    ship: Ship = field(default_factory=Ship)
    auto: Auto = field(default_factory=Auto)
    tdd: Tdd = field(default_factory=Tdd)
    suggest: Suggest = field(default_factory=Suggest)
    work: Work = field(default_factory=Work)
    folder: str = ""                # where the project file lives

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        d = dict(d)
        for key, kind in (("limits", Limits), ("claude", Claude), ("codex", Codex), ("verify", Verify), ("ship", Ship), ("auto", Auto),
                          ("suggest", Suggest), ("work", Work), ("tdd", Tdd)):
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
        a = self.auto
        if type(a.approve) is not bool or type(a.deploy) is not bool or not isinstance(a.files, list) or not all(isinstance(x, str) and x for x in a.files):
            raise ConfigError('auto: `approve` and `deploy` are true or false, and `files` is a list like ["docs/*", "README.md"]')
        if isinstance(a.max_lines, bool) or not isinstance(a.max_lines, int) or a.max_lines < 1:
            raise ConfigError("auto.max_lines must be a whole number, 1 or more")
        if a.approve and not a.files:
            raise ConfigError("auto.approve needs auto.files: say which files may change without you")
        if a.approve and any(not x.strip("*?/.") for x in a.files):
            raise ConfigError("auto.files must name files or folders: a pattern for everything would leave nothing for you to decide")
        if not isinstance(self.suggest.avoid, list) or not all(isinstance(x, str) and x.strip() for x in self.suggest.avoid):
            raise ConfigError('suggest.avoid is a list in your own words, like ["changes to the trading strategy"]')
        for where, value, kinds in (("suggest.most", self.suggest.most, int), ("work.runs_per_day", self.work.runs_per_day, int),
                                    ("work.claude_usd_per_day", self.work.claude_usd_per_day, (int, float))):
            if isinstance(value, bool) or not isinstance(value, kinds) or not 0 < value < float("inf"):
                raise ConfigError(f"{where} must be a number above 0")
        if type(self.work.memory) is not bool:
            raise ConfigError("work.memory must be true or false")
        if type(self.work.goal_repairs) is not int or not 0 <= self.work.goal_repairs <= 5:
            raise ConfigError("work.goal_repairs must be a whole number from 0 to 5")
        if type(self.tdd.first) is not bool or type(self.tdd.places) is not int or self.tdd.places < 0:
            raise ConfigError("tdd: `first` is true or false, and `places` is a whole number, 0 or more")
        s = self.ship
        if type(s.push) is not bool or not isinstance(s.deploy, list) or not all(isinstance(x, str) and x for x in s.deploy):
            raise ConfigError('ship: `push` is true or false, and `deploy` is a list like ["./deploy.sh", "server"]')
        if s.deploy and not s.push:
            raise ConfigError("ship.deploy needs ship.push = true: only what is on the server's branch is deployed")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]*", str(s.remote)):
            raise ConfigError("ship.remote is the name of a git remote, such as origin")
        if s.push and not s.deploy and s.quiet:
            raise ConfigError("ship.quiet only holds back a deploy, and none is set")
        from . import ship
        [ship.parse_quiet(q) for q in s.quiet]
        if s.timezone:
            try:
                ZoneInfo(s.timezone)
            except (OSError, ValueError, KeyError):
                raise ConfigError(f"ship.timezone: {s.timezone!r} is not known, write it like \"Asia/Kolkata\"") from None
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
