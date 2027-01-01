# Local workspace implementation progress

## First milestone

The CLI starts or reconnects to one loopback server per Roastloop home.
A file lock inherited by the detached process controls ownership. A private
URL file lets the next invocation reopen the same server. No remote service,
new database or runtime dependency is required.

The workspace extends the existing board handler only on its own server.
Requests for changes require the exact loopback host, matching browser
origin, JSON and a key from the URL fragment. The handler accepts a fixed
set of operations. It does not accept shell commands, executable paths,
approvals or project configuration changes.

Goal batches use the existing atomic queue file. Each task has a goal ID
and goal text, plus the normal task ID, status and run reference. The worker
takes the same project lock as the CLI and uses the existing controller,
verification, budget and approval flow. Pause applies between runs.
The server does not restart work merely because someone opened a tab.

## Second milestone

A single goal can now produce a reviewed roadmap. The planner uses the
existing suggestion sandbox, baseline tests, shared project context and
model adapters. Tasks must cite a source line, list expected files, estimate
change size and describe observable success. Dependencies must point to
earlier task numbers. The queue translates them to persistent task IDs.

Every reviewer response must cover every task once. Any rejection sends the
entire proposal and reasons back to Claude. The planner accounts for retries,
design rounds, model calls, per-call and total Claude costs and the existing
daily allowance. Only a complete, independently reviewed batch enters the
queue. Prompts and replies use the existing private suggestion history.

Planning and execution are separate actions. The user sees the reviewed
queue before starting it. Dependency checks require an approved, audited
prerequisite commit in the local base branch. A skipped task cannot satisfy
a dependency. Execution still follows queue order, one task per run.

## Checks

Use `python -m pytest -q`. Workspace tests exercise the local HTTP API,
detached startup and reconnection, automatic planning, goal persistence, approval waits,
rejected requests and STOP handling. The stand-ins use temporary Git repos.

## Remaining work

- Expand a blocked task into corrective subtasks within the original scope.
- Track milestones and attempts. Check the integrated result
  against the goal before marking it complete. Existing approvals remain
  per run.
- Add a recovery journal and heartbeat before enabling automatic restart
  of interrupted work. Today the owner restarts the saved queue explicitly.
- Add project setup and authenticated decision controls while retaining the
  independent human authorization boundary. Keep the phone board read-only.
- Expand to multiple independent queues after testing repository conflicts,
  shared budgets and shutdown under load.
