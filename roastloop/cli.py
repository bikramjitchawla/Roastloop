"""roastloop: the commands you type."""
import argparse
import contextlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__, alerts, config, controller, gitops, models, private, process, report, ship, store, todo, verify
from .config import ConfigError, Project, load
from .controller import Controller
from .gitops import GitError, Workspace
from .store import RunError

TEMPLATE = Path(__file__).resolve().parent / "template"
# Set by Claude Code and Codex in the programs they start.
AGENT_MARKS = ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CODEX_SANDBOX", "CODEX_SANDBOX_NETWORK_DISABLED", "CODEX_THREAD_ID")


def require_person(what: str) -> None:
    """A speed bump for agents, not a wall: see "What this does not protect against" in the README."""
    if any(os.environ.get(m) for m in AGENT_MARKS):
        raise RunError(f"{what} is for you to do yourself, in a terminal that no agent controls")
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RunError(f"{what} needs a person at a terminal")


def project_file(name: str) -> Path:
    path = Path(name).expanduser()
    if path.suffix == ".toml":
        return path
    return projects() / name / "project.toml"


def projects() -> Path:
    """Your project settings live outside this repository, so they are never published with it."""
    return Path(os.environ.get("ROASTLOOP_PROJECTS", store.home() / "projects")).expanduser()


def cmd_init(a) -> int:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", a.name):
        raise RunError("a project name uses small letters, digits, - and _")
    repo = Path(a.repo).expanduser().resolve()
    gitops.resolve(str(repo), a.base)
    folder = projects() / a.name
    if folder.exists():
        raise RunError(f"{folder} already exists")
    values = {"NAME": a.name, "REPO": str(repo), "BASE": a.base, "IMAGE": f"localhost/roastloop-{a.name}", "TEST": shlex.split(a.test)}
    text = (TEMPLATE / "project.toml").read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(f"@{key}@", json.dumps(value, ensure_ascii=False))
    (folder / "briefs").mkdir(parents=True)
    (folder / "project.toml").write_text(text, encoding="utf-8")
    for name, target in (("context.md", "context.md"), ("Containerfile", "Containerfile"), ("example-brief.md", "briefs/example.md")):
        shutil.copy(TEMPLATE / name, folder / target)
    load(folder / "project.toml")
    print(f"- Created {folder}\n- Fill in context.md and the Containerfile, and list your protected files in project.toml\n- Then: roastloop image {a.name}")
    return 0


def show(run) -> None:
    print("\n" + report.text(run, Workspace(run.folder, run.state["branch"])))


def work(run) -> int:
    status = Controller(run).advance()
    show(run)
    try:
        status = _finished(run, status)
    finally:
        alerts.tell(run)
    print(f"- Everything is in {run.folder}")
    return {"ready": 0, "approved": 0, "needs_you": 3, "stopped": 4}.get(status, 1)


def _finished(run, status: str) -> str:
    """A finished run that your own rules let pass goes on by itself."""
    if status == "ready" and not run.stop_requested() and Project.from_dict(run.state["project"]).auto.approve:
        if reasons := controller.by_rules(run):
            print("- This one is for you to decide:\n" + "\n".join(f"  - {report.clean(x)}" for x in reasons))
        else:
            print(f"- Your rules approved {run.state['head'][:8]}, so it did not come to you.")
            if run.state["project"]["ship"]["push"] and not run.stop_requested():
                ship.ship(run)
            status = "approved"
    return status


def _wanted_models(a) -> dict:
    return {k: getattr(a, k) for k in models.KEYS if getattr(a, k, None)}


def cmd_models(a) -> int:
    """Show the models, or change them in the project file."""
    path = project_file(a.project)
    project = load(path)
    wanted = _wanted_models(a)
    print("\n".join(f"- {x}" for x in models.describe(project)))
    if not wanted:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return 0
        wanted = models.ask(project)
    if trouble := models.problem(models.apply(project, wanted), models.codex_models(project)):
        raise ConfigError(trouble)
    models.save(path, wanted)
    print("\n- Saved. New runs use:\n" + "\n".join(f"  - {x}" for x in models.describe(load(path))))
    return 0


def _stop_warning() -> str:
    names = store.missed_stops()
    return f"{', '.join(map(report.clean, names))} in {store.home()} stops nothing: the name must be exactly STOP. To stop every run: roastloop stop --all" if names else ""


def _other_base(project: Project, base: str) -> None:
    """For one run. What your settings do by themselves was meant for the project's own branch, so none of it holds here."""
    if gitops.resolve(project.repo, base)[0] == gitops.resolve(project.repo, project.base)[0]:
        return
    print(f"- This run starts from {report.clean(base)}, not from {project.base}. So nothing is pushed, deployed or approved by itself, whatever the project file says")
    project.base, project.ship, project.auto = base, config.Ship(remote=project.ship.remote), config.Auto()


def cmd_start(a) -> int:
    project = models.apply(load(project_file(a.project), a.repo), _wanted_models(a))
    if a.base:
        _other_base(project, a.base)
    if a.brief:
        path = Path(a.brief).expanduser()
        beside = Path(project.folder) / "briefs" / f"{a.brief}.md"
        path = path if path.is_file() else beside
        if not path.is_file():
            raise RunError(f"no brief at {a.brief} or {beside}")
        brief = path.read_text(encoding="utf-8")
    elif a.ask and a.done:
        brief = f"# {a.ask}\n\n## Done when\n\n" + "\n".join(f"- {d}" for d in a.done)
    else:
        raise RunError("say what you want: --brief FILE, or --ask \"...\" with at least one --done \"...\"")
    from . import attach
    found = attach.fetch(a.attach or [], project)
    for x in found:
        print(f"- Attached {report.clean(x['source'])}, {len(x['text'].encode()):,} bytes, sha256 {x['sha256'][:12]}\n    It begins: {report.clean(x['begins'])}")
        if x["thin"]:
            print("- WARNING  That is very little for a web page. Many pages show their text only in a browser: if this is not what you meant, "
                  "stop here with Ctrl+C, save the text as a file and attach that")
    return work(_begin(project, brief, found))


def _begin(project: Project, brief: str, attached=()):
    if warning := _stop_warning():
        print(f"- WARNING  {warning}")
    if project.verify.isolation == "container":
        _need_image(project)
    if note := ship.before_start(project):
        print(f"- {note}")
    run = controller.create_run(project, brief, attached)
    print(f"- Run {run.state['id']}\n- Working on a private copy of {project.repo} at {run.state['base'][:8]}")
    return run


def cmd_suggest(a) -> int:
    from .suggest import Search
    project = models.apply(load(project_file(a.project), a.repo), _wanted_models(a))
    if project.verify.isolation == "container":
        _need_image(project)
    search = Search(project)
    try:
        found = search.run()
    finally:
        if search.usd:
            print(f"- Claude used ${search.usd:.2f}")
    if search.dropped:
        print("- Thrown out:\n" + "\n".join(f"  - {todo.line(t, 100)}: {todo.line(why)}" for t, why in search.dropped))
    if not found:
        print("- No new ideas that hold")
        return 0
    print("\n" + "\n\n".join("\n".join(todo.describe(i)) for i in found))
    print(f"\n- Pick:     roastloop pick {a.project} {found[0]['id']}\n- Turn down: roastloop skip {a.project} {found[-1]['id']} --why \"...\"\n- Then:     roastloop work {a.project}")
    alerts.note(project.name, "ideas for you", f"{len(found)} new. Pick from them on the board, or with:\nroastloop todo {project.name}")
    return 0


def cmd_todo(a) -> int:
    name = load(project_file(a.project)).name
    if a.ask or a.done:
        item = todo.add(name, a.ask or "", a.done or [])
        print(f"- Number {item['id']} is on the to-do list")
        return 0
    items = todo.read(name)["items"]
    for state, title in (("doing", "Being worked on"), ("todo", "To do, in this order"), ("idea", "Ideas to pick from")):
        if found := [i for i in items if i["state"] == state]:
            print(f"\n{title}\n\n" + "\n\n".join("\n".join(todo.describe(i)) for i in found))
    if done := [i for i in items if i["state"] == "done"][-5:]:
        print("\nDone lately\n\n" + "\n".join(f"{i['id']:>3}. {i['title']}: {i['note']}" for i in done))
    if not any(i["state"] in todo.OPEN for i in items):
        print(f"- Nothing on the list. Find work with `roastloop suggest {a.project}`, or add your own: roastloop todo {a.project} --ask \"...\" --done \"...\"")
    return 0


def cmd_pick(a) -> int:
    items = todo.pick(load(project_file(a.project)).name, a.number)
    print("\n\n".join("\n".join(todo.describe(i)) for i in items) + f"\n\n- On the to-do list. Start with: roastloop work {a.project}")
    return 0


def cmd_skip(a) -> int:
    items = todo.skip(load(project_file(a.project)).name, a.number, a.why)
    print("\n".join(f"- Turned down, and not suggested again: {i['title']}" for i in items))
    return 0


def cmd_work(a) -> int:
    """Go through the to-do lists. Every task is an ordinary run, and it still needs your approval or that of your rules."""
    projects = [load(project_file(name)) for name in dict.fromkeys(a.project)]
    if len({p.name for p in projects}) < len(projects) or len({p.repo for p in projects}) < len(projects):
        raise ConfigError("two of these use the same project: name each one once")

    def go(run):
        (run.folder / "STOP").unlink(missing_ok=True)
        work(run)

    with contextlib.ExitStack() as held:
        for p in projects:
            held.enter_context(todo.one_at_a_time(p.name))
        workers = [todo.Worker(p, _begin, go) for p in projects]
        how = todo.work(workers, not a.no_wait)
    for w in workers:
        if w.over and (w.did or w.broke):
            alerts.note(w.project.name, "to-do list", f"{w.over[0].upper()}{w.over[1:]}.")
    if how == "stopped":
        print(f"- Stopped. Go on with: roastloop work {' '.join(a.project)}")
    return {"done": 1 if any(w.broke for w in workers) else 0, "waiting": 3, "stopped": 4}[how]


def cmd_queue(a) -> int:
    from . import workspace
    return workspace.control(a.action, a.project, getattr(a, "goal", None), getattr(a, "now", False),
                             getattr(a, "one", False))


def cmd_resume(a) -> int:
    if not a.run:
        return cmd_queue(a)
    if getattr(a, "one", False) or getattr(a, "project", None):
        raise RunError("use resume with either a run ID or queue options")
    run = store.find(a.run)
    if warning := _stop_warning():
        print(f"- WARNING  {warning}")
    (run.folder / "STOP").unlink(missing_ok=True)
    if run.state["status"] == "needs_you":
        show(run)
        raise RunError("this run needs a decision from you first (see Next above)")
    return work(run)


def cmd_status(a) -> int:
    if a.run:
        show(store.find(a.run))
        return 0
    found = store.runs()
    for r in found:
        s = r.state
        if r.paused():
            print(f"- {s['id']}  [{s['project']['name']}]  paused, continue with: roastloop resume {s['id']}")
            continue
        s = r.state
        print(f"- {s['id']}  [{s['project']['name']}]  {s['status'].replace('_', ' ')}"
              + (f": {report.clean(s['reason'])}" if s["reason"] else f" ({s['stage'].replace('_', ' ')})"))
    if not found:
        print("- No runs yet")
    return 0


def cmd_diff(a) -> int:
    run = store.find(a.run)
    print(report.clean(Workspace(run.folder, run.state["branch"]).diff(run.state["base"], run.state["head"])))
    return 0


def cmd_stop(a) -> int:
    if bool(a.run) == a.all:
        raise RunError("name one run, or use --all for every run")
    if a.all:
        path = store.home() / "STOP"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
        print(f"- Every run stops within a second or two, and none can start.\n- To allow runs again: rm {shlex.quote(str(path))}\n- Then continue each one with `roastloop resume <run>`")
        return 0
    run = store.find(a.run)
    (run.folder / "STOP").touch()
    print("- It stops within a second or two. `roastloop resume` continues it.")
    return 0


def cmd_rule(a) -> int:
    require_person("settling a finding")
    run = store.find(a.run)
    controller.rule(run, a.finding, a.decision, a.note)
    return _decided(run, a)


def cmd_answer(a) -> int:
    require_person("answering for the owner")
    run = store.find(a.run)
    controller.answer(run, a.text)
    return _decided(run, a)


def cmd_extend(a) -> int:
    require_person("raising a limit")
    run = store.find(a.run)
    controller.extend(run, a.rounds, a.calls, a.usd, a.lines)
    return _decided(run, a)


def _decided(run, a) -> int:
    waiting = run.state["status"] == "needs_you"
    if a.resume and not waiting:
        print("- Noted. It goes on now.")
        return cmd_resume(a)
    print(f"- Noted. {'Still to settle: ' + run.state['reason'] if waiting else 'Continue with: roastloop resume ' + run.state['id']}")
    return 0


def cmd_reject(a) -> int:
    require_person("rejecting a change")
    run = store.find(a.run)
    controller.reject(run, a.why)
    print("- Rejected. The records are kept.")
    return 0


def cmd_approve(a) -> int:
    require_person("approving a change")
    run = store.find(a.run)
    show(run)
    problems = controller.blockers(run)
    if problems:
        raise RunError("cannot be approved: " + "; ".join(problems))
    commit = run.state["head"]
    marked = report.flags(run, Workspace(run.folder, run.state["branch"]))
    for title, paths in (("Protected files in this change", marked["protected"]), ("Existing tests that were edited", marked["tests"])):
        if paths:
            print(f"- {title}: {', '.join(map(report.clean, paths))}")
    project = Project.from_dict(run.state["project"])
    if after := ship.plan(project):
        print("- Your approval also sets this off, by itself:\n" + "\n".join(f"  - {x}" for x in after))
    if marked["protected"] and input("- Type `protected` to accept the protected files: ").strip() != "protected":
        raise RunError("not approved")
    if input(f"- Type the first 8 characters of the commit to approve it ({commit[:8]}): ").strip() != commit[:8]:
        raise RunError("not approved")
    controller.approve(run, commit)
    if after:
        print("- Approved.")
        return cmd_ship(a)
    print("\n".join(["- Approved.", *[f"- {x}" for x in report.next_steps(run)]]))
    return 0


def cmd_land(a) -> int:
    """Your checkout is yours: only you bring something into it, and only what you or your rules approved."""
    require_person("bringing a change into your branch")
    run = store.find(a.run)
    ship.land(run)
    print("\n".join(f"- {x}" for x in report.next_steps(run)))
    return 0


def cmd_ship(a, *, interrupt=None, on_wait=None) -> int:
    """Only an approved run gets anywhere here, so this may run unattended. A deploy that your rules hold back needs you."""
    run = store.find(a.run)
    run.interrupt = interrupt
    held = ship.held_back(run)
    if held:
        require_person("deploying a change that your rules only allowed to be pushed")
    try:
        ship.ship(run, deploy=True if held else None, on_wait=on_wait)
    finally:
        if run.state.get("ship"):
            alerts.tell(run)
    print("\n".join(f"- {x}" for x in report.next_steps(run)))
    return 0


def cmd_check(a) -> int:
    """For scripts too: exit code 0 only when this exact commit is the one you approved and the records are intact."""
    run = store.find(a.run)
    approval = run.state.get("approval")
    problems = run.audit()
    if not approval:
        problems.append("this run has no approval")
    elif a.commit != approval["commit"]:
        problems.append(f"{a.commit[:8]} is not the approved commit {approval['commit'][:8]}: the approval does not cover it")
    print("\n".join(f"- {p}" for p in problems) or f"- Approved: {a.commit}")
    return 1 if problems else 0


def cmd_audit(a) -> int:
    run = store.find(a.run)
    for e in run.events():
        if e["kind"] != "file":
            data = "  ".join(f"{k}={v}" for k, v in e["data"].items() if v not in ("", [], 0, None))
            print(report.clean(f"- {e['n']:>3}  {e['at']}  {e['kind']}  {data}")[:220])
    problems = run.audit()
    print("\n".join(f"- PROBLEM: {p}" for p in problems) or "- The log is intact and every recorded file is unchanged.")
    return 1 if problems else 0


def _need_image(project: Project) -> None:
    eng = verify.engine(project)
    if subprocess.run([eng, "image", "inspect", project.verify.image], capture_output=True).returncode:
        raise RunError(f"the test image {project.verify.image} does not exist yet: run `roastloop image {project.name}` first")


def cmd_image(a) -> int:
    """Build the test image. The build sees only the files listed in `image_files`, never your whole checkout."""
    project = load(project_file(a.project), a.repo)
    if not project.verify.containerfile:
        raise ConfigError("verify.containerfile is not set")
    eng = verify.engine(project)
    _, commit = gitops.resolve(project.repo, project.base)
    folder = store.home() / "image" / project.name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    shutil.copy(Path(project.folder) / project.verify.containerfile, folder / "Containerfile")
    for name in project.verify.image_files:
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(gitops._git(["-c", f"safe.directory={project.repo}", "-C", project.repo, "show", f"{commit}:{name}"]), encoding="utf-8")
    return subprocess.run([eng, "build", "-t", project.verify.image, "-f", str(folder / "Containerfile"), str(folder)]).returncode


def cmd_doctor(a, emit=print) -> int:
    project = load(project_file(a.project), a.repo)
    ok = True

    def line(good: bool, text: str) -> None:
        nonlocal ok
        ok &= good
        emit(f"- {'OK     ' if good else 'PROBLEM'}  {text}")

    emit("\n".join(f"- {x}" for x in models.describe(project)))
    if warning := _stop_warning():
        line(False, warning)
    if (store.home() / "STOP").exists():
        line(False, f"every run is stopped, because {store.home() / 'STOP'} is there: delete it to allow runs again")
    for name, cmd in (("Claude Code", project.claude.command), ("Codex", project.codex.command), ("git", ["git"])):
        try:
            p = subprocess.run([*cmd, "--version"], capture_output=True, text=True, timeout=30, env=process.clean_env())
            line(p.returncode == 0, f"{name}: {(p.stdout or p.stderr).strip().splitlines()[0] if (p.stdout or p.stderr).strip() else 'no version'}")
        except (OSError, subprocess.TimeoutExpired):
            line(False, f"{name}: `{cmd[0]}` was not found")
    if trouble := models.problem(project, models.codex_models(project)):
        line(False, trouble)
    try:
        _, commit = gitops.resolve(project.repo, project.base)
        line(True, f"{project.repo}: {project.base} is at {commit[:8]}")
        dirty = gitops._git(["-c", f"safe.directory={project.repo}", "-C", project.repo, "status", "--porcelain"]).strip()
        if dirty:
            emit("- NOTE     your checkout has uncommitted changes: a run does not see them")
    except GitError as e:
        line(False, f"{project.repo}: {e}")
    if project.verify.isolation == "container":
        try:
            _need_image(project)
            line(True, f"tests run in {project.verify.image} with {verify.engine(project)}, without network")
        except (ConfigError, RunError) as e:
            line(False, str(e))
    else:
        emit("- NOTE     tests run directly on this computer (verify.isolation = \"none\"), with your user's access")
    try:
        problems = private.check(project)
        for text in problems:
            line(False, text)
        if not problems:
            line(True, f"Codex's sandbox cannot read your {len(private.paths(project))} private paths or change files (tried just now)")
    except ConfigError as e:
        line(False, str(e))
    emit("- NOTE     sign-in is not checked here: run `claude` and `codex login` once yourself")
    return 0 if ok else 1


def cmd_eval(a) -> int:
    """Measure the reviewer. It uses your Codex plan, so it says how much first and asks."""
    from . import review_eval
    if a.history:
        print(review_eval.history())
        return 0
    cases = review_eval.load_cases(Path(a.cases).expanduser() if a.cases else review_eval.CASES)
    if a.check:
        wrong = [f"{c.name}: {x}" for c in cases for x in review_eval.prove(c, sys.executable)]
        print("\n".join(f"- PROBLEM  {x}" for x in wrong) or f"- All {len(cases)} cases are right: their hidden tests tell the good version from the broken one")
        return 1 if wrong else 0
    project = load(project_file(a.project)) if a.project else Project(
        name="eval", repo="/", verify=config.Verify(commands=[["true"]], isolation="none"))
    codex = models.apply(project, _wanted_models(a)).codex
    if a.trials < 1 or a.max_reviews < 1:
        raise ConfigError("--trials and --max-reviews must be 1 or more")
    probe = Project(name="eval", repo=str(review_eval.results_folder()), codex=codex, private=review_eval.answers(cases))
    if trouble := models.problem(probe, models.codex_models(probe)):
        raise ConfigError(trouble)
    if trouble := private.check(probe):
        raise ConfigError("; ".join(trouble))
    n = min(2 * len(cases) * a.trials, a.max_reviews)
    print(f"- {n} reviews with {codex.model or 'the default model'} at {codex.effort or 'default'} effort. They count towards your Codex plan.\n"
          "- Claude is not used. Ctrl+C stops it and keeps what is done.")
    if not a.yes and input("- Type `yes` to start: ").strip().lower() != "yes":
        raise RunError("not started")
    out = review_eval.run_eval(codex, cases, a.trials, a.max_reviews)
    print(review_eval.text(out))
    print(f"\n- Everything Codex said: {out['path']}\n- Earlier results: roastloop eval --history")
    return 0 if out["results"] else 1


def cmd_board(a) -> int:
    from . import board
    if a.new_key and not a.phone:
        raise RunError("--new-key goes with --phone")
    if a.phone:
        require_person("opening the board to your phone")
    return board.serve(a.port, not a.no_open, a.demo, a.phone, a.new_key)


def cmd_alerts(a) -> int:
    path = store.home() / alerts.FILE
    if a.off:
        path.unlink(missing_ok=True)
        print("- Alerts are off")
    elif a.test:
        to = alerts.load()
        if not to:
            raise RunError("alerts are not set up: run `roastloop alerts`")
        alerts.send("roastloop", "This is a test.", to)
        print(f"- Sent through {to['to']}")
    else:
        require_person("setting up alerts")
        alerts.set_up()
    return 0


def cmd_demo(a) -> int:
    from .demo import prepare
    return work(prepare())


def parser(advanced=False) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="roastloop", formatter_class=argparse.RawDescriptionHelpFormatter,
        usage="roastloop [command] [options]",
        description="All commands" if advanced else "Everyday controls\n  roastloop       Open or reconnect to the workspace",
        epilog="Use roastloop pause --now to interrupt the workspace worker. Use roastloop stop --all to block all projects.")
    p.add_argument("--help-all", action="help", help="show all commands, including advanced operations")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(required=True, metavar="command")

    def add(name, fn, text, *args):
        visible = advanced or name in ("goal", "pause", "resume")
        c = sub.add_parser(name, description=text, **({"help": text} if visible else {}))
        for flags, options in args:
            c.add_argument(*flags, **options)
        c.set_defaults(fn=fn, action=name)

    run = (["run"], {"help": "run id, or the start of one"})
    project = (["project"], {"help": "a project name, or a .toml file"})
    repo = (["--repo"], {"help": "use this checkout instead of the one in the project file"})
    models_for = [([f"--{n}"], {"help": h}) for n, h in (
        ("design", "Claude model for the plan"), ("build", "Claude model for building"), ("claude-effort", "how hard Claude thinks"),
        ("review", "Codex model for the reviews"), ("codex-effort", "how hard Codex thinks"))]
    target = (["--project", "-p"], {"help": "registered project name, optional for a single project"})
    add("goal", cmd_queue, "Plan a goal and queue it for review", (["goal"], {"help": "a quoted goal"}), target)
    add("pause", cmd_queue, "Pause after this run, or interrupt with --now", target,
        (["--now"], {"action": "store_true", "help": "interrupt active workspace agents and tests"}))
    add("resume", cmd_resume, "Continue a queue, run --one task, or resume a run ID", target,
        (["--one"], {"action": "store_true", "help": "return control after one task"}),
        (["run"], {"nargs": "?", "help": "existing run ID to resume directly"}))
    add("eval", cmd_eval, "Measure how well Codex reviews, with changes whose right answer is known",
        (["project"], {"nargs": "?", "help": "use the Codex model of this project"}),
        *[m for m in models_for if m[0][0] in ("--review", "--codex-effort")],
        (["--trials"], {"type": int, "default": 1, "help": "how often each change is reviewed"}),
        (["--max-reviews"], {"type": int, "default": 24, "help": "stop after this many"}),
        (["--cases"], {"help": "a folder with your own cases"}), (["--check"], {"action": "store_true", "help": "only check the cases, without Codex"}),
        (["--history"], {"action": "store_true", "help": "show earlier results"}), (["--yes"], {"action": "store_true", "help": "do not ask before starting"}))
    add("demo", cmd_demo, "Try the whole loop with stand-in agents: free, offline, on a throwaway project")
    add("init", cmd_init, "Set up a project", (["name"], {}), (["--repo"], {"required": True, "help": "your local checkout"}),
        (["--base"], {"default": "main"}), (["--test"], {"default": "python -m pytest -q", "help": "the command that runs its tests"}))
    add("doctor", cmd_doctor, "Check that a project is ready to run", project, repo)
    add("image", cmd_image, "Build the container image that the tests run in", project, repo)
    add("models", cmd_models, "Show or change which models a project uses", project, *models_for)
    add("start", cmd_start, "Start a run", project, repo, *models_for, (["--brief"], {"help": "a brief file, or its name in the project's briefs/"}),
        (["--ask"], {"help": "what you want, in one line"}), (["--done"], {"action": "append", "help": "a point that must be true at the end (repeat it)"}),
        (["--attach"], {"action": "append", "help": "a text file or an https address, as reference material for both agents (repeat it)"}),
        (["--base"], {"help": "start from this local branch, for this run only. Nothing is then pushed, deployed or approved by itself"}))
    go_on = (["--resume"], {"action": "store_true", "help": "continue the run at once, if nothing else is left to decide"})
    many = (["number"], {"type": int, "nargs": "+", "help": "the numbers on the list"})
    add("suggest", cmd_suggest, "Let Claude look for work and Codex check it. Nothing is changed, and you pick", project, repo, *[m for m in models_for if m[0][0] != "--build"])
    add("todo", cmd_todo, "Show the ideas and the to-do list, or add a task of your own", project,
        (["--ask"], {"help": "what you want, in one line"}), (["--done"], {"action": "append", "help": "a point that must be true at the end (repeat it)"}))
    add("pick", cmd_pick, "Put ideas on the to-do list", project, many)
    add("skip", cmd_skip, "Turn ideas down, so that they are not suggested again", project, many, (["--why"], {"default": "", "help": "Claude sees this next time"}))
    add("work", cmd_work, "Work through the to-do list, one task at a time", (["project"], {"nargs": "+", "help": "one or more projects"}),
        (["--no-wait"], {"action": "store_true", "help": "end instead of waiting for your decision or for tomorrow"}))
    add("status", cmd_status, "List the runs, or show one", (["run"], {"nargs": "?"}))
    add("board", cmd_board, "Watch the work in your browser (it only shows, it cannot decide)",
        (["--port"], {"type": int, "default": 5299}), (["--no-open"], {"action": "store_true", "help": "print the address, open nothing"}),
        (["--demo"], {"action": "store_true", "help": "show the stand-in run instead of yours: free and offline"}),
        (["--phone"], {"action": "store_true", "help": "also open it on your own phone, through Tailscale"}),
        (["--new-key"], {"action": "store_true", "help": "with --phone: make the code you scanned before useless"}))
    add("alerts", cmd_alerts, "Get a message on your phone when a run is done or needs you",
        (["--test"], {"action": "store_true", "help": "send a test message"}), (["--off"], {"action": "store_true", "help": "stop them, and forget the token"}))
    add("diff", cmd_diff, "Show the change", run)
    add("stop", cmd_stop, "Stop a run safely, or all of them", (["run"], {"nargs": "?", "help": "run id, or the start of one"}),
        (["--all"], {"action": "store_true", "help": "stop every run, and let none start until you delete the STOP file"}))
    add("answer", cmd_answer, "Answer a question or give guidance", run, (["text"], {}), go_on)
    add("rule", cmd_rule, "Settle a finding the agents disagree on", run, (["finding"], {}),
        (["decision"], {"choices": ["fix", "drop"]}), (["--note"], {"default": "", "help": "why; both agents will see it"}), go_on)
    add("extend", cmd_extend, "Raise a limit for this run only", run, *[([f"--{n}"], {"type": t, "default": t(0)})
        for n, t in (("rounds", int), ("calls", int), ("usd", float), ("lines", int))], go_on)
    add("approve", cmd_approve, "Approve one exact commit", run)
    add("land", cmd_land, "Bring an approved commit into the local branch it started from. Nothing is pushed", run)
    add("ship", cmd_ship, "Push and deploy an approved run, or continue where that stopped", run)
    add("reject", cmd_reject, "Turn a change down", run, (["--why"], {"default": ""}))
    add("check", cmd_check, "Is this commit the approved one?", run, (["--commit"], {"required": True, "help": "full commit id"}))
    add("audit", cmd_audit, "Show the event log and check that nothing was altered", run)
    return p


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        if moved := store.adopt_old_home():
            print(f"- {moved}", file=sys.stderr)
        if not argv:
            from . import workspace
            return workspace.launch()
        a = parser(advanced=argv == ["--help-all"]).parse_args(argv)
        return a.fn(a)
    except (RunError, ConfigError, GitError) as e:
        print(f"- {report.clean(e)}", file=sys.stderr)
        return 2
    except (KeyboardInterrupt, EOFError):
        print("\n- Cancelled", file=sys.stderr)
        return 130
