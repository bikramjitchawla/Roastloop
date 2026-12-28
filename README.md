# claude-codex-loop

One complete, auditable loop: **Claude builds, Codex reviews, a plain script referees, and you approve one exact commit.**

A small framework for using two coding agents on your own repositories without handing over control. Early version: the loop works end to end with stand-in agents, and has had little use with the real ones yet.

```
tests pass today? -> design (Claude) -> design review (Codex) -> build (Claude) -> tests (script) -> review (Codex) -> you
                          ^___________________|                     ^__________________|__________________|
```

## Try it (free, no accounts)

```bash
git clone https://github.com/bikramjitchawla/claude-codex-loop. claude-codex-loop && cd claude-codex-loop
python3 -m venv .venv && source .venv/bin/activate      # Python 3.11 or newer
pip install -e .
ccloop demo
```

The demo uses stand-in agents with fixed answers on a throwaway project. The commits, test runs and checks are real.

## Use it on your project

1. Sign in once: run `claude`, then `codex login`.
2. Install a container engine for the tests. On a Mac: `brew install podman && podman machine init && podman machine start`.
3. Set up the project. This creates `~/.ccloop/projects/myapp/`, outside this repository, so your settings are never published with it:

```bash
ccloop init myapp --repo ~/code/myapp --test "python -m pytest -q"
```

4. Fill in three files there: `project.toml` (private folders, protected files, limits), `context.md` (facts an agent would get wrong from the code alone) and `Containerfile` (what your tests need).
5. Then:

```bash
ccloop image myapp                     # once, and again when dependencies change
ccloop doctor myapp                    # is everything ready?
ccloop start myapp --brief example     # a file in the project's briefs/ folder
```

- The agents use your own Claude and Codex plans or API keys.
- Your own request, without a file: `ccloop start myapp --ask "..." --done "..." --done "..."`.

## Commands

| Command | What it does |
|---|---|
| `ccloop status [run]` | All runs, or one run's report |
| `ccloop models <project>` | Show or change the models |
| `ccloop board` | Watch the work in your browser |
| `ccloop diff <run>` | The change |
| `ccloop approve <run>` / `reject <run>` | Your decision |
| `ccloop rule <run> C1 fix` (or `drop`) | Settle a finding the agents disagree on |
| `ccloop answer <run> "..."` | Answer a question or give guidance |
| `ccloop extend <run> --calls 6` | Raise a limit for this run only |
| `ccloop stop <run>` / `resume <run>` | Stop safely; continue after a stop, crash or decision |
| `ccloop check <run> --commit <id>` | Is this the approved commit? Exit code 0 or 1, for scripts |
| `ccloop audit <run>` | The event log, and whether anything was altered |

- `touch ~/.ccloop/STOP` stops every run. Delete the file to allow them again.

## Choose the models

| Step | Default | Effort |
|---|---|---|
| Plan and build | Claude Opus 5.6 | medium |
| Both reviews | GPT-6.3 Astra, through Codex | medium |

```bash
ccloop models myapp                                      # shows them and lets you choose
ccloop models myapp --build sonnet --claude-effort low   # changes them directly
ccloop start myapp --brief example --design fable        # for this run only
```

- The list for Codex comes from your own Codex. GPT-6.3 Astra needs a recent one: update Codex if `ccloop doctor` says that it is not offered.

## Watch it work

```bash
ccloop board           # your runs
ccloop board --demo    # a sample run, free and offline
```

![The board: a small railway with a station for each step. The change rides a wagon from the first tests to your gate, and back round a loop when something has to be fixed.](docs/board.png)

- **The wagon is the change.** A red flag is a problem that is still open. A signal turns green when that check has passed.
- **The gate at the end is yours.** It lifts only when you approve, and the track ends there: nothing is merged or deployed.
- **Replay** plays a run again from the start. Below it: what happened, what the agents said to each other, the change, the plan and the limits used.
- **When it is your turn,** a sheet shows the checks, the files and what to look out for. When the agents disagree, you see both sides next to each other.
- **It only shows.** It answers this computer only, needs the key in the address it prints, and has nothing that changes a run. You decide in the terminal.

## What the script enforces

- **Your checkout is only read.** Agents work in a private copy without any `.git`.
- **Claude has no shell.** It can read, search and, in the build step, edit files in that copy.
- **Codex is in its read-only sandbox,** without web search.
- **Neither agent can read your private folders:** your own checkout, `~/.ssh`, `~/.aws`, `~/.claude` and the like (the full list is `ALWAYS` in `ccloop/private.py`), plus what you list under `private`. For Codex the operating system refuses it, whatever program tries.
- **That is tried before any agent starts,** at every start and resume, by asking your own Codex to read a private file. If the read works, nothing starts.
- **A change that adds a password, key or token is thrown away** and waits for you. The report names the file, line and kind, never the value.
- **Neither agent loads your MCP servers, hooks or personal settings,** so no broker or cloud tools.
- **Both agents get the same instructions,** taken from the base commit. Claude cannot rewrite the rules that Codex reviews by.
- **Tests run on a clean copy of one exact commit,** in a container without network or credentials. What an agent says about tests is never used.
- **Codex's approval counts only** when nothing blocking is open on the same commit that passed the tests.
- **A finding that Claude disputes and Codex keeps open goes to you,** with both sides.
- **Commits are in your name,** the one in your git settings (`git config user.name`). The message names the run, and the run's log says which agent did what.
- **Your approval is for one commit id.** It needs a terminal and the commit typed in, and is refused inside Claude Code or Codex.
- **Protected files** are pointed out and need a second yes. **Forbidden files** (`.env`, keys, agent settings, anything you list) are thrown away.
- **Limits:** rounds, calls, minutes, Claude dollars and size of the change.
- **It never merges, pushes or deploys.**

## What this does not protect against

- **Codex can still read files outside the project that are not in a private folder.** It cannot write them or go online, but what it reads can end up in its prompt. List every folder that holds something private, and keep important keys off this computer.
- **The secret check knows common formats only.** It misses others, and it does not look at what was in the project before the change.
- **The terminal check is a speed bump.** A program running as you could imitate a person. Branch protection on GitHub is the stronger gate (for a private repository it needs a paid GitHub plan).
- **The log shows tampering, it does not prevent it.** Whoever can rewrite the whole run folder can rebuild it.
- **`isolation = "none"` runs agent-written code as you.** Use it only for the demo.
- **Claude's dollar figure is Claude Code's own estimate.** Codex reports tokens only.
- **A squash merge makes a new commit,** which `ccloop check` will not recognise. Use a merge commit, and check the approved commit itself.

## Where things are

- `~/.ccloop/runs/<project>/<run>/`
  - `report.md`: one page to decide from
  - `events.jsonl`: everything that happened, as a hash chain
  - `steps/`: every prompt, answer, diff and test log
- `~/.ccloop/projects/<name>/`: settings, the context both agents share, and briefs
- `ccloop/roles/`: what each role is told
- `ccloop/controller.py`: the referee
- `ccloop/board.py`, `ccloop/board_page/`: the board

## Shared instructions

- If the project has an `AGENTS.md`, both agents get it, together with your `context.md`.

## Not built yet

1. Starting a run from a failed check or a pull request
2. Lessons that carry over between runs, each with proof and approved by you
3. An MCP server to start runs and read results (never to approve)
4. Scheduled scans for bugs, tests and docs

## Development

- `pip install -e '.[dev]' && python -m pytest -q`
- No dependencies outside Python's standard library, apart from pytest for the tests.

## Licence

- Copyright 2026 Bikramjit Chawla.
- Use it under either the [MIT licence](LICENSE-MIT) or the [Apache License 2.0](LICENSE-APACHE), whichever you prefer.
- Unless you say otherwise, anything you contribute is offered under both, with no extra terms.
