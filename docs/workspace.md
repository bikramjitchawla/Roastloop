# Local workspace implementation progress

## First milestone

The CLI starts or reconnects to one loopback server per Roastloop home.
A file lock inherited by the detached process controls ownership. A private
URL file lets the next invocation reopen the same server. No remote service,
new database or runtime dependency is required.

The workspace extends the existing board handler only on its own server.
Requests for changes require the exact loopback host, matching browser
origin, JSON and a key from the URL fragment. The handler accepts a fixed
set of operations. Project registration saves a container test command in
a new configuration. Chat cannot approve changes or run arbitrary host commands.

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

## Third milestone

New planned batches keep goal checks on the first task in the existing
queue file. After all tasks finish successfully, the workspace runs the
project verification commands against a clean export and checks ancestry
and audit records for each prerequisite. Codex assesses the original goal
and every acceptance criterion. The controller checks the returned IDs and
source lines. A moved branch, changed batch or stop request prevents publishing
the result. The dashboard shows the history for each tested commit.

An unmet criterion can trigger one reviewed correction per round. The
original file list bounds the next proposal, and the controller also checks
actual staged paths against the reviewed correction. Each child links to
its parent and depends on every previous task. The queue writes the result
and follow-up together so a restart cannot duplicate a published correction.
Each round gets its own call limits and uses the shared daily allowance.
Repetition or the configured correction count stops the loop for review.

## Fourth milestone

The queue's persistent goal records are the source of project memory.
Retrieval ranks prior acceptance checks by shared words and explicit paths.
It checks commit ancestry, the current contents of the planned files, source
quotes, project identity, approval and audit records. The context includes
at most three matches from the twelve highest-ranked candidates. A fresh
run records the sources in its event log. Disable retrieval with
`work.memory = false`. This does not erase existing reports.

Agent retries use interruptible exponential delays for known transient
errors. The verification path treats timeouts, signal termination and
selected runner exit codes as inconclusive, including during test-first
checks and mutation probes. Other exit codes still depend on the project's
test command reporting failures correctly.

A repeated verification failure can trigger one design revision in the
same private workspace. Comparison ignores elapsed times, temporary step
paths and memory addresses. The controller keeps the current diff, original
test obligations, open findings and spent budgets. A revised design must
go through independent review. The board records retry and replan events.

## Fifth milestone

Local onboarding uses the CLI templates. Registration requires an existing
checkout root and local branch. The workspace offers setup diagnostics and
a confirmed build of the registered project's test image. Ask Roastloop
recognizes a fixed vocabulary and returns text or a proposed operation.
Confirmation routes through the regular authenticated workspace handler.
Queue reordering uses the existing project lock and checks prerequisites.

The background worker atomically saves `workspace-state.json` at transitions
and every five seconds. The process lock still controls ownership. On a new
launch, recovery checks the saved run ID, project configuration fingerprint,
STOP files, audit trail and lock status. Only monitoring a pending decision
can restart automatically. The worker never replays an interrupted setup,
planning request, push or deployment. Paused queues stay paused.

## Sixth milestone

The dashboard and terminal share a workspace worker. The launcher, goal,
pause and resume cover everyday use. The terminal sends actions through
the authenticated local workspace endpoint. Pause never starts a server.

A normal pause lets the current run finish. An immediate stop also signals
the running agent or test through the worker's interruption event. Resuming
the queue resets that event while preserving file-based stops. Single-task
mode pauses before another task starts. Neither a paused queue nor a
single-task request restarts automatically after a workspace restart.

## Owner sessions and project discovery

The local workspace adds a separate owner endpoint. A human terminal
issues a single-use pairing code bound to the workspace key. The tab keeps
its 30-minute token in memory. Pairing again replaces the previous token.
The read-only board and phone view have no owner endpoint. Both agents
are denied access to `workspace.url` and `owner-pair` by their configured
permissions. A separate program running as your user can still bypass
pairing and approve a change. Keep tests in containers.

Approval, rejection, answers and rulings compare the reviewed state under
the run lock and respect stop files. Approval also requires confirmation of
protected paths and configured delivery. The approval dialog opens the
diff for the reviewed commit and warns if the preview is incomplete.
Each delivery has its own thread and stop signal. During quiet hours the
workspace shows the project and the wait end time. The queue waiting on
that run releases its worker, so you can plan, check setup or run another
project. **Stop delivery** cancels the waiting deployment without stopping
another worker. **Stop all projects** signals both workers and deliveries.

If no new worker has taken over, the paused queue resumes after successful
delivery. If you started another operation, resume the original queue
yourself when ready. Manual landing stays in the CLI.
Stop requests cannot roll back an external operation that has already started.

Model edits and project context changes require an idle queue. Discovery
uses committed Git metadata and bounded manifest reads. Only selected
sections are kept in the local project folder. A different repo, commit
or path policy invalidates those observations.

## Checks

Use `python -m pytest -q`. Workspace tests exercise the local HTTP API,
detached startup and reconnection, automatic planning, goal persistence, approval waits,
rejected requests and STOP handling. The stand-ins use temporary Git repos.

## Remaining work

- Support splitting a blocked task into smaller tasks during execution.
  Current recovery revises its design within the same run.
- Track milestones and attempts. Goal checks currently follow per-run
  integration. A future staging branch could validate before release.
- Extend automatic recovery beyond waiting for decisions only after
  recording which operations are safe to retry.
- Expand to multiple independent queues after testing repository conflicts,
  shared budgets and shutdown under load.
