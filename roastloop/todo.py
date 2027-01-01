"""The to-do list of a project, and the loop that works through it.

An idea becomes a task only when it is picked, and tasks are done one at a time per project: the next one has to
build on the last one, or it could not be pushed. While one project waits for you, the others go on.
Every task is an ordinary run, with the same checks and the same approval.
"""
import fcntl
import json
import time
from contextlib import contextmanager
from datetime import datetime

from . import gitops, report, ship, store
from .config import ConfigError, Project
from .store import RunError

OPEN = ("idea", "todo", "doing")
WAIT = 20           # seconds between two looks at whether you have decided


def _path(name: str):
    return store.home() / "todo" / f"{name}.json"


def read(name: str) -> dict:
    try:
        return json.loads(_path(name).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"next": 1, "items": [], "spent": []}
    except ValueError:
        raise RunError(f"{_path(name)} cannot be read: repair it or delete it") from None


def names() -> list[str]:
    return sorted(p.stem for p in (store.home() / "todo").glob("*.json"))


@contextmanager
def _locked(name: str, what: str, wait: bool):
    path = _path(name).with_suffix(what)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            raise RunError(f"the to-do list of {name} is already being worked on in another terminal") from None
        yield


def one_at_a_time(name: str):
    return _locked(name, ".work", False)


@contextmanager
def change(name: str):
    with _locked(name, ".lock", True):
        data = read(name)
        yield data
        store.write_atomic(_path(name), json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def line(text, most: int = 300) -> str:
    """One harmless line, whoever wrote it: it ends up in a brief, on the board and on your terminal."""
    return " ".join(report.clean(text).split()).lstrip("#-*> ")[:most]


def put(name: str, item: dict, state: str) -> dict:
    with change(name) as data:
        return _append(data, item, state)


def add_goal(name: str, goal: str, tasks: list[str]) -> None:
    """One ordered batch. Each line describes a separately verifiable outcome."""
    if not isinstance(goal, str) or not isinstance(tasks, list) or not 1 <= len(tasks) <= 20:
        raise RunError("give a goal and 1–20 outcomes")
    for value in [goal, *tasks]:
        if not isinstance(value, str) or len(value) > 300 or not line(value):
            raise RunError("each outcome and the goal need 1–300 characters")
    with change(name) as data:
        group = data["next"]
        for n, task in enumerate(tasks, 1):
            _append(data, {"goal_id": group, "goal": line(goal), "title": line(task, 100),
                           "why": f"Goal: {line(goal)}. Task {n} of {len(tasks)}.",
                           "done": [line(task)], "by": "you"}, "todo")


def add_roadmap(name: str, goal: str, commit: str, tasks: list[dict]) -> list[dict]:
    """Translate plan positions into stable queue IDs in one write."""
    with change(name) as data:
        group = data["next"]
        if any(i.get("goal") == goal and i["state"] in OPEN for i in data["items"]):
            raise RunError("this goal is already in the queue")
        return [_append(data, {**task, "goal_id": group, "goal": goal, "planned_at": commit,
                               "depends_on": [group + n - 1 for n in task["depends_on"]],
                               "by": "planner", "goal_checks": []}, "todo") for task in tasks]


def _append(data: dict, item: dict, state: str) -> dict:
    item = {"kind": "", "why": "", "file": "", "line": 0, "quote": "", "size": 0, "risk": "", "protected": False, "note": "", "run": "",
            **item, "id": data["next"], "state": state, "at": store.now()}
    data["next"] += 1
    data["items"].append(item)
    return item


def add(name: str, ask: str, done: list[str]) -> dict:
    title, done = line(ask, 100), [d for d in map(line, done) if d]
    if not title or not done:
        raise RunError("say what you want and how to tell that it is done: --ask \"...\" --done \"...\"")
    return put(name, {"title": title, "done": done, "by": "you"}, "todo")


def _item(data: dict, number: int) -> dict:
    found = next((i for i in data["items"] if i["id"] == number), None)
    if not found:
        raise RunError(f"there is no number {number} on this list")
    return found


def pick(name: str, numbers: list[int]) -> list[dict]:
    """Ideas become tasks, in the order you name them."""
    with change(name) as data:
        items = [_item(data, n) for n in dict.fromkeys(numbers)]
        for i in items:
            if i["state"] in ("todo", "doing"):
                raise RunError(f"number {i['id']} is on the to-do list already")
        for i in items:
            i.update(state="todo", run="", note="")
            data["items"].remove(i)
            data["items"].append(i)
    return items


def skip(name: str, numbers: list[int], why: str) -> list[dict]:
    with change(name) as data:
        items = [_item(data, n) for n in dict.fromkeys(numbers)]
        for i in items:
            if i["state"] not in ("idea", "todo"):
                raise RunError(f"number {i['id']} is {'being worked on: use `roastloop stop` and `roastloop reject`' if i['state'] == 'doing' else 'finished'}")
        for i in items:
            i.update(state="skipped", note=line(why))
    return items


def brief(item: dict) -> str:
    where = f"\n\nWhere: {item['file']} line {item['line']}, `{item['quote']}`" if item["file"] else ""
    if item.get("by") == "planner":
        where += f"\n\nGoal: {item['goal']}\nExpected files: {', '.join(item['files'])}"
    return f"# {line(item['title'], 100)}\n\n{line(item['why'], 1000)}{where}\n\n## Done when\n\n" + "\n".join(f"- {line(d)}" for d in item["done"]) + "\n"


def describe(item: dict) -> list[str]:
    """For the terminal."""
    facts = [item["kind"], f"about {item['size']} lines" if item["size"] else "", f"{item['risk']} risk" if item["risk"] else "",
             "a protected file: you approve it yourself" if item["protected"] else ""]
    out = [f"{item['id']:>3}. {item['title']}" + (f"  ({', '.join(f for f in facts if f)})" if any(facts) else "")]
    if item["why"]:
        out.append(f"     Why:   {item['file']} line {item['line']}. {item['why']}")
    return out + [f"     {'Done:' if n == 0 else '     '}  {d}" for n, d in enumerate(item["done"])]


# ---- the day's budget ------------------------------------------------------------------------------------------------
def _today(at: str) -> bool:
    return datetime.fromisoformat(at).astimezone().date() == datetime.now().astimezone().date()


def used(name: str) -> tuple[float, int]:
    """Claude dollars and runs of today, in your own time zone. Also of runs that you started by hand."""
    usd, count = sum(s["usd"] for s in read(name)["spent"] if _today(s["at"])), 0
    for run in store.runs():
        if run.state["project"]["name"] == name:
            for e in run.events() if (run.folder / "events.jsonl").exists() else []:
                if _today(e["at"]):
                    usd += e["data"]["usd"] if e["kind"] == "answer" else 0
                    count += e["kind"] == "created"
    return round(usd, 4), count


def left(project: Project) -> tuple[float, str]:
    """(Claude dollars a new piece of work may use now, why there is none)."""
    usd, count = used(project.name)
    rest = project.work.claude_usd_per_day - usd
    if count >= project.work.runs_per_day:
        return 0, f"today's {project.work.runs_per_day} runs are used up"
    if rest < min(project.limits.claude_usd_per_call, project.limits.claude_usd_total):
        return 0, f"today's Claude budget of ${project.work.claude_usd_per_day:g} is used up"
    return rest, ""


# ---- working through it ----------------------------------------------------------------------------------------------
def _outcome(run) -> tuple[str, str]:
    """("go", ""), ("wait", for what) or ("over", how it ended)."""
    s = run.state
    if s["status"] in ("running", "stopped"):
        return "go", ""
    if s["status"] in ("rejected", "failed"):
        return "over", s["status"]
    if s["status"] != "approved":
        return "wait", f"your {'approval' if s['status'] == 'ready' else 'decision'}: roastloop status {s['id']}"
    project, done = Project.from_dict(s["project"]), s.get("ship") or {}
    if project.ship.push:
        if done.get("problem") or not done.get("pushed"):
            return "wait", f"the push: roastloop ship {s['id']}"
        if project.ship.deploy and not done.get("deployed") and not ship.held_back(run):
            return "wait", "the deploy"
        return "over", "deployed" if done.get("deployed") else "pushed"
    if gitops.resolve(project.repo, project.base)[1] == s["base"]:
        return "wait", f"you to bring {s['head'][:8]} into {project.base}: roastloop land {s['id']}"
    return "over", "approved"


def _finish(name: str, number: int, how: str) -> None:
    with change(name) as data:
        _item(data, number).update(state="done", note=how)


def require_integrated(project, item, tip):
    prior = store.find(item["run"])
    approved = (prior.state.get("approval") or {}).get("commit")
    if (prior.state["status"] != "approved" or not approved or approved != prior.state["head"]
            or prior.audit() or not ship._has(project, approved, tip)):
        raise RunError(f"missing approved commit for prerequisite {item['id']} on {project.base}")
    return approved


class Worker:
    """One project's list. `look` does at most one run and says what happened."""

    def __init__(self, project: Project, begin, go, say=print):
        self.project, self.begin, self.go, self.say = project, begin, go, say
        self.failed, self.said, self.did, self.over, self.broke = 0, "", 0, "", False

    def look(self) -> str:
        """"worked", "wait", "stopped" or "over"."""
        name = self.project.name
        item = next((i for i in read(name)["items"] if i["state"] == "doing"), None)
        if item:
            try:
                run = store.find(item["run"])
            except RunError:
                self.say(f"- [{name}] The run of number {item['id']} is gone, so it goes back on the list")
                with change(name) as data:
                    _item(data, item["id"]).update(state="todo", run="")
                return "worked"
            what, text = _outcome(run)
            if what == "wait":
                return self._wait(text)
            if what == "over":
                _finish(name, item["id"], text)
                self.failed = self.failed + 1 if text == "failed" else 0
                self.say(f"- [{name}] Number {item['id']}: {text}")
                return "worked"
            return self._run(run)
        if self.failed >= 2:
            self.broke = True
            return self._end("two runs in a row failed, so it stops here. See `roastloop status`")
        item = next((i for i in read(name)["items"] if i["state"] == "todo"), None)
        if not item:
            return self._end("the to-do list is done" if self.did else "nothing is on the to-do list")
        if item.get("depends_on"):
            data = read(name)
            _, tip = gitops.resolve(self.project.repo, self.project.base)
            for number in item["depends_on"]:
                previous = _item(data, number)
                if previous["state"] != "done" or previous["note"] not in ("approved", "pushed", "deployed"):
                    raise RunError(f"task {item['id']} needs completed prerequisite {number}")
                require_integrated(self.project, previous, tip)
        rest, why = left(self.project)
        if why:
            return self._wait(f"tomorrow: {why}")
        self.say(f"\n- [{name}] Number {item['id']}: {item['title']}")
        task = Project.from_dict(self.project.to_dict())
        task.limits.claude_usd_total = round(min(task.limits.claude_usd_total, rest), 2)      # the day's budget holds inside a run too
        run = self.begin(task, brief(item))
        if item.get("depth"):
            with run.lock():
                run.reload()
                run.state["correction_files"] = item["files"]
                run.event("correction", goal=item["goal_id"], parent=item["parent"], files=item["files"])
                run.save()
        with change(name) as data:
            _item(data, item["id"]).update(state="doing", run=run.state["id"])
        return self._run(run)

    def _run(self, run) -> str:
        self.said, self.did = "", self.did + 1
        try:
            self.go(run)
        except store.Busy:
            return self._wait("the other terminal that works on this run")
        except RunError as e:
            run.reload()
            if run.state["status"] != "approved":
                raise
            self.say(f"- [{self.project.name}] {report.clean(e)}")       # it is approved, only the push did not work: that is for you
        run.reload()
        return "stopped" if run.state["status"] == "stopped" else "worked"

    def _wait(self, text: str) -> str:
        if text != self.said:
            self.say(f"- [{self.project.name}] Waits for {text}")
            self.said = text
        return "wait"

    def _end(self, text: str) -> str:
        self.over = text
        self.say(f"- [{self.project.name}] {text[0].upper()}{text[1:]}")
        return "over"


def work(workers: list[Worker], wait: bool, sleep=time.sleep) -> str:
    """Until every list is done. "stopped" when you stopped a run: then nothing else is started either."""
    going = list(workers)
    while going:
        if (store.home() / "STOP").exists():
            raise RunError(f"{store.home() / 'STOP'} is in place: delete it to go on")
        said = []
        for w in list(going):
            try:
                said.append(w.look())
            except (RunError, ConfigError, gitops.GitError) as e:
                w.say(f"- [{w.project.name}] Stopped here: {report.clean(e)}")
                w.broke, w.over = True, "it stopped because of a problem. Look in the terminal"
                said.append("over")
            if said[-1] == "stopped":
                return "stopped"
            if said[-1] == "over":
                going.remove(w)
        if going and "worked" not in said and "over" not in said:
            if not wait:
                return "waiting"
            sleep(WAIT)
    return "done"


def prioritize(name: str, number: int):
    """Only move pending work, never leapfrog an unfinished prerequisite."""
    with one_at_a_time(name), change(name) as data:
        item = _item(data, number)
        if item["state"] != "todo":
            raise RunError("only pending tasks can move")
        for key in item.get("depends_on", []):
            dep = _item(data, key)
            if dep["state"] != "done" or dep["note"] not in ("approved", "pushed", "deployed"):
                raise RunError(f"task {number} needs prerequisite {key} first")
        items = data["items"]
        index = next(n for n, task in enumerate(items) if task["state"] == "todo")
        items.remove(item)
        items.insert(index, item)
