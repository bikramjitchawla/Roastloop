# Roastloop

**Claude builds. Codex reviews. You decide.**

Give Roastloop a goal in a Git repository. It breaks the work into tasks, runs tests and sends blocking review findings back to Claude for another pass. You can pause the queue, run a single task or inspect the exact commit that passed review.

[Run the demo](#run-the-demo) · [Watch the workspace walkthrough (1:03)](docs/workspace.mp4) · [Open the workspace](#local-workspace) · [Read the guardrails](#what-the-script-enforces)

[![Preview of the queue, the owner requiring a fix for empty tuples and the final approval dialog](docs/workspace.gif)](docs/workspace.mp4)

**[Download the captioned walkthrough (MP4, 3.3 MB)](docs/workspace.mp4?raw=true)**

Watch a local run with scripted agents, real Git commits and real tests. Select project context, change the development model, answer a question, settle a disagreement and approve the tested commit. The recording ends at local approval.

| Time | What happens |
| --- | --- |
| 0:00 | Review project knowledge and unlock owner controls |
| 0:12 | Select a model and start the queue |
| 0:22 | Answer the developer’s question about empty inputs |
| 0:36 | Compare the agents’ arguments and require a fix |
| 0:45 | Rerun tests and review, then approve the exact commit |

## The test passed. The bug survived.

The goal is simple. Make `average()` return `0.0` for **any empty sequence**.

1. Claude adds a failing test for `average([])` and fixes the crash with `if numbers == []`. The suite goes green.
2. Codex spots the missing case. An empty tuple isn't equal to an empty list, so `average(())` still divides by zero.
3. Claude switches to `if not numbers` and adds a tuple assertion. Roastloop reruns the tests and checks that removing the fix makes a test fail.
4. Codex checks the revised commit. Roastloop pauses for your decision.

![Roastloop shows which commit passed testing and review, the files that changed and the commands for the owner](docs/run.png)

This example uses scripted agent responses. The local demo creates real Git commits and runs real tests in a temporary repository. Experience with live agents is still limited.

## Run the demo

**In your browser** — [Download the interactive demo](docs/index.html?raw=true) and open the saved `index.html` in a browser. If you see source code, use **Save page as**. Choose **Run loop** or **Step**. Try rejecting the patch, then replay and approve it. This simulation runs offline and never accesses your repository.

**On your machine** — Use Git and Python 3.11 or newer on macOS or Linux. You don't need agent accounts or a container for the demo.

```bash
git clone https://github.com/bikramjitchawla/Roastloop.git
cd Roastloop
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
roastloop board --demo
```

The board opens in your browser. Watch the change go back for a fix and stop at **Ready for you**. Press Ctrl+C in the terminal to close the demo. For a terminal-only run, use `roastloop demo`.

<details>
<summary>Watch the original railway view</summary>

[Watch the original demo (MP4)](docs/board.mp4)

![Recorded sample showing the first patch, review finding, correction and final approval](docs/board.gif)

</details>

**Used it before as claude-codex-loop?** Run `git pull && pip uninstall -y claude-codex-loop && pip install -e .` in your copy. The command is now `roastloop`. Your settings and runs move from `~/.ccloop` to `~/.roastloop` the first time you use it.

## Local workspace

For your own project, sign in to Claude and Codex and set up a container engine for tests. Live runs use your agent accounts and can incur charges. Review your project limits and automatic approval settings before starting.

After installation, run `roastloop` with no arguments. It opens a private local workspace.
Running the same command again reconnects to it. Keep the printed link private.
Anyone with the link and local access can register projects, run setup checks,
build project images and queue work that spends your agent budget.

### Everyday controls

You can manage the loop from the dashboard. If you prefer the terminal,
these are the four entry points shown by `roastloop --help`.

| Command | What it does |
|---|---|
| `roastloop` | Open the workspace |
| `roastloop goal "Add CSV export"` | Plan tasks and queue them for your review |
| `roastloop pause` | Finish this run, then pause. Add `--now` to interrupt it |
| `roastloop resume` | Continue the queue. Add `--one` to run at most one task |

With multiple projects, add `--project NAME` to goal and resume. Pause targets
the active workspace project by default.

### First project

Select **Add a local project**. Enter a short project name, the absolute path
to the root of an existing Git checkout, a local branch and the command
your container should run for tests. Registration creates a new project
folder and never overwrites one. The default image installs Python and
pytest. Review the generated `Containerfile`, `context.md` and `project.toml`
in the folder shown before using the project.

Open **Project setup** and choose **Build test image** when ready.
Building executes your configured Containerfile and may use the network.
**Check setup** runs the same checks as `roastloop doctor`. Sign in to both
agent tools separately. The setup check cannot confirm their login state.

### Owner controls

Run `roastloop` in your own terminal. When the workspace first asks for
an owner code, enter the one printed in that terminal. It expires after
two minutes or one attempt. Run `roastloop` again for a fresh code.
Unlocking lasts 30 minutes in that tab. Use **Lock controls** to end it early.
Keep the workspace URL and code private. Start the workspace yourself.
Roastloop refuses to start a detached worker from a shell marked as Claude
Code or Codex, so that worker cannot leave owner controls locked.

**Any program running as your OS user can bypass pairing and approve a
change.** That includes a separate coding session or tests running with
`isolation = "none"`. A process with access to the workspace URL and write
access to the pairing file can supply its own code. Use container isolation
for agent-written tests. For independent approval, require a separate
reviewer on the remote branch and restrict deployment credentials.

- Open **Review decision** to answer a question or compare both agents’
  arguments. Give a reason and choose **Require fix** or **Dismiss finding**.
- Open **Approve or reject** on a ready run. Review the diff and type the
  first eight characters of the commit to approve. Protected files require
  typing `protected`. If automatic delivery is configured, check the listed
  steps carefully. Confirming starts delivery in the background. During
  quiet hours the push can finish while deployment waits. Follow progress
  on the board. To reject, enter a reason and confirm rejection.
- Pause the worker and open **Models** to change Claude planning, development
  and testing, Codex review, or reasoning effort. Changes apply to new runs.
  Use **Check setup** to check local availability.

### Project knowledge

Registration previews the committed base. For an existing project, open
**Project knowledge**. Expand each section to inspect language counts,
folders, dependencies from small Node and Python manifests, and examples
of test, CI, container, deployment, instruction and protected paths.
These are observations. A Dockerfile alone cannot tell you how production runs.

Pause the worker, select what both agents may see, then choose **Review
selection** and **Confirm selection**. Clear every checkbox and confirm
to remove generated context. The sections live together in
`~/.roastloop/projects/<name>/reviewed-context.json`. Discovery creates
no files in your checkout. Review again when the base commit or project
path rules change.

Existing instructions still apply independently. Roastloop reads the
base commit’s `AGENTS.md` by default. Put your own development rules in
the local project’s `context.md` to share them across roles.

### Run a goal

1. Choose a registered project. Its folder and project name must match.
2. Enter a goal, for example “Return zero for empty averages and cover
   negative numbers and missing values with regression tests”.
3. Select **Plan with Claude and Codex**. This spends agent budget. Claude
   inspects a tested copy of the project and proposes up to 20 tasks.
   Codex checks the scope, order and test criteria. A rejected task sends the
   full proposal back for revision within your configured limits.
4. Expand each reviewed task to see its approach, expected files, prerequisites,
   acceptance criteria and review. A successful plan adds the whole batch to
   the idle queue. You can also use **Write tasks manually** and enter one
   testable outcome per line without spending agent budget on planning.
5. Check the entire queue and select **Start queue**. Close the dialog to
   watch the board. You can close the tab and terminal while the worker runs.
   Keep the computer awake.

Planning requires an existing source reference for every task. It stops on
unresolved review findings, a moved base during planning or exhausted limits.
Use **Cancel planning** to stop a planning pass. Removing a prerequisite
blocks its dependents. Remove or replan them before continuing.

Tasks share the goal and run in order. The worker uses your existing project settings,
including any automatic approvals, pushes or deployments you enabled.
It waits for required decisions and integration before starting the next task.
Use the live workspace for decisions. Manual landing stays in the terminal.
If a task fails or is rejected, review and remove any blocked follow-up tasks
before restarting the workspace queue.

### Control the loop

- **Pause after run** lets the current run finish. During planning it cancels the plan.
- **Stop now** requests an interruption of the active workspace agent or test and pauses the queue. It cannot undo a push or deployment already underway.
- While paused, use **Move to front** to prioritise a pending task. Prerequisites still apply.
- **Run one task** gives control back after one task or at a required decision. Choose **Resume queue** for continuous work.
- **Stop all projects** or `roastloop stop --all` blocks work until you manually remove the global STOP file (normally `~/.roastloop/STOP`). The workspace never clears a STOP file. Use `roastloop stop <run>` for a persistent stop on a specific run.

Only one project queue can run in this workspace at a time.
**Shut down workspace** exits the idle background process. After an
interruption, reopen `roastloop`. If the same audited run is still waiting
for your decision under unchanged settings, the workspace resumes watching
it. For interrupted execution, inspect the run before selecting **Start
queue**. A manual pause persists. The heartbeat shows when the worker last
updated its checkpoint. It does not measure progress inside an agent.
The workspace reads its configuration on startup. Restart it after changing
your shell environment. Logs are under `~/.roastloop/workspace.log`.

<details>
<summary>See the workspace paused after one task</summary>

<img src="docs/queue.png" width="460" alt="Workspace showing one task waiting for approval, a pending task, and controls to resume or run one task">

</details>

### Ask Roastloop

The local command field recognizes a fixed set of questions. It uses queue
and run data without sending your question to an agent. Actions show a
preview and require confirmation. A confirmed plan does use your agents.

| Try typing | Result |
|---|---|
| What are you working on? | Current activity and next steps |
| Why is task 2 blocked? | Task status, prerequisites and decisions |
| Queue | Next eight pending tasks |
| Budget | Today's estimated Claude spending and run count |
| Prioritise task 2 | Move pending work forward if prerequisites allow |
| Plan: handle missing values | Propose a reviewed roadmap |
| Pause | Pause after the current run or cancel planning |
| Stop now | Interrupt active workspace work and pause the queue |
| Run one task | Run at most one task and pause |
| Resume work | Start the selected project's queue |

Pause the worker before changing task order. Limit increases and manual
landing, pushes and deployments still require the terminal.

### Goal checks and automatic follow-ups

For new AI-planned goals, the workspace checks the integrated project after
all tasks land. Open **Goal checks** to see the tested commit, each criterion,
the reviewer's assessment and the matching source line. A verified result
applies to that commit. Codex can misjudge whether a line proves a claim.

If a requirement is missing, Claude proposes one correction and Codex reviews
it. The worker runs an accepted correction before the next goal. It can
change only reviewed files from the original plan. Existing approval,
shipping and budget rules still apply. These checks occur after integration,
so they cannot prevent an earlier push or deployment.

In your project's existing `[work]` section, set `goal_repairs = 2` to allow
two corrections per goal (the default). Use 0 for evaluation alone. The
maximum is 5. Repeated failures of the same criteria or an exhausted limit
produce **needs review**. A failed test suite or unusable reviewer response
stops the worker. Fix the problem and resume the queue to retry the check.
Skipped or rejected work remains incomplete. Manual lists and the standalone
`roastloop work` command keep their existing execution flow.

The separate `roastloop board` and phone views remain read-only.
See [implementation progress](docs/workspace.md) for the current scope.

### What Roastloop remembers

After a goal passes its integrated checks, future plans and runs can reuse
up to three relevant requirements and source excerpts. The board shows
which files and commits supplied the evidence. Both agents receive the
same context. A prior requirement is historical evidence, never an order.

Recall uses the existing local goal records. It skips changed files, missing
approvals, failed audits and evidence from other repositories. Set
`memory = false` under `[work]` in your project settings to disable recall
for new work. The goal history remains available.

### When a task gets stuck

Recognized temporary provider errors trigger a delay before the next
configured retry. The delay starts at one second and doubles up to 16 seconds.
STOP still interrupts the wait. Invalid responses use the normal format
retry. A timed-out test command or a recognized execution failure stops the
run without counting as evidence that a test caught a defect.

When two consecutive verification attempts fail the same way, Claude gets
the current diff and failure log to revise its approach. Codex reviews that
design before another build. This can happen once per run and consumes
existing design, fix and agent budgets. The original test requirements
carry forward. Human decisions and exhausted limits still pause the run.

## Terminal setup for your own project

1. Sign in once: run `claude`, then `codex login`.
2. Install a container engine for the tests. On a Mac: `brew install podman && podman machine init && podman machine start`.
3. Set up the project. This creates `~/.roastloop/projects/myapp/`, outside this repository, so your settings are never published with it:

```bash
roastloop init myapp --repo ~/code/myapp --test "python -m pytest -q"
```

4. Fill in three files there: `project.toml` (private folders, protected files, limits), `context.md` (facts an agent would get wrong from the code alone) and `Containerfile` (what your tests need).
5. Then:

```bash
roastloop image myapp                     # once, and again when dependencies change
roastloop doctor myapp                    # is everything ready?
roastloop start myapp --brief example     # a file in the project's briefs/ folder
```

- The agents use your own Claude and Codex plans or API keys.
- Your own request, without a file: `roastloop start myapp --ask "..." --done "..." --done "..."`.

### Attach reference material

```bash
roastloop start myapp --brief example --attach ~/notes/fees.md --attach https://example.com/api/orders
```

- **Roastloop fetches it, never an agent.** Both agents get the same copy, marked as information and not as instructions. For a web page that is its text.
- **The copy is kept** in the run folder under `attachments/`, and its source and sha256 are in the log. What follows `?` in an address is left out there, because it can hold a key.
- **Refused:** files in private folders (your own checkout and what you list under `private`), files such as `.env` and `*.pem`, anything in which the secret check finds something, addresses that are not https, and addresses inside your own network or computer.
- **Limits:** 5 attachments, 50,000 bytes of text each, 100,000 together. It is part of every call to an agent, so long material costs more.
- **Pages that need a sign-in** cannot be fetched. Save the part that matters as a file.
- An attachment can still try to talk an agent into something. Both are told not to follow it, and everything they do is checked as always, but attach only what you would trust as a source.

## Advanced command reference

Use `roastloop --help-all` to see every command. Existing scripts still work.

| Command | What it does |
|---|---|
| `roastloop suggest <project>` | Let it look for work. You get options |
| `roastloop pick <project> 2 5` / `skip <project> 3` | Put ideas on the to-do list, or turn them down |
| `roastloop todo <project>` | The ideas and the to-do list. `--ask` and `--done` add a task of your own |
| `roastloop work <project> ...` | Work through the to-do list, one task at a time |
| `roastloop status [run]` | All runs, or one run's report |
| `roastloop models <project>` | Show or change the models |
| `roastloop eval` | Measure how well Codex reviews |
| `roastloop board` | Watch the work in your browser |
| `roastloop board --phone` | The same on your phone |
| `roastloop alerts` | A message on your phone when a run is done or needs you |
| `roastloop diff <run>` | The change |
| `roastloop approve <run>` / `reject <run>` | Your decision |
| `roastloop land <run>` | Bring an approved commit into your local branch. Nothing is pushed |
| `roastloop ship <run>` | Push and deploy an approved run, or continue that |
| `roastloop rule <run> C1 fix` (or `drop`) | Settle a finding the agents disagree on |
| `roastloop answer <run> "..."` | Answer a question or give guidance |
| `roastloop extend <run> --calls 6` | Raise a limit for this run only |
| `... --resume` | After `rule`, `answer` or `extend`: continue the run at once |
| `roastloop stop <run>` / `resume <run>` | Stop safely; continue after a stop, crash or decision |
| `roastloop stop --all` | Stop every run, and let none start |
| `roastloop check <run> --commit <id>` | Is this the approved commit? Exit code 0 or 1, for scripts |
| `roastloop audit <run>` | The event log, and whether anything was altered |

- `roastloop stop --all` creates the file `~/.roastloop/STOP`. Delete it to allow runs again. A file with nearly that name, such as `STOP.txt`, stops nothing: `doctor`, `start` and `resume` warn about it.
- "Paused" in `status` and on the board means that a run is not finished and nobody is working on it, for example after you raised a limit. `roastloop resume <run>` continues it.

## Let it find the work

```bash
roastloop suggest myapp          # up to 5 options, nothing is changed
roastloop pick myapp 2 5         # these get done, in this order
roastloop skip myapp 3 --why "we want it like that"
roastloop work myapp             # one after the other
```

1. **Claude looks** for bugs first, then missing tests, then small features that your project itself asks for.
2. **Plain code checks** each idea: the line it quotes must really be in the file it names. Forbidden files, ideas that are too big and repeats are thrown out.
3. **Codex checks** what is left against the code, and throws out what does not hold.
4. **You pick.** Nothing is started that you did not put on the list. What you turn down is not suggested again.
5. **Each task is an ordinary run,** with the same tests, review and approval.

- **One task at a time per project.** The next one has to build on the last, so the list waits for your approval. Small changes that your own rules let pass do not hold it up.
- **Several projects:** `roastloop work myapp other` goes on with one while the other waits for you.
- **Leave it running** in its own terminal. When you have decided something in another one, it goes on by itself. With `--no-wait` it ends instead of waiting.
- **It stops by itself** after two failures in a row, and when you use `roastloop stop` on a run.
- **On your phone:** you get an alert when there are ideas, and the board lists them. Tell Claude which number you want through Remote Control.
- **Without `[ship]` push,** bring each approved change into `base` yourself. The list waits for that.

Settings, in the project's `project.toml`:

```toml
[suggest]
avoid = ["changes to the trading strategy or its limits"]   # in your own words
most = 5

[work]
claude_usd_per_day = 10.0
runs_per_day = 5
```

- **The day's budget** counts everything Claude does for this project that day, also what you start by hand. A task gets at most what the day has left. Codex reports no dollars, so `runs_per_day` is what limits it.
- **`avoid` is a request to both agents,** not a lock. Files that must not change belong in `forbidden`.

## Tests first

Every change of behaviour goes through this. The script checks each point itself:

1. **Claude writes only the tests,** edge cases included. If it touches any other file, that step is thrown away.
2. **They must fail** on today's code. If they pass, they prove nothing and go back. After two tries it asks you.
3. **Claude builds the change,** and all tests must pass.
4. **They must still fail without the change.** So weakening them later does not get through.
5. **The change is taken out again, one place at a time.** If no test notices, that place is named to Codex, which has to judge it, and to you: "11 of 12 changed places are held by a test".

```toml
[tdd]
first = true
places = 12      # how many places are taken out. 0: none
```

- **Skipped** for changes to text (`.md`, `.rst`), and for tasks that only add tests.
- **It costs** one more Claude call, and the tests run up to `places` more times. That part ends after `verify_minutes`.
- **A place that is held is not proven right.** It only means that some test fails without it.
- With more places than `places`, a sample from the whole change is taken, and the rest is counted as not tried.

## Choose the models

| Step | Default | Effort |
|---|---|---|
| Plan and build | Claude Opus 5.6 | medium |
| Both reviews | GPT-6.3 Astra, through Codex | medium |

```bash
roastloop models myapp                                      # shows them and lets you choose
roastloop models myapp --build sonnet --claude-effort low   # changes them directly
roastloop start myapp --brief example --design fable        # for this run only
```

- The list for Codex comes from your own Codex. GPT-6.3 Astra needs a recent one: update Codex if `roastloop doctor` says that it is not offered.

## Work on an existing pull request

```bash
git -C ~/code/myapp fetch && git -C ~/code/myapp switch my-feature   # the pull request's branch, up to date
roastloop start myapp --base my-feature --ask "..." --done "..."
roastloop approve <run>
roastloop land <run>                                                 # brings the approved commit into my-feature
git -C ~/code/myapp push origin my-feature                           # updates the pull request
```

- **`--base` is for that run only.** If it is not the project's own branch, nothing is pushed, deployed or approved by itself, whatever `[ship]` and `[auto]` say.
- **`land` takes only the exact approved commit,** and only as a plain step forward. It refuses if the branch has moved, if your checkout has uncommitted changes, or if the run's records were altered. It never pushes, and prints the command for that.
- **Pushing the branch updates its pull request.** Pushing the run's own `roastloop/...` branch is for a new one.
- **Only use branches that you trust.** An `AGENTS.md` on that branch is given to both agents as the project's rules.

## Push and deploy after your approval

Off by default. Switch it on in the project's `project.toml`:

```toml
[ship]
push = true
deploy = ["./deploy.sh", "203.0.113.7", "~/keys/server.pem"]
quiet = ["Mon-Fri 08:30-16:45"]
timezone = "Asia/Kolkata"
```

Then your one approval sets off the rest. roastloop does it, not an agent:

1. **At the start** it pulls, so that the run works on what is on GitHub.
2. **You approve** the commit. The screen says what will follow.
3. **It pushes** exactly that commit to `base`, and updates your checkout.
4. **It deploys** from a fresh copy of that commit, never from your working folder. In quiet hours it waits.

- If the branch on GitHub has moved meanwhile, it stops. The mix of both was never tested or approved.
- If something newer is on the branch when the wait is over, it does not deploy.
- Your deploy script counts as a protected file: a change to it needs a second yes.
- `roastloop ship <run>` continues after a failure or a stop. Finished parts are not repeated.
- It does not roll back. To undo a change, revert it and ship that.

## Let small changes pass without you

Off by default. You write the rules in the project's `project.toml`:

```toml
[auto]
approve = true
files = ["README.md", "docs/*"]
max_lines = 60
deploy = false
```

A finished change passes by itself only if **all** of this is true. Otherwise it comes to you, with the reason:

- The tests passed and Codex approved it, on that exact commit.
- It only touches files on your list. New tests, and tests that only gain lines, are fine too, unless a line can switch a test off.
- No protected file, no deleted file, nothing that can be run as a program, and not above `max_lines`.
- Claude and Codex did not argue about it.

- With `[ship]` on, such a change is pushed by itself. It is deployed by itself only with `deploy = true`.
- The log and the board say whether you or your rules approved a change.
- **What you give up:** nobody but the two agents has read such a change. Keep the list to files that cannot do harm.

## Measure the reviewer

Tests show that the loop works. An eval shows how good the review in it is. Try it before you let changes pass without you.

```bash
roastloop eval --check              # free: are the cases themselves right?
roastloop eval                      # 24 reviews, on your Codex plan
roastloop eval --codex-effort high  # the same with more effort, to compare
roastloop eval --history
```

- **12 changes, each in two versions:** one done right, one with a planted bug (a stop on the wrong side, a payment booked twice, a weakened test, ...). The project's own tests pass on both, so only the review can tell them apart.
- **The right answer is proven, not judged:** a hidden test passes on the good version and fails on the broken one.
- **You get** how many broken changes were caught, how many for the right reason, how many good ones were blocked, and what was missed.
- **It is the real review step** of the loop, with the same prompt and sandbox. Codex can read neither the answers nor earlier results.
- **On the board,** "Evals" shows the progress of a running one, results side by side, and what Codex said about each change, with missed bugs and false alarms first.
- **To see what new reviewer instructions do,** run it before and after, with the same model. On the board and in `--history`, such results are marked "other instructions".
- **24 reviews give a rough picture.** The score comes with its range. Use `--trials 3 --max-reviews 72` for a better one.
- **Your own cases** say more than these. Copy the shape of a folder in `roastloop/eval_cases/`, start from bugs that really got through, and run `roastloop eval --cases <folder>`.
- The cases are small and public. A good score here does not prove that large changes are reviewed as well.

The design follows advice collected in [awesome-evals](https://github.com/benchflow-ai/awesome-evals): balanced cases, a pass or a fail instead of points, a clean start for every try, and reading what was missed.

## Watch it work

```bash
roastloop board           # your runs
roastloop board --demo    # a sample run, free and offline
```

- **Engineering loop** shows the current stage in orange. Select a stage to replay its latest recorded event. This never starts another agent call. **Back to now** restores the current view and any pending decision.
- **Claude and Codex** show who is working and the most recent event from each agent. The activity log follows new events until you scroll up.
- **Queued tasks** previews up to four pending items. Select one to open the full list. On a phone, expand **Tasks and runs** first.
- **Railway view** opens by default. The locomotive carries the current commit. A review that calls for another fix sends it around the return track. Collapse the view for a compact dashboard or use your system’s reduced motion setting to skip travel. A red flag is a problem that is still open. A signal turns green when that check has passed.
- **The gate at the end is yours.** It lifts only when you approve.
- **Replay** plays a run again from the start. Below it: what happened, what the agents said to each other, the change, the plan and the limits used.
- **When it is your turn,** a sheet shows the checks, the files and what to look out for. When the agents disagree, you see both sides next to each other.
- **It only shows.** It answers this computer only, needs the key in the address it prints, and has nothing that changes a run. Decide in the local workspace or terminal.
- **On your phone** it works too, if you ask for it: see below.

## From your phone

The work stays on your computer, which has to be awake and online. On a Mac, `caffeinate -i` in front of a command stops it from dozing off, but not when you close the lid.

### Get a message when it needs you

```bash
roastloop alerts          # asks: ntfy or telegram? Then it sends a test message
roastloop alerts --off
```

- **You get one** when a run is ready, needs a decision, has failed, or was pushed or deployed.
- **What is sent:** the project's name, the title you gave the run, one fixed sentence, and the run's id. No code, no file names, nothing an agent wrote.
- **It passes through ntfy's or Telegram's servers.** With ntfy, the topic name is the password. Leave anything private out of the titles.

### Watch the board

1. Install [Tailscale](https://tailscale.com/download) on the computer and the phone, and sign in to the same account on both.
2. Run `roastloop board --phone` and scan the code. The first time, Tailscale may ask you to switch on HTTPS and gives you an address for that.
3. Bookmark the page. It works again whenever `roastloop board --phone` is running.

- **Nothing is opened to the internet.** Tailscale connects your own devices. The board still listens on this computer only.
- **Two locks:** Tailscale must say that the device is signed in as you, and the page must know the key from the code.
- **Lost your phone?** Remove it in Tailscale, and run `roastloop board --phone --new-key`.
- With HTTPS on, your computer's Tailscale name appears in a public list of certificates. Rename it first if the name says too much.

### Start runs and ask questions

[Claude Code's Remote Control](https://code.claude.com/docs/en/remote-control) lets you use a Claude session on your computer from the Claude app. It needs a paid Claude plan.

```bash
cd ~/roastloop && caffeinate -i claude remote-control --name roastloop
```

Then ask it, for example: *Run this in the background and tell me when it needs me: `source .venv/bin/activate && roastloop start myapp --ask "..." --done "..."`*

### Approve

The phone board stays read-only. Use an SSH app on the phone to open a real terminal on the computer (through Tailscale, with Remote Login switched on in the Mac's settings), then `roastloop approve <run>`. That app opens your whole computer, so lock it with your fingerprint or face.

## What the script enforces

- **Your checkout is only read while a run works.** Agents work in a private copy without any `.git`. After an approval, only `roastloop land` and `[ship]` move your branch, always to that exact commit.
- **Claude has no shell.** It can read, search and, in the build step, edit files in that copy.
- **Codex is in its read-only sandbox,** without web search.
- **Neither agent can read your private folders:** your own checkout, `~/.ssh`, `~/.aws`, `~/.claude` and the like (the full list is `ALWAYS` in `roastloop/private.py`), Roastloop’s phone key, alert token, workspace URL and pairing file, plus what you list under `private`. For Codex the operating system refuses it, whatever program tries.
- **That is tried before any agent starts,** at every start and resume, by asking your own Codex to read a private file. If the read works, nothing starts.
- **A change that adds a password, key or token is thrown away** and waits for you. The report names the file, line and kind, never the value.
- **Neither agent loads your MCP servers, hooks or personal settings,** so no broker or cloud tools.
- **Both agents get the same instructions,** taken from the base commit. Claude cannot rewrite the rules that Codex reviews by.
- **Tests run on a clean copy of one exact commit,** in a container without network or credentials. What an agent says about tests is never used.
- **Codex's approval counts only** when nothing blocking is open on the same commit that passed the tests.
- **A finding that Claude disputes and Codex keeps open goes to you,** with both sides.
- **You get one commit,** however many rounds it took. The rounds are folded together before the last tests and review, never after, so the commit you approve is the very one that was tested and reviewed. Every round stays in the run folder: its diff under `steps/`, and its commit under `refs/roastloop/rounds/` in `repo.git`.
- **The commit message is about the change only.** What Claude says about itself or about test runs is taken out of it and put in the report.
- **Codex blocks what can really happen,** in your project or with realistic input. Security problems with untrusted input, lost data and wrong amounts of money always block. Purely theoretical cases are only noted.
- **Commits are in your name,** the one in your git settings (`git config user.name`). The message names the run, and the run's log says which agent did what.
- **An approval is for one commit id.** Type the requested commit prefix in the terminal or paired local workspace. The CLI checks for known agent environment markers before issuing a pairing code.
- **Protected files** are pointed out and need a second yes. **Forbidden files** (`.env`, keys, agent settings, anything you list) are thrown away.
- **Limits:** rounds, calls, minutes and Claude dollars. The size of a change is not limited, unless you set `diff_lines` under `[limits]`: then a bigger one waits for you.
- **Delivery requires a recorded approval** from the owner controls, CLI or configured approval rules. Automatic delivery is opt-in.

## What this does not protect against

- **Codex can still read files outside the project that are not in a private folder.** It cannot write them or go online, but what it reads can end up in its prompt. List every folder that holds something private, and keep important keys off this computer.
- **The secret check knows common formats only.** It misses others, and it does not look at what was in the project before the change.
- **Programs running under your account can bypass terminal checks and browser pairing.** See [Owner controls](#owner-controls) before enabling automatic delivery.
- **The log shows tampering, it does not prevent it.** Whoever can rewrite the whole run folder can rebuild it.
- **Whoever holds your unlocked phone can read the board** while `roastloop board --phone` is running: titles, plans and changes. They cannot decide anything with it.
- **`isolation = "none"` runs agent-written code as you.** Use it only for the demo.
- **Claude's dollar figure is Claude Code's own estimate.** Codex reports tokens only.
- **A squash merge makes a new commit,** which `roastloop check` will not recognise. Use a merge commit, and check the approved commit itself.

## Where things are

- `~/.roastloop/runs/<project>/<run>/`
  - `report.md`: one page to decide from
  - `events.jsonl`: everything that happened, as a hash chain
  - `steps/`: every prompt, answer, diff and test log
- `~/.roastloop/todo/<project>.json`: the ideas and tasks
- `~/.roastloop/projects/<name>/`: settings, the context both agents share, and briefs
- `roastloop/roles/`: what each role is told
- `roastloop/controller.py`: the referee
- `roastloop/attach.py`: reference material, and what may not be attached
- `roastloop/tdd.py`: the proof that the tests are worth something
- `roastloop/suggest.py`, `roastloop/todo.py`: finding work, and the to-do list
- `roastloop/board.py`, `roastloop/board_page/`: the board
- `roastloop/phone.py`, `roastloop/alerts.py`: the way in for your phone, and the messages to it

## Shared instructions

- If the project has an `AGENTS.md`, both agents get it, together with your `context.md`.

## Not built yet

1. Starting a run from a failed check or a pull request
2. Owner-curated project lessons beyond automatic recall of verified goal evidence
3. An MCP server to start runs and read results (never to approve)
4. Looking for work on a schedule
5. Approving from the phone's board, with a fingerprint

## Development

- `pip install -e '.[dev]' && python -m pytest -q`
- No dependencies outside Python's standard library, apart from pytest for the tests.

## Licence

- Copyright 2026 Bikramjit Chawla.
- Use it under either the [MIT licence](LICENSE-MIT) or the [Apache License 2.0](LICENSE-APACHE), whichever you prefer.
- Unless you say otherwise, anything you contribute is offered under both, with no extra terms.
