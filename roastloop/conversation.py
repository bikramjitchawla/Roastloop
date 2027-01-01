"""Local workspace questions. Replies may preview a typed operation, never execute it."""
import re

from . import report, roadmap, store, todo
from .store import RunError


def answer(project, text, activity):
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise RunError("ask a question of 1–500 characters")
    words = " ".join(text.strip().rstrip("?! .").casefold().split())
    items = todo.read(project.name)["items"]
    current = next((i for i in items if i["state"] == "doing"), None)
    pending = [i for i in items if i["state"] == "todo"]
    if match := re.fullmatch(r"plan\s*:\s*(.+)", text.strip(), re.I | re.S):
        goal = roadmap.goal_text(match[1])
        return dict(text=f"Plan “{goal}” with Claude and Codex using your agent budget?",
                    proposal=dict(action="plan", goal=goal))
    if words in ("start", "start queue", "resume", "resume work", "continue", "continue working", "resume queue"):
        return dict(text=f"Run the full {project.name} queue using the configured approval and shipping rules?",
                    proposal=dict(action="start"))
    if words in ("run one", "run one task", "step", "run next task"):
        return dict(text="Run one task under the configured rules and return control?", proposal=dict(action="step"))
    if words in ("stop", "stop now", "stop the loop", "interrupt"):
        return dict(text="Interrupt the active agent or test and pause this queue?", proposal=dict(action="interrupt"))
    if words in ("pause", "pause queue", "pause work", "pause after run"):
        return dict(text="Pause this queue after the current run?", proposal=dict(action="pause"))
    if match := re.fullmatch(r"(prioriti[sz]e|move up|show|what is|why is|describe) (?:task )?#?(\d{1,10})(?: blocked)?", words):
        number = int(match[2])
        item = next((i for i in items if i["id"] == number), None)
        if not item:
            return dict(text=f"No task #{number} in {project.name}.")
        if match[1].startswith(("prioriti", "move")):
            return dict(text=f"Move #{number} · {item['title']} to the front of the pending queue?",
                        proposal=dict(action="prioritize", id=number))
        return dict(text=describe(item, items))
    if words in ("cost", "budget", "usage", "how much have i spent", "what is my budget", "how much budget is left"):
        usd, count = todo.used(project.name)
        return dict(text=f"Today · Claude estimate ${usd:.2f} of ${project.work.claude_usd_per_day:g}. "
                         f"{count} of {project.work.runs_per_day} runs started. Codex cost excluded.")
    if words in ("queue", "tasks", "what is in my queue", "what's in my queue", "show tasks", "what is next", "what's next"):
        return dict(text=f"{len(pending)} pending. " + " ".join(f"#{t['id']} {t['title']}." for t in pending[:8]))
    if words in ("status", "what are you working on", "what are you currently working on", "why are you blocked",
                 "what decisions do you need from me", "why is this blocked", "what is happening"):
        detail = describe(current, items) if current else f"{len(pending)} pending tasks."
        return dict(text=f"{activity} · {detail}")
    return dict(text="Try “Status”, “Show task 2”, “Budget”, “Queue”, “Prioritise task 2”, “Pause”, "
                     "“Resume work” or “Plan: improve validation”. Decisions and approvals stay in the terminal.")


def describe(item, items):
    parts = [f"#{item['id']} · {item['title']} · {item['state']}.", "Done when " + ", ".join(item["done"]) + "."]
    if item["state"] == "todo":
        complete = {i["id"] for i in items if i["state"] == "done" and i["note"] in ("approved", "pushed", "deployed")}
        missing = [str(i) for i in item.get("depends_on", []) if i not in complete]
        if missing:
            parts.append("Waiting for prerequisites " + ", ".join(missing) + ".")
        ahead = [i for i in items[:items.index(item)] if i["state"] in ("doing", "todo")]
        if ahead:
            parts.append(f"{len(ahead)} ahead in the queue.")
    if item["run"]:
        run = store.find(item["run"])
        parts.append(f"{run.state['stage']} · {run.state['status']}. {run.state['reason']}")
        if run.stop_requested():
            parts.append("STOP is in place.")
        parts.extend(report.next_steps(run)[:2])
    return report.clean(" ".join(parts))
