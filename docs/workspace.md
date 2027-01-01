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

## Checks

Use `python -m pytest -q`. Workspace tests exercise the local HTTP API,
detached startup and reconnection, goal persistence, approval waits,
rejected requests and STOP handling. The stand-ins use temporary Git repos.

## Remaining work

- Generate a proposed roadmap from a goal and review it before queueing.
  Today the owner supplies the ordered tasks and success criteria.
- Track milestones, dependencies and attempts. Check the integrated result
  against the goal before marking it complete. Existing approvals remain
  per run.
- Add a recovery journal and heartbeat before enabling automatic restart
  of interrupted work. Today the owner restarts the saved queue explicitly.
- Add project setup and authenticated decision controls while retaining the
  independent human authorization boundary. Keep the phone board read-only.
- Expand to multiple independent queues after testing repository conflicts,
  shared budgets and shutdown under load.
