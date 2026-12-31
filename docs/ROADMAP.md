# doforme roadmap status

## Support status before publishing

Claude Code is the supported runtime, with complete runs on real Android and iOS
repositories. Antigravity CLI is labelled experimental until a full run passes
there on Android and iOS repositories: so far Analyze has completed on CLI 1.6.3,
and the per-stage time and turn limits are enforced, the dollar cap is not.
Phase 60 records the status.

## Recover works after a doforme update — v0.36.12

After an update, a stopped run's `status` and `recover` both answered "Plugin
changed; prepare a fresh run", so the files a stopped Fix left half changed had
to be stashed by hand before a new run. `status` now says `plugin_changed`, and
`recover` puts those files back and ends the session. Phase 82 records the change.

## Setup asks which build tool runs the tests — v0.36.11

A repository with a Swift package and an Xcode project gets two suggestions, and
setup used to propose the first one, `swift test`, without asking, although the
owner wanted the tests on an iOS Simulator. inspect now returns
`build_tool_choice` when it suggests more than one tool, `/doforme:init` asks
which one to use, and the setup preview names the tools no command uses.
Phase 81 records the change.

## Parallel Xcode test runs give a count — v0.36.10

With parallel testing on, xcodebuild prints no `Executed N tests` line, so the
setup probe said `count_unknown` and Fix and Test could not tell whether tests
ran. doforme now counts xcodebuild's `Test case '...' passed on 'Clone ...'`
lines, and a `failed` one counts as a failing test. Phase 80 records the change.

## Failing tests count as red despite build-script noise — v0.36.9

An Xcode Run Script phase can print `command not found` on every build and go
on, and doforme read that line as an environment error, so the run where the
new tests failed on the old code never counted as red and Fix stopped. A count
of failing tests from XCTest or Swift Testing now makes the run red despite such
a line. Phase 79 records the change.

## A Gradle filter that matches nothing is not green — v0.36.8

A Gradle test task whose `--tests` filter matches no test prints no count when
the build sets `failOnNoMatchingTests = false`, and the build says BUILD
SUCCESSFUL, so such a run could still count as green. doforme now looks at the
results a Gradle run wrote: when every `results.bin` is empty it adds a line
that counts as 0 tests, in Fix, Test, `accept` and the setup probe, on Claude
Code and Antigravity. Phase 78 records the change.

## A clean PR branch — v0.36.7

After a complete PR draft, the run writes a patch of only the reviewed change
and the PR body file, and gives the owner the commands that build a branch from
the upstream default branch without `.doforme` or the setup commit, then fork,
push and `gh pr create --body-file`. A `branch` check compares the branch the
owner built with the reviewed change. doforme runs none of those commands. The
profile still has to be committed. Phase 77 records the change.

## Setup tries each test command once — v0.36.6

A reviewed test command could select no test at all, for example an Xcode
`-only-testing` filter that names the test file instead of the test class, and
xcodebuild still reports TEST SUCCEEDED. That only showed up in a stage. Setup
now has a `probe` step: its preview runs nothing, names a filter that matches no
test class (for Xcode with the classes the named file declares), and after the
owner's yes it runs each command once and says whether it ran tests, with the
runner's own count line. Phase 76 records
the change.

## A run that executed no tests is not green — v0.36.5

A test command whose filter names nothing, or whose runner finds no test files,
can exit 0 without running a test: xcodebuild even prints TEST SUCCEEDED. The
host now reads each runner's own count of tests that ran (XCTest, Swift Testing,
unittest, pytest, Go, Cargo, Jest, Vitest, `node --test`, Mocha, Maven, Gradle)
and does not take a run where every count is 0 as the green run in Fix, Test or
`accept`, nor as a red run. The stage stops and names the command and the line
that says no test ran. Phase 75 records the change.

## Review suggests tests for intended behaviour — v0.36.4

Review no longer suggests a test that asserts today's output for an input it
calls wrong. Such behaviour, when it is out of scope, goes under
`known_wrong_out_of_scope` in the Review report as a follow-up; Plan, Fix and
later rounds add no test that pins it, a new test that does pin it is a P2
finding, and the PR draft names it as a known limitation. Phase 74 records the
change.

## A test-only Fix with the owner's yes — v0.36.3

A change of test files alone, such as a guard test that pins current output,
cannot fail before the change, so Fix used to stop blocked for its missing red
run even when the owner had accepted that. The scope card can now carry
`test_only`, which scope takes only when every edit path is a test file. Fix may
then finish without a red run, the host adds `no_red_run_by_owner_decision: yes`
to its report, and Test, Review and the PR draft run and say there is no
fail-before proof. Phase 73 records the change.

## A turn limit on Antigravity — v0.36.2

On Antigravity the stage's `max_turns` now holds: the worker's guard counts each
tool call it allows as one turn and refuses the call after the last one, and the
stage stops as "turn limit reached". `recover` can raise it like the time limit.
The dollar cap stays unenforced there, because the CLI reports tokens, not
dollars, and previews say so. Phase 72 records the change.

## SwiftPM and Xcode setup that fits the build — v0.36.1

`/doforme:init` and the setup preview now suggest 1200 seconds for a Swift
package that declares remote dependencies and for an Xcode build, and 600 as
before for a package without them. SwiftPM and Xcode suggestions name a
build-only warm-up (`swift build --build-tests`, or `xcodebuild
build-for-testing`) to run once before the first stage, so a stage does not spend
its time fetching and compiling dependencies, and the setup and scope previews
list it. The Xcode example fills in the workspace or project and the shared
scheme the repository commits. Phase 71 records the change.

## Update installs after one yes — v0.36.0

`/doforme:update` on Claude Code asks once and then installs the newer version
itself through `claude plugin marketplace update` and `claude plugin update` (or
`git pull --ff-only` for a local folder with no local changes), and asks the
user to run `/reload-plugins`. `/doforme:version` still only checks, and the
Antigravity package still shows its rebuild steps. Phase 70 records the change.

## A refused edit no longer stops Fix — v0.35.27

On Claude Code the Fix worker's edit guard now refuses, before the call, every
edit the stage audit refuses after the stage: a file outside the approved edit
paths, or a tool other than Edit or Write. That refusal, and the order guard's
refusal of a source edit before the red test run, tell the worker to go on
without that edit, and Fix goes on instead of stopping. If the plan needs a
change outside the edit paths, Fix finishes blocked and names the path. A change
outside the approved paths that lands still fails the stage. Phase 69 records the
change.

## A large multi-module Fix gets enough time — v0.35.26

A stage may now take up to 1800 seconds instead of 600. Before, a Fix in a large
Gradle build with several modules ran out of its 600 seconds with edits left
half done, and `recover` could not give it more time because 600 was the most
any stage could have. `/doforme:init` and the setup preview now suggest 1200
seconds for a Gradle build whose settings file includes two or more projects,
and 600 as before for other builds that compile. Cost caps are unchanged.
Phase 68 records the change.

## A Git metadata read no longer fails a finished stage — v0.35.25

On Claude Code the worker's path guard now refuses, before the call, every path
inside the repository that the stage audit refuses after the stage, such as
`.git`, `.git/config` or `.git/logs/HEAD`, and tells the worker that the host has
already verified the revision. The stage goes on without that call. Before, the
guard let a Plan worker search `.git` to confirm the revision, the Plan finished,
and the audit then failed the whole stage. The guard also stops allowing plugin
files outside its skills, which the audit refused too, and the stage methods say
not to read `.git`. Phase 67 records the change.

## A long failing test run keeps its whole output — v0.35.24

In Fix and Test, doforme now runs each authorized test command itself and saves
its whole output in the stage's private folder. The worker sees the start, the
lines that name failures or errors and the end, plus the path of the saved file,
which it may Read or Grep; the host judges red and green runs from the whole
output. Before, Claude Code could cut a long failing run in the middle without
saving it, so the worker could not tell which tests failed and stopped. On
Antigravity a long output now keeps its start and its end instead of only its
start. No real model run has used the runner yet. Phase 66 records the change.

## Tracked symlinks inside the repository no longer stop a run — v0.35.23

A symlink that Git tracks and that points inside the repository, such as
`AGENTS.md` to `CLAUDE.md`, now passes the snapshot that compares the repository
before and after each stage. The link is recorded by its target and is never
followed, and PR publication compares it the way Git records it. Before, any
symlink stopped the run before Analyze, so a repository with this common layout
needed a regular-file checkout. Untracked links and links that leave the
repository, use an absolute path or reach `.git` or a credential still stop it.
Phase 65 records the change.

## An empty offline cache is setup, not a failed test — v0.35.22

A test command that keeps Gradle, Maven, Cargo or Go offline and stops because a
dependency is not in the local cache no longer counts as a failing test or as a
failed Fix. The host stops the stage as a setup problem, names the command to run
once with network access, and gives the attempt back. Init's suggestions and the
setup and scope previews name that warm-up command before the first run. Before,
Gradle's "BUILD FAILED" from a cache miss read as a red test, and the run failed
although the code was never tested. Phase 64 records the change.

## Every planned check has a test command — v0.35.21

Plan names, for each V check, the exact test command that runs it, and the host
stops the run right after Plan when a check has none, names one doforme cannot run
as a test command, or, in a run approved before Plan, names one outside the
approved commands. Scope keeps every command the plan names. Before, Plan could
list a check that no approved command runs, such as a wall-clock timing check,
and the run only learned it when Fix stopped before its first edit. Phase 63
records the change.

## Slow and long test runs stay readable — v0.35.20

A worker may read and search its own command output that Claude Code left in its
temp folder, and the evidence check reads that file too. Workers keep every test
command in the foreground until the stage's time limit, so a slow suite is no
longer moved to the background, where its result never reaches the trace; a run
that was still moved there counts as neither red nor green. Before, a slow test
suite with long output stopped Fix at the path guard, or left no red-before
evidence. Phase 62 records the change.

## Keep a finished Fix that ran out of time — v0.35.19

When a time, turn or cost limit stops Fix before its report, but its own tool calls
show a test failing on the old code and every authorized test command passing
after the last edit, the guided `accept` action keeps those edits, writes the Fix
report itself and lets Test, Review and the PR draft run next in the same
session. Before, the only ways on were `recover`, which deletes those edits, or
running the tests by hand. Phase 61 records the change.

## Long Antigravity prompts on Linux — v0.35.18

The Antigravity adapter sends the stage policy and prompt on standard input as
one stream-json message, so a later stage whose prompt carries an earlier report
no longer fails to start on Linux. Phase 59 records the change.

## Antigravity CLI 1.6 — v0.35.17

The Antigravity adapter accepts CLI 1.6.x as well as 1.5.14 and later 1.5
releases, after its flags and stream events were checked on 1.6.3. Phase 58
records the change.

## Setup that fits compiled builds and closed issues — v0.35.16

Setup fills in the runner, build folders, a 600-second stage time and a $3 cap
for the build tool a reviewed test command uses. A stopped snapshot names the
symlink or the largest folders and says when a build folder is not listed in the
committed profile, and the issue list can read one named issue even when it is
closed. Phase 57 records the change.

## Init suggestions beyond mobile builds — v0.35.15

Init suggests runners and build folders for Go, Flutter, Dart, Python and Node
too, so a repository of any of these stacks does not stop at prepare on
`node_modules` or at Test on Python caches. Phase 56 records the change.

## Antigravity parity and worker guard — v0.35.14

The Antigravity helper gains `answer` and `recover`, and its coordinator guide
covers the same in-session rounds as Claude Code. The guard denies a doforme
worker that the runtime did not start. A Review is carried into a new session
only when its commit is in the checkout, and the base-branch question gives the
worktree command instead of offering to make one. Phase 55 records the change.

## A new session starts from the last Review — v0.35.13

After a Review that passed with findings left open, the guided flow offers a
follow-up, and `--new` for the same issue takes the previous session's Review
report as input, so the owner does not retype the findings. Phase 54 records the
change.

## Scope after a stopped Fix — v0.35.12

When Fix stops because it needs a file outside the approved scope, the scope can
grow in the same session and Fix runs again with its edits kept. `recover` puts
files back to the stage start also after a failed Fix result. Phase 53 records the
change.

## Sessions past a second attempt, Review on a higher cap — v0.35.11

A session whose answer rounds, review rounds or recoveries took a stage past its
second attempt stays readable and can go on. A Review that stopped on its cost cap
runs again in the same session with a higher cap. Phase 52 records the change.

## The next round after Review — v0.35.10

When Review asks for changes, retry no longer looks like it will run: the helper
points to scope with the same paths and commands, or more, and the next round of
Fix, Test and Review runs in the same session. Phase 51 records the change.

## The base branch and public API dumps — v0.35.9

Prepare names the branch and any unmerged commits under a run, and asks before
building on another issue's work. Repositories with public API dumps get the API
check suggested in init, the dump paths in every stage and a scope note when they
are left out. Phase 50 records the change.

## Recovery after a stopped Fix, cost caps in setup — v0.35.8

A Fix or Test that stops with half-changed files can be put back and run again
in the same session, with higher limits if needed. Setup takes the cost and turn
caps, and init suggests $3 per stage for compiled builds. Phase 49 records the
change.

## Answers after a blocked Analyze, scope after Review — v0.35.7

The owner's answers also rerun a blocked Analyze in the same session, scope can
grow after a review that asked for changes without repeating Analyze and Plan,
and /doforme:endtoend continues through PR after the scope card. Phase 48
records the change.

## Fewer new sessions per issue — v0.35.6

Gradle test commands without `--rerun` are refused before any model runs, scope
names a planned test that no command runs, the owner's answers to Analyze or
Plan questions rerun Plan in the same session, and a worker answer that is not
JSON shows how it began. The first confirmation before read-only Analyze and Plan
is gone; the scope card stays. Phase 47 records the change.

## Gradle results that ran again — v0.35.5

Test no longer accepts a Gradle run whose test task was UP-TO-DATE or
FROM-CACHE, setup notes a Gradle test command without `--rerun`, and Fix stops
early when a planned test falls outside its edit paths or test commands. The worker prompt goes on
standard input, so Review no longer fails to start on Linux when the prior
reports pass 128 KiB.
Phase 46 records the change.

## Gradle test reports as red evidence — v0.35.4

A failed Gradle run counts as red when the JUnit XML the worker reads right
after it shows failed tests, so Fix no longer fails when Gradle printed only
warnings. Phase 45 records the change.

## Red before source — v0.35.3

Fix must show its tests failing on the unchanged source before it edits source.
A Claude worker is stopped from editing source until a test command has run,
and the host refuses a fix whose source edits came first. A stopped Fix or Test
keeps its trace. Phase 44 records the change.

## Searching long test output — v0.35.2

Fix no longer fails when the worker searches Claude Code's saved copy of a long
Gradle run with Grep, and a refused read or search now names the tool and path.
Phase 43 records the change.

## Long test output — v0.35.1

Fix no longer fails with "Read/search outside target or plugin skills" when a
long Gradle run was saved by Claude Code and the worker read it. The evidence
check reads the saved output. Phase 42 records the change.

## Git worktrees and named changes — v0.35.0

Workers may read a linked worktree's `.git` pointer, its `HEAD` and the shared
refs, so analyze and plan no longer stop with "Protected or escaping path: .git"
in a worktree. A changed checkout now names the changed files and suggests
`build_output_dirs` or a worktree. Phase 41 records the change.

## Android and iOS build output — v0.34.0

`.doforme/repository.json` takes an optional `build_output_dirs` list so Gradle,
Maven, SwiftPM and Xcode output (`build/`, `.gradle/`, `.build/`, `DerivedData/`)
no longer stops Fix and Test. Init suggests the runner, folders and a test command
for each detected build tool. A real Android and iOS repository test is still
pending. Phase 40 records the change.

## Version and update commands — v0.33.0

`/doforme:version` reports the installed version, how it was installed and whether
GitHub has a newer release, with one request that `--offline` or
`DOFORME_NO_UPDATE_CHECK=1` turns off. `/doforme:update` shows the update steps for
that installation and never runs them. Doctor shows the installed version locally,
and Antigravity packages record their source commit in `build-info.json`. Phase 39
records the change.

## Patch release — v0.32.1

Version 0.32.1 carries the worker read boundary and clearer stop reasons from
Phase 37 to installs of 0.32.0. Those changes reached master after 0.32.0 was
merged without a version change, so `claude plugin update` kept 0.32.0 users on
their cached copy. Phase 38 records the release.

## Security baseline — v0.32.0

Test commands now answer to a per-repository runner allowlist (`test_runners`),
with the earlier denylist kept as a second layer. Package-manager launchers,
containers, `PATH`/`PYTHONPATH` assignments and arguments outside the repository
are refused. Claude Code workers run a case-insensitive credential-path hook. CI
runs the offline suite on Ubuntu, macOS and Windows with Python 3.9 and 3.13.
Phase 36 records the evidence and limits. The interactive approval round trip,
owner UAT, PR publication and the Antigravity guard default remain open.

## Current validation — v0.31.0

The isolated KlikDown BUG-301 pilot completed Analyze, Plan, Fix, independent
Test, Review and local PR preparation with actual Antigravity CLI workers.
Owner-confirmed D3/AC and exact scope were recorded. Node and HTTP passed 17
tests; file-mode tests passed the 14 original checks with an explicit DOM-test
coverage note. All four visible dashboard lists passed independent browser QA.
Phase 32 records the exact CLI, policy, retained evidence and pre-existing
regression-fixture limitations. The original project checkout is unchanged.

Version 0.31 also retains interrupted-worker receipts, recognizes complete
KlikDown assertion-failure output and previews optional repository timeout changes.
Plugin maintenance PR #4 is merged; that does not establish publication or
acceptance of the separate KlikDown repair. MIT is the selected license.

Version 0.31.1 additionally validates ordinary main-session doctor/status,
read-only init and missing-prerequisite fix dispatch on CLI 1.5.20. Its entry
locators avoid shell discovery. These scripted checks do not complete an
interactive write/approval round trip.

Remaining validation includes that interactive approval round trip, real
owner UAT, a confirmed GitHub mapping for local BUG-301, content-bound project PR
publication, and the optional Telegram resolution lifecycle. OS isolation and
live business-source connectors remain separate work.

## Runtime command parity — v0.30.0

Antigravity now exposes the same twelve public commands and six-stage graph as
Claude Code, including guided init, scoped fix/test, review, local PR preparation
and end-to-end with a plan/scope pause. A local broker records actual exit codes
and the guard enforces per-stage file/tool boundaries. A real synthetic six-stage
run completed on CLI 1.5.15; [PHASES.md](PHASES.md) records its exact tested policy
and later denial-latch hardening. This is command/workflow parity, not identical
provider cost controls, legacy manual-report syntax or production isolation.
Real KlikDown acceptance, live source connectors and deployment gates remain open.
See [ANTIGRAVITY.md](ANTIGRAVITY.md) for installation and operating limits.

## Earlier runtime preview — 2026-11-23

Version 0.28 adds a separately built native Antigravity CLI preview for doctor,
saved status, read-only analysis and planning. It reuses the graph/checkpoint
engine with a provider adapter, pre-tool read boundary, retained audit evidence
and runtime-bound resume checks. Fix/testing/publication remain unavailable in
that runtime. See [ANTIGRAVITY.md](ANTIGRAVITY.md) for installation and limits,
and [PHASES.md](PHASES.md) for actual fixture-model observations. This does not
complete the outstanding real KlikDown pilot or business acceptance gates.

## Earlier phase baseline

Status as of 2026-11-16. Versions mark development checkpoints, not proof that all
live/production conditions for a phase have been met. Factual phase 1–16 history
is in [PHASES.md](PHASES.md) and [CHANGELOG](../CHANGELOG.md).

| Phase | Available result | Outstanding conditions |
| --- | --- | --- |
| 17 — endtoend slash command | Three real Claude checks passed: requirement-blocked, no-execution-grant, and six-stage completion on a fixture | Not a real-issue pilot; runs used exported, frozen policy |
| 18 — acceptance | Human-decision validator bound to source/AC/content/checkpoint; swapped-AC regression fixed | No real owner UAT/attestation; identity/authority is not authenticated; pre-commit only |
| 19 — real pilot | Input, scope, execution, and evidence checklists prepared | Pilot repository/issue/owner AC and permission to edit another repository not yet supplied; pilot not run |
| 20 — requirement sources | Local export snapshots with hashes/provenance and unconfirmed authority | Source URLs/accounts/permissions unavailable; no successful live Docs/Jira/Figma connector claimed |
| 21 — operations | Bounded POSIX executor, timeout/output cap/cleanup/environment filtering; one real Claude probe passed | No validated OS sandbox, CPU/memory/network isolation, or broad scale/provider testing |
| 22 — PR publication | GET preview and explicit draft POST adapter with digest/receipt; byte-identical commit handoff tested | No owner-selected proposal/head/base or live remote PR created/validated |
| 23 — integration | Offline diagnosis and real GitHub metadata: intake/analysis/Telegram not configured | Events, owner sources, secrets/config/recipient/send authorization unavailable; nothing activated or sent |
| 24 — release candidate | Reproducible packager/verifier from a clean commit; hashes and explicit release gates | License/owner decision, pilot/live/isolation gates outstanding; not stable/v1.0 |

## Outstanding owner decisions

- Owner UAT decisions for the exact tested KlikDown content and AC, plus a
  confirmed GitHub issue mapping for local BUG-301. The isolated technical pilot
  and its edit/test permission are complete; owner acceptance is still pending.
- Document/Jira/Figma URLs and authorized access when live sources are needed.
  The confirmed local D3/BUG-301 requirements do not verify a remote source.
- Explicit integration activation and send-test authorization for the selected
  project/recipient. The Phase 32 pilot did not exercise Telegram delivery.
- A reviewed project branch/PR proposal if the KlikDown repair is to be published.
  Plugin maintenance PR #4 is a separate change in doforme itself.
- A stable/v1.0 release decision. MIT licensing is already selected.
- A suitable backend/deployment host for isolation and provider/scale testing.

Work dependent on those decisions remains pending rather than assumed complete.
A passing roadmap checkpoint or fixture test does not itself create notifications,
PRs, merges, tags, or releases.

Guides: [pilot](PILOT.md), [acceptance](ACCEPTANCE.md), [sources](SOURCES.md),
[operations](OPERATIONS.md), [publishing](PUBLISHING.md),
[integrations](INTEGRATION-READINESS.md), and [release candidate](RELEASE-CANDIDATE.md).

Version 0.25 added [Telegram lifecycle configuration](TELEGRAM.md) for target
repositories. It supports new-bug and owner-attested resolution notifications,
without treating closure/passing tests as automatic acceptance. At that checkpoint,
the template had not been installed or delivered to a real chat; the operator,
secret, recipient, and live-verification conditions above still applied.
