# Rules for agents working on claude-codex-loop

- This project decides what agents may do. Treat every change to `ccloop/controller.py`, `agents.py`, `gitops.py`, `verify.py` and `process.py` as a security change.
- Never make a guardrail easier to skip, and never add a flag that skips one. If a task seems to need it, ask the owner.
- Every guardrail has a test in `tests/test_guardrails.py`. A new one needs a test that fails without it.
- The agents never decide a run's state. `controller.py` does, from what it checked itself.
- Standard library only. Python 3.11 or newer, on macOS and Linux.
- Tests use the stand-ins in `ccloop/fake_agent.py`. Never call the real Claude or Codex from a test.
- Run `python -m pytest -q` before you say that something works.
