# Using doforme

[Antigravity CLI](ANTIGRAVITY.md), which is experimental, supports the same front door and twelve public command names and
gated workflow through its native package. Guided usage is shared; runtime-specific
installation, command receipts, the turn limit (counted in tool calls) and the unenforced
dollar cap are in that guide.
The advanced manual-report examples below describe Claude Code; native advanced
execution uses the shared host with `--runtime antigravity`.

For everyday use, type `/doforme` with an issue, for example `/doforme #3` or
`/doforme BUG-301`. It picks the matching guided command: an issue alone runs
`/doforme:endtoend`, and a first word such as `init`, `analyze`, `fix` or `status`
runs that command (`/doforme analyze BUG-301` is `/doforme:analyze BUG-301`).
Without input it offers a short menu. The front door adds no permission of its own.
See [guided short commands](GUIDED-USAGE.md): `/doforme:init`,
`/doforme:analyze BUG-301`, then `/doforme:fix BUG-301` after planning. That mode
saves reports automatically and guides scope approval. Doctor without input is
repository-level; status without an ID lists saved runs. `/doforme:version` and
`/doforme:update` (also `/doforme --version` and `/doforme --update`): version
reports the installed version, and update installs a newer one after one yes,
then asks you to run `/reload-plugins`. Ticket selection
prioritizes GitHub origin with explicit source labels.

The following sections describe **advanced mode** with explicit reports/inputs/paths.
Advanced manual reports are returned in chat and not automatically saved. Stage
workers use separate contexts; short-command coordinators stay in the main session
to receive user answers. Commands are listed in the [generated reference](REFERENCE.md).

## Main workflow

1. Inspect/configure the repository with init.
2. Supply issue content, requirement sources, and applicable AC.
3. Check local prerequisites with doctor.
4. Run analyze → plan → fix → test → review → pr manually or through the runner.
5. Review the draft/evidence; business acceptance and publication are separate.

Complete means a stage met its contract, not that an issue is resolved. Passing
tests apply to tested scope/AC. Business acceptance remains not_evaluated and
resolution_status not_established.

## Set up once per repository

```text
/doforme:init --inspect
/doforme:init --write
```

The first command writes nothing. The second creates two onboarding drafts without
overwriting existing files. Fill `.doforme/requirements.md` with actual evidence:
business-document excerpts, Jira tickets, Figma annotations/designs, or repository
specifications, locators/versions, applicable scope, and owner AC confirmation.
A URL alone is not content; scope approval is not implementation acceptance.

Do not assume one source always overrides another. Material conflicts require
the requirement owner's decision. Figma visual validation cannot be claimed from
text alone. See the [source example](requirement-input.example.md).

`.doforme/repository.json` holds requirement paths, default test commands, temporary
artifacts, and timeout/turn/cost caps. Add direct commands after reading the invoked
test/code/configuration. A profile grants no fix/test permission. Review and commit
setup before a workflow requiring a clean baseline.

Test commands must start a runner on the repository's allowlist. The optional
`test_runners` list in `.doforme/repository.json` names those runners for that
repository; issue input cannot add to it. Without the field, the defaults are
`python3 -m unittest`, `python -m unittest`, `python3 -m pytest`, `python -m pytest`,
`pytest`, `node --test`, `go test` and `cargo test`. A command matches when it
starts with a listed runner's words; Python interpreter flags such as `-B`, `-W`
or `-X` may come before `-m`. To use another runner, add it after review, for
example:

```json
"test_runners": ["make test", "./run_tests", "uv run pytest", "python3 test_probe.py"]
```

An entry that starts another program (`uv run`, `poetry run`, `pnpm exec`,
`bundle exec` and similar) must name that program, so `uv run pytest` is accepted
and `uv run` alone is not. A path in an entry must stay inside the repository.

## Android, iOS and other build tools

Gradle, Maven, SwiftPM and xcodebuild write build output inside the repository
(`build/`, `.gradle/`, `.build/`, `DerivedData/` and similar). Fix and Test stop
when any file outside the reviewed scope changes, so name those folders in the
optional `build_output_dirs` list of `.doforme/repository.json`:

```json
"test_runners": ["./gradlew"],
"build_output_dirs": ["build", ".gradle", ".kotlin"]
```

A plain name such as `build` matches a folder with that name at any depth, so
`app/build` and `library/build` are covered. An entry with a slash, such as
`app/build`, matches only that folder. doforme skips these folders when it
compares the repository before and after a stage, and reads the list only from
the profile in the last commit, so a worker cannot add a folder during a run.
Commit the profile before the first run: a folder listed in a saved but
uncommitted profile is still checked. When a symlink or too many files stop a
run, the message names the path or the largest folders, and says when the path
sits in a build folder that the committed profile does not list.

A symlink that Git tracks, such as `AGENTS.md` pointing to `CLAUDE.md` or a
`docs` link to a shared folder, does not stop a run when its target is a relative
path that stays inside the repository. doforme records the link by its target
and never follows it: the file or folder it points to is compared at its own
path, so a stage that edits `CLAUDE.md` through `AGENTS.md` shows as a change to
`CLAUDE.md`, and a stage that changes where a link points is a change outside the
edit scope. Name the real file, not the link, in `edit_paths`. A run still stops
on a symlink that Git does not track (or tracks as a regular file), an absolute
target, a target outside the repository (also through another link), a link to
the repository root, and a link into `.git` or to a credential name such as
`.env`; the message names the link and its target.

The setup preview fills in what you left out for the build tool a reviewed test
command uses, and lists it under `from_build_suggestions`: the runner (for
example `swift test`), its build folders, and for builds that compile a
600-second stage time and a $3 cap per stage. A Gradle build whose settings file
includes two or more projects gets 1200 seconds instead, because a Fix there may
compile and test more than one module. So does a Swift package whose
`Package.swift` declares a remote dependency (`.package(url:` or `.package(id:`),
which a stage may fetch and compile too, and an Xcode project, whose test run
builds the app and boots a simulator. Review them before you save.
When inspect finds more than one build tool that can run the tests, such as a
Swift package and an Xcode project, it returns `build_tool_choice` (under
`onboarding` in the guided helper's `inspect`) with each tool's example command,
and `/doforme:init` asks which one runs the tests before it proposes a command:
`swift test` runs the package tests on the Mac, `xcodebuild test` on the
destination it names, such as an iOS Simulator. The setup preview lists under
`other_build_tools` each suggested tool that no reviewed command uses.
It refuses a listed folder that holds tracked files, a symlinked folder, `.git`,
`.doforme` and protected names such as `.env`. At most 20 folders may be listed.
`/doforme:init` suggests runners, folders and a command when it finds these tools,
and leaves out a suggested folder name that already holds tracked files (some
packages commit `.swiftpm/`), reporting it in `tracked_dirs_left_out`:

| Build tool | Runner | build_output_dirs | Example test command |
| --- | --- | --- | --- |
| Gradle (Android, Kotlin, Java) | `./gradlew` | `build`, `.gradle`, `.kotlin` | `./gradlew test --offline --no-daemon` |
| Maven | `./mvnw` | `target` | `./mvnw -o test` |
| Swift Package Manager | `swift test` | `.build`, `.swiftpm` | `swift test` |
| Xcode project | `xcodebuild test` | `DerivedData`, `build` | `xcodebuild test -project App.xcodeproj -scheme App -destination 'platform=iOS Simulator,name=<device>' -derivedDataPath DerivedData` |
| Cargo | `cargo test` | `target` | `cargo test` |

Run the build once yourself before a workflow, so dependencies are already
downloaded: `--offline` keeps Gradle from fetching during a stage, and
`--no-daemon` avoids a background process outliving the stage. Init's Gradle
and Maven suggestions list `warm_up`, the same commands without the offline
option, and the setup and scope previews list `warm_up_first` for every reviewed
test command that keeps Gradle, Maven or Cargo offline. Run each once with network
access; doforme never runs them. When a stage's latest run of a test command
stops because a dependency is not in the local cache (Gradle "No cached version
... available for offline mode", Maven "has not been downloaded from it before",
Cargo "--offline was specified", Go "GOPROXY=off"), the run is blocked with
`setup_problem: offline_cache` and a reason that names the warm-up command. Such
a run is never red evidence, the stage's attempt is given back, and a `recover`
of the files it left changed does not count toward the two recoveries; after the
warm-up, run the stage again with `--retry`. Android
instrumented tests (`connectedAndroidTest`) need a device or emulator; prefer
JVM unit tests such as `./gradlew :library:testDebugUnitTest --offline --no-daemon`.

For an Xcode build, init names the one top-level workspace (CocoaPods writes one
beside the project) or else the one project as `-workspace` or `-project`, and
fills in `-scheme` when the repository commits exactly one shared scheme
(`xcshareddata/xcschemes`). Otherwise the suggestion lists the `containers` or
`schemes` it found and keeps `<Scheme>`; replace `<device>` with a simulator from
`xcrun simctl list devices available`. SwiftPM and Xcode suggestions list
`warm_up` too: `swift build --build-tests`, or the same xcodebuild command with
`build-for-testing` in place of `test`. The setup and scope previews list it under
`warm_up_first` for every reviewed `swift test` or `xcodebuild test` command. Run
it once before the first run, and again after dependencies change, so a stage
does not spend its time fetching and compiling dependencies; doforme never runs
it. Name a test with `swift test --filter <Target or Case>` or
`-only-testing:<Target>/<Class>` to keep each run short. When a package with
remote dependencies does not commit `Package.resolved`, init says to run `swift
package resolve` and commit it first.

A filter can pass review and still select no test: `-only-testing` takes the
test class, which is not always the file name, and xcodebuild reports TEST
SUCCEEDED with no test run when nothing matches. So `/doforme:init` offers to try
the reviewed test commands once before it saves setup. The helper call is
`probe --repo <root> --data-json <the setup data>`; without `--confirm` it runs
nothing and lists each command, its time limit (the stage's `timeout_seconds`),
the `warm_up_first` commands to run before it, and `filter_notes` for an Xcode
`-only-testing` class or a Gradle `--tests` filter that no tracked test file
declares (for Xcode, with the classes the file of that name declares and the
corrected filter). With the preview's digest as `--confirm` it runs each command
once, without a shell, in the repository, saves the whole output outside the
repository, and reports for each an `outcome`, `tests_executed` (the largest
count the runner printed, read the same way Fix and Test read it) and
`count_line`, the line that holds it: `ran_tests` (failing tests count as tests that ran),
`no_tests_selected`, `did_not_start`, `offline_cache`, `timed_out` or
`count_unknown` (the output holds no count doforme reads). It lists paths the
runs left in the checkout, which belong in `build_output_dirs` or must be removed
before a clean-tree run. The probe edits no source, needs the owner's yes and is
never a stage.

iOS and macOS builds need a Mac with Xcode; `swift test` also runs on Linux for
packages that do not import Apple-only frameworks. `swift test` creates
`Package.resolved` when it is missing, which counts as a change: commit it first
or list it in `artifact_paths`. Without `-derivedDataPath`, xcodebuild writes to
`~/Library/Developer/Xcode/DerivedData`, outside the repository. CocoaPods
projects need `pod install` run by you beforehand; `Pods/` must then be either
committed or ignored, and test commands must not run `pod install`.

### Git worktrees and files other tools write

doforme compares every file in the checkout, ignored files included, before and
after each stage, so a change to `local.properties` or `.env` is never missed.
A tool that writes into the checkout during a run, such as another Claude Code
plugin keeping logs in `.remember/`, therefore stops the run. The error names the
changed files. Either list that folder in `build_output_dirs` and commit the
profile, or run doforme in a separate git worktree that the other tool does not
use:

```
git worktree add ../my-repo-123 -b fix/123 fix/123-base
cp local.properties ../my-repo-123/   # ignored files are not copied
```

In a worktree `.git` is a small pointer file. Workers may read it, the
worktree's own `HEAD` and the shared refs, as they may read `.git/HEAD` and
`.git/refs/` in a normal checkout; every other Git file stays refused. The
worktree has the same `origin`, so a GitHub issue still resolves.

Workers do not need to read `.git` at all: the host verifies the repository and
HEAD before each stage and passes them in the stage input. On Claude Code the
path guard refuses, at the call, every repository path the stage audit refuses
afterwards: `.git` apart from `HEAD` and `refs/`, `.github`, `.claude`, `.agents`,
`.codex`, and names with characters such as `[`, `]`, `*` or `:`. For a Read,
Glob or Grep of such a path the refusal tells the worker that it does not stop
the stage, and the stage goes on without that call instead of failing after the
worker finished. A credential name, a path outside the repository and the
plugin's skills, or an edit of a protected path still stops the stage. On
Antigravity the guard already refused these paths at the call, and any refusal
there still stops the worker.

In Fix on Claude Code, an edit the stage audit would refuse is refused at the
call the same way: an edit of a file outside the approved edit paths, an edit
with a tool other than Edit or Write, and a source edit before the red test run
(the order guard). The refusal names the file, tells the worker that it does not
stop the stage, and the worker goes on without that edit; if the plan needs a
change outside the edit paths, Fix finishes blocked and names the path. Before,
such a refusal stopped Fix at once and left its partial edits for recovery. A
change outside the approved paths that does land still fails the stage, because
the host compares the files after the stage, and an edit the path guard refuses
(a credential name, a protected path, a path outside the repository) still stops
it.

When a test command prints more than Claude Code shows inline (a Gradle run
often does), Claude Code saves the whole output under its configuration folder
(`~/.claude/projects/.../tool-results/`) or leaves it in the command's own output
file under its temp folder (`/tmp/claude-<uid>/<project>/<session>/tasks/<id>.output`),
and shows a short note naming that file. A worker may read or search (Grep) that
file only when an earlier result in the same stage named it, and a temp output
file only when it belongs to the worker's own session; the red-before and
green-after evidence is judged from the saved output. When the audit refuses a
read or search, the reason names the tool and the path.

Claude Code does not always save that file: a failing command with a long output
can come back cut in the middle with nothing saved, which hides the names of the
failing tests. So in Fix and Test doforme runs each authorized test command
itself. The worker still types the authorized command, and a doforme hook
(`scripts/test_output.py`) sends it on to doforme's runner, which runs it in the
repository without a shell, saves its whole output to a new file in the stage's
private folder and exits with the command's exit status. A short output is shown
whole. A long one shows its start, the lines between that name failures or
errors, and its end, with a line starting `doforme saved output:` before and
after that names the saved file; the worker may Read or Grep that file and
nothing else in the folder, and the host judges the red and green runs from the
whole saved output. The files go when the stage ends, but the stage trace
(`fix.trace.json`, `test.trace.json`) keeps the last 200,000 characters of each
run. Workers also run with `BASH_MAX_OUTPUT_LENGTH=100000`, which widens what
Claude Code shows inline for any command the runner does not take. The worker is
told never to look for saved output elsewhere, such as `~/.claude`: the path
guard refuses that read and the stage stops.

Workers run with Claude Code's background tasks turned off
(`CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1`) and with a shell command timeout equal
to the stage's `timeout_seconds`, so a slow test suite finishes in the foreground
and its result is in the trace. Without this, Claude Code moves a command that
runs longer than two minutes to the background, and the run's result never
reaches the trace. If a test command's latest run was still moved to the
background, the host does not count it as a red or a green run, and the stage
fails with a reason that says so.

The earlier denylist still applies to every command and every program a runner
starts: shells and command wrappers (`env`, `timeout`, `nice`, `xargs`, `find`,
`busybox` and similar), inline code such as `python3 -c`, `node -e`, `perl -e` or
`python3 -m timeit`, network/install tools, `docker`, `podman`, `nix-shell`,
`ipython`, download subcommands (`pnpm dlx`, `yarn dlx`, `bun x`, `cargo install`)
and pytest plugins loaded by name with `-p` (`-p no:name` stays allowed) are
rejected, whatever their case or version suffix. Leading assignments are limited
to a fixed list (`CI`, `ENVIRONMENT`, `NODE_ENV`, `TZ`, `LANG`,
`PYTHONDONTWRITEBYTECODE`, `PYTHONHASHSEED` and a few others); `PATH`,
`PYTHONPATH`, `NODE_PATH` and loader variables are refused. No argument or value
may name an absolute path, a home path (`~`), a parent directory (`..`) or a URL.

Claude Code workers also run a PreToolUse hook (`scripts/claude_path_guard.py`)
that refuses Read, Glob, Grep, Edit and Write calls naming a credential file in
any case or Unicode form, in addition to Claude Code's own deny rules. The hook
also keeps these tools inside the target repository and the doforme plugin
folder, after following symlinks, so a worker cannot open a credential that no
name list covers, such as `~/.claude/.credentials.json` or `~/.config/gh/hosts.yml`.
Claude Code's own folder for oversized tool output, and the worker session's own
command-output files in Claude Code's temp folder, stay readable with Read and
Grep only; Edit, Write and Glob there are refused. Scope and requirement paths are
compared case- and Unicode-insensitively, so `.ENV` or `.Ssh` count as the
protected names; private SSH keys, `.netrc`, `.kube`, `.docker`, `.gnupg`,
`.git-credentials`, `.pgpass` and key stores are refused like `.env`.

## Prepare per-issue input

Source text exports can be bundled with hashes/provenance using [source snapshots](SOURCES.md).
This tool reads explicitly selected local exports; it grants no authority and
fetches no live remote documents.

Save input outside the target checkout, for example `/absolute/inputs/bug-123.json`:

```json
{
  "issue_ref": "BUG-123",
  "issue_text": "The final page skips an item. Expected [5], observed [] for the input described in the requirement source.",
  "edit_paths": ["pagination.py", "test_pagination.py"],
  "test_commands": ["PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_pagination"],
  "artifact_paths": []
}
```

This uses the pagination fixture, not universal scope. Choose paths/runners
appropriate to your repository. Issue input may add requirement sources, select
specific commands, and lower caps. It cannot remove profile sources or raise caps.

```text
/doforme:doctor --input /absolute/inputs/bug-123.json --profile .doforme/repository.json --output /absolute/runs/bug-123
```

Run output must not exist, must have an existing parent, and must be outside both
target and plugin checkouts. Doctor does not create it. local_preflight passed
is a local technical check only; requirement content/authority and AC remain
unevaluated. See [doctor](PREFLIGHT.md).

To inspect effective configuration without models/tests/checkpoints:

```bash
python3 /absolute/doforme/scripts/run_workflow.py --repo /absolute/target --profile .doforme/repository.json --input /absolute/inputs/bug-123.json --inspect-config
```

## Run stages manually

Each command uses a separate worker context. Supply prior reports explicitly;
do not rely on conversation memory. Commands produce reports but do not automatically
save files with the example names below. Save reviewed output at your report
location or pass complete inline inputs.

```text
/doforme:analyze ISSUE.md; sources and scope confirmation in REQUIREMENTS.md
/doforme:plan /absolute/reports/ANALYSIS.md
/doforme:fix /absolute/reports/PLAN.md; authorize edits ONLY pagination.py and test_pagination.py; authorize ONLY PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_pagination; artifacts none
/doforme:test /absolute/reports/PLAN.md /absolute/reports/FIX.md; authorize ONLY PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_pagination; artifacts none
/doforme:review /absolute/reports/PLAN.md /absolute/reports/FIX.md /absolute/reports/TEST.md
/doforme:pr /absolute/reports/PLAN.md /absolute/reports/FIX.md /absolute/reports/TEST.md /absolute/reports/REVIEW.md
```

Analyze/plan only read. Fix requires a clean baseline, matching plan revision,
exact edit scope, and direct permission. It observes a bug-related regression
failure and post-fix results; import/dependency errors are not regression evidence.
The order is enforced: Fix edits the planned test files first, runs an authorized
test command on the unchanged source and records its failure, and only then edits
source. A Claude worker's PreToolUse hook (`scripts/claude_order_guard.py`) refuses
a source edit until a test command has run in that stage, and after the stage the
host refuses a fix whose first source edit came before a red run, naming that
file. A change of test files alone, such as a guard test that pins current
output, cannot fail first. When the owner accepts that, the scope card carries
`"test_only": true`: scope takes it only when every edit path is a test file,
and asks for it again on every card. Fix may then finish when the new tests pass
from the start, as long as no non-test file changed and every authorized command
passed after the last edit. The host adds `no_red_run_by_owner_decision: yes`
to the Fix report, and Test, Review and the PR draft say there is no fail-before
proof. A test file is one in a test folder or source set (`tests/`, `src/test`,
`commonTest`, `androidTest`, `Tests/`) or with a test name (`test_x.py`,
`x_test.go`, `XTest.kt`, `XTests.swift`, `x.test.ts`, `x.spec.js`). When Fix or
Test stops, its tool calls are kept in `fix.trace.json` or `test.trace.json`.
Gradle often shows only warnings inline when tests fail; the failed tests are in
the JUnit XML it writes under `build/test-results/`. A failed run (non-zero exit,
no environment or compile error) counts as red when the worker reads or searches
those reports right after it, before another test run, and they show a
`<failure>` or `<error>` element. Maven's `surefire-reports` and
`failsafe-reports` count the same way. Compile errors (`e: file:...`,
`Unresolved reference`, `Compilation error`) are environment errors, not red.
A line such as `command not found` makes a failed run an environment error too,
unless XCTest or Swift Testing printed a count of failing tests (`Executed 36
tests, with 4 failures`, a parallel `Test case '...' failed on` line, `Test run with 5 tests ... failed after ... with 1
issue`): those runners print it only after their tests ran, so such a run is red
even when an Xcode Run Script phase, a SwiftLint step for example, printed the
line on every build.
Gradle skips a test task whose inputs did not change and prints `UP-TO-DATE` or
`FROM-CACHE`. Test runs the same command after Fix, so without `--rerun` right
after the test task (`./gradlew :lib:desktopTest --rerun`) Gradle replays the
fixer's result. A passing run that only replays a test task does not count, and
Test stops with a message that names the task. A run that
executed no tests does not count either, as green or as red, even when it exits
0: xcodebuild and `swift test` (`Executed 0 tests`, or with parallel testing on, which prints no
`Executed` line, only `Test case '...' skipped on 'Clone 1 of ...'` lines; doforme counts each
`passed` or `failed` line as one test case run, and writes its own count line, `xcodebuild parallel
testing: N test case run(s) passed or failed`), Swift Testing's `Test run
with 0 tests`), unittest (`Ran 0 tests`), pytest (`no tests ran`, all
deselected), `go test` (`[no tests to run]`, `[no test files]`), `cargo test`
(`0 passed; 0 failed` in every binary), Jest and Vitest (`No tests found`, all
skipped), `node --test` and Mocha (pass and fail both 0), Maven (`Tests run`
all skipped, `No tests to run.`) and a Gradle test task that is `NO-SOURCE` or
`SKIPPED`. Gradle prints no count when a `--tests` filter matches nothing and
the build sets `failOnNoMatchingTests = false`, so after a Gradle test command
doforme looks at the results the run wrote under `build/test-results`: when
every `binary/results.bin` it wrote is empty and no JUnit XML report it wrote
holds a test case, it adds the line `doforme: Gradle test results: 0 tests ran`
to the output, which counts as 0. A run that wrote no `results.bin` is judged by
its output alone. The host counts a run as empty only when the output shows at least
one such count and every count is 0. Fix, Test and `accept` then stop with a
message that names the command and the line it printed: check its test filter
(`-only-testing`, `--filter`, `--tests`, `-run`, `-k`, `-t`). Setup, prepare and scope refuse a
Gradle test command without `--rerun` or `--rerun-tasks`, before any model runs.
Scope also refuses a Kotlin or Java test file in the edit paths that no test
command runs, because its module or every `--tests` filter leaves it out, and
names the file. Add a command to the scope that runs it; scope takes extra test
commands, so no new session is needed.
Every plan ends its validation plan with a `## Validation commands` table that
names, for each V check, the exact test command that runs it and the test it runs.
Fix and Test run only test commands, so a check that no test command runs, such as
a wall-clock timing, a benchmark script or a manual step, cannot be a V check: Plan
writes it as an assertion in a test (for a slow path, a call count or a size bound
rather than a stopwatch), leaves it among the unconfirmed ideas, or stops. The host
reads that table after Plan and stops the run before Fix when a V check has no row,
names no command, names one that doforme's test-command policy refuses (a shell
script, a Gradle test task without `--rerun`), or, in a run whose commands were
approved before Plan, names one outside them. The stop reason names each check,
and the plan report ends with a `Host check` section that says the same. The
owner's `answer` (which command runs it, or to drop it) runs Plan again in the same
session. In a guided run, Plan may name a direct local runner from
`test_runners` that is not yet approved; scope then refuses a card that leaves out
any command the plan runs its checks with, and its preview lists them under
`planned_checks`.
When Analyze or Plan ask the owner something, the guided `answer` action records
the owner's answers in the session and sets Plan to run again with them, keeping
the analysis; an Analyze that stopped for the owner's answers runs again too.
Answers go in before scope, at most five rounds, and grant nothing. When Review
asks for changes, scope starts the next round in the same session, with the same
paths and commands or more: Fix, Test, Review and PR run again with the earlier
reports as inputs, at most three times. A retry there runs nothing, so the helper
answers `needs_review_round` and points to scope. When Fix stops because it needs
a file outside the scope, scope can grow the same way: Fix's edits stay in the
tree, its report becomes an input, and Fix runs again; these rounds count with the
review rounds. `recover` puts files back to how they were when the stage started,
also when the stage returned a failed result. A new session for the same issue
takes the previous session's finished Review report as input, so `--new` alone
picks up the findings it left open; prepare takes `carry_review: false` to start
from the issue alone. A Review made on a commit the checkout does not contain is
left out with a note. A test that Review asks for asserts the intended behaviour,
never today's output. Behaviour that Review calls wrong but leaves out of scope
goes under `known_wrong_out_of_scope` as a follow-up: later rounds and sessions
add no test that pins it, and the PR draft names it as a known limitation. After scope, `/doforme:endtoend` continues through PR on its
own instead of pointing to `/doforme:fix`.
When Fix or Test stops with half-changed files, such as on its cost cap, the guided
`recover` action puts the changed files back from HEAD as they were when the stage
started, deletes the files the stage created, and can raise `max_budget_usd`,
`max_turns` or `timeout_seconds` (up to 1800 seconds) for that session. The stage then runs again in the
same session, at most twice. A Review that stops before its verdict, such as on
its cost cap, takes the same `recover` with higher limits; nothing is put back and
Review runs again. After a doforme update the session's stage cannot run again,
and `status` says `plugin_changed`; `recover` then still puts back what a stopped
Fix or Test left half changed, takes no limits, and ends the session, so the
owner can start a new run with `--new` without stashing files by hand.
When a limit stops Fix after it finished its work, `recover` would
delete edits that already pass, so the run result offers `accept` too. Accept
checks the stopped Fix's own tool calls with no model: every call stayed in the
approved scope, a test failed on the unchanged source before any source edit, and
every authorized test command's latest run started after the last edit and
passed. The files must be as Fix left them. Its preview lists the kept edits and
those runs; after the owner's answer the host writes the Fix report, saying the
worker stopped first, and Test, Review and the PR draft run next in the same
session, with Test running every command again. A Fix that edited a file after its
last passing run, or that stopped for another reason, such as a denied call, takes
`recover` instead. Accept is for Claude Code runs; Antigravity runs use `recover`.
Setup takes `max_budget_usd`, `max_turns` and
`timeout_seconds`, and init suggests a $3 cap per stage for Gradle, Maven, SwiftPM,
Xcode, Cargo, Go, Flutter and Dart, whose compile and test runs cost more tokens.
Init also suggests runners and `build_output_dirs` for Go, Flutter, Dart, Python
(`__pycache__`, `.pytest_cache` and an in-repository virtual environment) and Node
(`node_modules` and `coverage`, with the local test tool from `node_modules/.bin`).
`npm test`, `npm run` and `npx` stay refused; a test that imports built output also
needs its build command and output folder.
The prepare preview names the branch and counts the commits it has beyond the
remote default branch that touch more than `.doforme`; when there are any, the
coordinator asks once whether to go on there or start from the default branch in
a new worktree. Where Kotlin's binary-compatibility validator keeps public API
dumps (`api/*.api`), init suggests the module's `apiCheck --rerun` command, every
stage gets the dump paths with a line saying a public API change must update
them, and the scope preview notes dumps left out of the edit paths.
A worker whose last answer is not its JSON result fails with "Model stage ended
without a JSON result", the parser's reason and the first 160 characters of that
answer.
Workers get their prompt, with every prior report, on standard input, because
Linux refuses one command-line argument over 128 KiB. "Process could not start:
an argument is longer than the system allows" means a prompt still went as an
argument.
Independent test checks AC and actual tool results. Review checks content hashes,
diff, and evidence without running tests. PR only prepares draft title/body;
it does not create a remote PR or close an issue.

### A clean PR branch

doforme reads its build folders only from the profile committed at HEAD, so a run
usually sits on a setup commit that adds `.doforme`. That commit, and the
`.doforme` files, do not belong in the project's pull request. When the PR draft
is complete, the run result's `pr_branch` gives what the pull request does need:

- `pr.patch` in the run folder: only the approved edit paths whose reviewed
  content differs from the tested revision. The host checks every file in it
  goes from the tested blob to the reviewed blob, with the reviewed file mode.
- `pr-body.md` in the run folder: the body from the PR report's fenced
  `- body:` block, refused if it closes an issue by itself (`Fixes #N`).
- Commands for the owner, run in the checkout: `git worktree add -b <branch>
  <folder> <base sha>` on the fetched default branch of `upstream` (or `origin`
  when there is no `upstream`), `git apply --index` of the patch and `git commit`
  with the PR title. Then either a push to `origin` when `upstream` is the base
  and `origin` is your fork, or a choice between pushing to the repository itself
  and `gh repo fork --remote --remote-name fork` (run in the checkout, without a
  repository argument, because `--remote` is refused with one) followed by a push
  to `fork`. Each ends with `gh pr create --repo <owner>/<repo> --base <default>
  --head <you>:<branch> --title ... --body-file <run>/pr-body.md --draft`.
- Notes when the default branch has other content than the tested revision for a
  reviewed file (the patch may not apply, and a new run there reviews it), and
  when the run was tested on commits that change more than `.doforme` and are not
  on the default branch.

`branch --repo <root> --issue <selector>` writes the plan again, also after the
owner committed the fix on the checkout; it stops if a reviewed file changed
since Review. `branch ... --branch <name>` compares a branch the owner built with
the reviewed change: from where it leaves the default branch, it must change
exactly the reviewed files to exactly the reviewed content. doforme never runs
the worktree, apply, commit, fork, push or `gh` commands itself.

## End-to-end runner

Inspect effective scope first. This example directly authorizes input-matching
edits/tests; run it only after approving that scope:

```bash
python3 /absolute/doforme/scripts/run_workflow.py --repo /absolute/target --profile .doforme/repository.json --input /absolute/inputs/bug-123.json --output /absolute/runs/bug-123 --allow-fix --allow-execution
```

Without grant flags, the runner may analyze/plan and stop before fixing. Profiles
or issue contents cannot enable flags themselves. Conversation equivalent:

```text
/doforme:endtoend --input /absolute/inputs/bug-123.json --profile .doforme/repository.json --output /absolute/runs/bug-123; authorize output creation; authorize edits ONLY pagination.py and test_pagination.py; authorize execution ONLY PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_pagination; artifacts none
```

The runner makes a separate model call per stage. Default stage caps are 180 seconds,
45 turns, and $1, adjustable downward through profile/input. Six stages are not
one call; runs may stop earlier and incur model costs.

Private output stores effective input, checkpoints, report history, and validation
evidence. Do not include unnecessary credentials or personal data. Targets are
currently limited to 20,000 files/100 MB; special files are rejected, and so are
symlinks other than the tracked ones described under the repository profile.
Normal permissions and post-call audit are not an OS sandbox.

## Status, resume, and blocked results

Model execution has timeouts, a combined 16 MB output cap per stage, and POSIX
process-group cleanup. This is not OS isolation or a guarantee that tests cannot
access credentials still needed by the model. Read [operations and isolation limits](OPERATIONS.md)
before using untrusted source.

```text
/doforme:status /absolute/runs/bug-123
```

Or read status without a model:

```bash
python3 /absolute/doforme/scripts/run_workflow.py --status --repo /absolute/target --output /absolute/runs/bug-123
```

Resume uses the original runner command, identical input/output/grants, and --resume.
Interrupted/failed/blocked stages need explicit --retry, with at most two attempts.
Retry cannot bypass requirement or verdict gates. Changed HEAD/content/policy/config/
grants reject resume. Partial edits need manual review/recovery; do not reset,
delete active locks, falsify revisions, or widen permissions to force continuation.

A non-bug issue or changes_requested review can stop handoff even when the previous
stage is complete. Read reasons/reports, not just process status. A complete runner
still means a draft is ready for review, not ready for publication.

Read-only [acceptance validation](ACCEPTANCE.md) checks supplied per-AC human
decisions bound to tested content/checkpoint/AC. Supplied decisions are labeled
attested, not authenticated owner identity. The validator changes no runner status
and closes no issues.

[Draft PR publication](PUBLISHING.md) is separate: default read-only preview; POST
requires --publish, a reviewed proposal digest, and a new private receipt. It does
not push, create branches, merge, or close issues. A separate handoff checks
byte-identical commits; normal status/resume freshness and old attestations are
not silently changed.

## Integrations and testing

Telegram is optional. Manual/end-to-end paths and status/resume remain available
without Telegram workflows or credentials; only notification delivery requires
additional opt-in/configuration.

For new-bug/resolved notifications in an application repository, use [Telegram configuration](TELEGRAM.md).
Manual and end-to-end fixes share the same notification gates: merged PR, passing
required checks, approver evidence/decision, and closed/completed issue. Passing
tests or a PR draft alone do not send resolved status.

[Integration readiness](INTEGRATION-READINESS.md) provides offline diagnosis or
explicit GitHub metadata reads. Configuration/secret presence is not successful
delivery evidence. The helper installs no secrets, activates/dispatches no workflows,
calls no models, and sends no messages.

GitHub intake/Telegram remain separate opt-in examples, not automatically active.
The documentation workflow only checks docs/history and offline tests; it processes
no issues and calls no models. See [integrations](INTEGRATIONS.md), [real runtime tests](RUNTIME-0.14.md),
and [test history](PHASES.md).

[Workflow acceptance](RUNTIME-0.16.md) covers profile-to-draft integration,
requirement stops, resume, and status. Without --live it only prints a plan;
--live uses synthetic repositories and may make up to eight model calls. It is
not an automatic production-source testing method.

Direct `/doforme:endtoend` routing, including requirement-blocked/no-execution-grant
cases, is tested separately in [slash acceptance](RUNTIME-0.17.md).

For real business issues, follow the [pilot procedure](PILOT.md). Target repository,
source permission, owner requirements/AC, and UAT evidence must be explicitly selected;
fixture results cannot replace that pilot.

[Roadmap status](ROADMAP.md) distinguishes helper implementation, fixture/model tests,
business pilots, live activation, and stable releases. Versions do not establish
that all operational conditions or owner decisions are complete.

## Native timeout and partial evidence

Guided setup data accepts `requirements_text`, `test_commands`, and optional
`timeout_seconds` (integer 10..1800). The timeout is a repository limit shown in
the setup preview and included in its confirmation digest. Omission preserves
the existing limit; issue input still cannot increase it. Propose a reviewed
600-second limit for substantial Antigravity Fix work before starting a fresh
pilot. The host never silently extends a timed-out stage.

On timeout, cancellation or output overflow, the private stage trace retains
bounded partial stdout, the stage policy, guard receipts and command execution
receipts before temporary files are removed. These are diagnostic evidence;
they cannot replace a terminal structured report or pass an incomplete audit.
Inspect partial edits and actual command outcomes; do not mark the checkpoint
complete, automatically reset files, or transfer grants into a fresh session.

For the KlikDown harness, a complete `GAGAL` record plus consistent
`N test, P lulus, F gagal` totals can establish assertion red with an observed
nonzero exit. Bare words, inconsistent counts, zero failures and runtime errors
do not. Every approved command must still finish green after the scoped fix.

Green runner results establish only the exercised scope. In the KlikDown pilot,
Node validation passed while an additional file-browser check found a test-page
compatibility regression. Review each supported entry point separately. The
corrected pilot explicitly runs 14 original tests in `file://` mode with a visible
note; Node and HTTP run all 17 tests. File-mode results disclose their actual 14-test coverage. Business acceptance
still requires the owner.

## Public native commands and prerequisites

Invoke `/doforme:doctor` or `/doforme:status` in an ordinary Antigravity session.
Their helpers inspect readiness or saved runs without launching workflow-stage
workers; the main CLI assistant still consumes its normal model context. Doctor
does not require a ticket. Status without an issue lists saved sessions, including
an empty list. Explicit `/doforme:init --inspect` performs read-only onboarding.
A direct fix request with no prepared run should explain the Analyze prerequisite
and execute no tests or source edits.

Commands read the known default plugin guide/helper paths directly. A missing
installation or denied action stops the request; doforme does not scan home
folders, widen permissions or bypass approval to recover.
