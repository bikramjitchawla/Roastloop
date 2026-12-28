"""A stand-in for `claude` and `codex` that speaks their real output formats, for the demo and the tests.

    python fake_agent.py SCENARIO.json claude|codex <the real command-line options>

The scenario lists each agent's answers in order. Every call is logged beside it, so tests can check what an
agent was told and how it was started.
"""
import json
import os
import sys
import time
from pathlib import Path


def main() -> int:
    scenario, who, argv = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
    if argv == ["--version"]:
        print(f"stand-in {who}")
        return 0
    if argv[:1] == ["sandbox"]:         # a sandbox that works, unless the scenario says what it prints instead
        print(json.loads(scenario.read_text()).get("sandbox", "ran\nproject"))
        return 0
    if argv == ["debug", "models"]:
        levels = [{"effort": e} for e in ("low", "medium", "high")]
        print(json.dumps({"models": [{"slug": s, "visibility": v, "description": "", "supported_reasoning_levels": levels}
                                     for s, v in (("gpt-6.3-astra", "list"), ("gpt-6.2-sol", "list"), ("secret-one", "hide"))]}))
        return 0
    prompt = sys.stdin.read()
    calls = scenario.with_suffix(".calls.jsonl")
    done = [json.loads(x) for x in calls.read_text().splitlines()] if calls.exists() else []
    n = sum(c["who"] == who for c in done)
    with open(calls, "a") as f:
        f.write(json.dumps({"who": who, "argv": argv, "prompt": prompt, "env": sorted(os.environ), "cwd": os.getcwd()}) + "\n")
    steps = json.loads(scenario.read_text())[who]
    if n >= len(steps):
        print(f"stand-in {who} has no answer number {n + 1}", file=sys.stderr)
        return 9
    step = steps[n]
    for name, text in step.get("write", {}).items():
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    for name in step.get("delete", []):
        Path(name).unlink()
    for name, target in step.get("link", {}).items():
        Path(name).symlink_to(target)
    time.sleep(step.get("sleep", 0))
    if "raw" in step:
        print(step["raw"])
        return step.get("exit", 0)
    if who == "claude":
        print(json.dumps({"type": "result", "subtype": "success", "is_error": "error" in step, "result": step.get("error", "done"),
                          "session_id": "stand-in", "total_cost_usd": step.get("usd", 0.0), "permission_denials": [],
                          **({} if "error" in step else {"structured_output": step["answer"]})}))
    else:
        if "error" in step:
            print(json.dumps({"type": "turn.failed", "error": {"message": step["error"]}}))
            return 1
        Path(argv[argv.index("-o") + 1]).write_text(json.dumps(step["answer"]))
        print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1000, "cached_input_tokens": 0, "output_tokens": 100}}))
    return step.get("exit", 0)


if __name__ == "__main__":
    raise SystemExit(main())
