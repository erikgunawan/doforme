# Local phase history and verification

Earlier uncommitted work was reconstructed into coherent cumulative snapshots,
then committed without rewriting milestone 1. The 0.2/0.3 snapshots are phase
reconstructions, not claims of byte-for-byte historical working trees.

| Version | Phase | Local verification |
| --- | --- | --- |
| 0.1 | analyze plugin | existing f4b787b; validation in VALIDATION.md |
| 0.2 | planning and graph foundation | 10 tests; strict component validation |
| 0.3 | business requirement evidence | 11 tests; strict component validation |
| 0.4 | scoped fixes | 14 tests; strict component validation; recorded red/green fixture evidence |
| 0.5 | independent scoped testing | 16 tests; strict component validation; real model test passed AC1–AC3, no-authorization case blocked validation, both targets unchanged |

Version 0.5 model traces had no permission denials. Read-only Git inspection was
used in both cases; only the authorized case executed unittest. Test results do
not establish independent code review or business acceptance. Fixture inputs are
synthetic. No push or remote PR was made. Prior validation documents describe
what was true at the time of their original runs (including then-uncommitted work).


Version 0.6 adds independent review and content binding. Eighteen regression tests
and strict components passed. Actual model checks: matching tested content passed
review; a test file changed after validation was blocked despite the same HEAD.
Both review targets stayed byte-for-byte unchanged with no permission denials or
test execution. The stale report used inconsistent complete/blocked status wording;
the method now explicitly requires blocked status whenever verdict is blocked.
Advance gates must require both completion and verdict pass, never status alone.
Test reports now carry before/after Git blob IDs for every material input so
review can detect dirty-tree changes after testing. Scope authority and snapshots
remain supplied evidence, not authenticated live business acceptance.


Version 0.7 adds PR preparation only (no remote publication). Twenty tests and
strict components passed. Actual model runs prepared an evidence-backed draft
from a passing review and blocked a changes_requested review. The first positive
attempt appended an unauthorized echo helper; the command was denied. The method
was tightened to stop on denial and prohibit helpers; a fresh positive rerun had
no denials. All targets remained unchanged. Drafts retained pending business
acceptance and publication_ready no, with no invented issue number or remote PR.


Version 0.8 adds the sequential local CLI adapter and /endtoend entry point.
Thirty-four deterministic tests passed, including scope/authorization, tool audit,
actual test-result requirements, regression-before-fix evidence, and stop gates.
The first real adapter runs exposed unavailable automatic structured output in
restricted-agent mode and stopped without edits. Explicit raw JSON envelopes with
local validation fixed the protocol: a real missing-requirement run now returned
blocked at analyze with no downstream call. A positive real integration run was
started separately; final results are recorded in the subsequent state phase.
The adapter never publishes remotely, and complete means draft preparation only.


Version 0.9 adds graph v2, atomic private checkpoints, attempt history, single-run
locks, /status, fingerprint-checked resume, bounded explicit retry and partial-
edit recovery stops. Forty-six deterministic tests passed. A real blocked analyze
run persisted a checkpoint; after plugin policy changed, status correctly marked
it stale and resume refused without a model call or checkpoint mutation.
The positive adapter integration reached analyze/plan/fix/test complete with real
regression and independent validation. Review returned a valid pass envelope
preceded by one progress sentence; the strict initial parser stopped. The new
parser accepts exactly one complete JSON object after a short prefix while still
rejecting duplicate keys or multiple objects; the saved actual review trace
passed this parser, envelope validation and read-only audit offline. A fresh full
checkpoint integration is run after freezing this version; its final outcome is
recorded below when complete. No remote publication or business acceptance.


On 2026-11-14, the frozen 0.9 full real-model integration completed analyze,
plan, fix, test, review and PR draft in sequence. The runner's observed summary
reported every stage complete, fresh true, publication_ready false,
business_acceptance not_evaluated, resolution_status not_established and
remote_actions none. This exercised real scoped edits and test tool results,
independent review with content binding, and draft generation. No external PR.
Temporary run artifacts became unavailable after the execution environment reset;
the observed tool output remains the record. A second real resume/status check
could not be performed on those lost temp files. Idempotent resume is covered
by deterministic tests, not claimed as a second observed live run.

Version 0.10 adds inactive GitHub issue/Telegram integration, default dry-run,
explicit live opt-ins, no issue-body shell interpolation, trusted source paths,
fixed-host notification with uncertain-delivery receipts and no automatic retry.
It also persists actual validation tool outputs/exit evidence privately and filters
GitHub/Telegram credentials from model subprocesses. Fifty-eight deterministic
tests cover these changes with mock senders; no Telegram message or GitHub Actions
run occurred. Upstream action pins and Telegram API shape were checked against
official sources. Workflow YAML syntax and safety-critical configuration were
checked locally; actionlint was unavailable. Live activation requires owner review,
account/secrets, CLI/runner compatibility and separate publication approval.


Version 0.11 (2026-11-14) is the local release-hardening phase. Ten regression
reproductions failed on 0.10 before fixes; 73 tests passed afterward. Fixes cover
canonical requirement/scope aliases, existing-source artifact declarations,
non-bug/review handoff gates, full status/report/evidence integrity, special-file
snapshot blocking and Git helper/redirection suppression. See RELEASE-0.11.md.
No new real-model six-stage run is claimed; local deterministic checks and an
extracted release-candidate validation are the scope of this phase. No publication
or notification activation is included.

Version 0.12 (2026-11-15) adds repository onboarding through /doforme:init.
Default inspection is read-only; explicit --write creates only a reusable repo
profile and an unconfirmed requirement/AC template. Existing owner files are
preserved. Profiles hold reusable defaults and caps; explicit per-issue inputs
hold issue text and exact edit scope. Composition retains profile requirement
sources, rejects raised caps and protects active inputs. --inspect-config shows
the effective config without model calls, execution or checkpoint creation.
Legacy full configs remain supported without --profile. Shared local policy was
extracted without changing the workflow graph or adding external dependencies.

All 94 deterministic tests passed, as did the local structure/resource checks,
strict command/agent/skill validation and local plugin manifest validation.
A standalone CLI smoke in a disposable Git fixture verified inspection, exactly
two draft files, repeated setup preserving bytes, and effective-config preview.
A declared package script that would create a marker never ran; source and Git
HEAD remained unchanged. No new real-model command or six-stage run is claimed.
The plugin directory submission still needs an owner-selected license; the
validator also notes a missing catalog icon. These catalog checks do not change
the passing local-plugin verdict. No other real repo was initialized, and no
business acceptance, integration activation, push or PR is part of this phase.

Version 0.13 (2026-11-16) adds /doforme:doctor for read-only fresh-workflow
preflight. It checks local plugin structure, the selected Git root and revision,
clean baseline, bounded regular-file checkout, explicit profile/input composition,
source readability, full-workflow scope/commands, CLI presence and an optional
new external output path. No source/test/model execution, repair, installation,
authentication probe, checkpoint creation or remote action is performed.
Unchanged generated requirement drafts and empty sources block the local check.
Other readable source content remains semantically unevaluated; a passing local
preflight cannot grant execution or establish verified business requirements.
The workflow graph and existing runner gates remain unchanged.

All 113 deterministic tests passed (19 new), including standalone CLI positive
and blocked exit/report cases in disposable Git fixtures. Configured test code
and a sentinel Claude executable were never invoked; target content and HEAD
were preserved in the positive case, and no output directory was created.
Tests also covered dirty/untracked baselines, malformed config, explicit profile
loading/caps, empty/binary/oversized sources, missing CLI, symlinks/FIFOs and
output location boundaries. Structure/resource checks, strict manifest and
command/agent/skill local validations passed. The existing catalog license/icon
limitations remain. No new real-model slash-command run, live integration,
business acceptance, push or PR is claimed for this phase.

Version 0.14 (2026-11-16) adds repeatable opt-in real-Claude acceptance tests for
the init and doctor utility commands. The initial real init invocation exposed a
path/command mismatch: the model guessed skills/../scripts and added Python -I.
Normal exact-command permissions denied it; no write occurred. Utility commands
now supply their resolved absolute helper path and prohibit extra Python options
or path reconstruction. The permission boundary was not broadened. Local checks
enforce helper-path declarations for init/doctor/status/endtoend.

A new four-case real-model suite then passed inspection-only init, explicitly
authorized two-file init, passing doctor, and unconfirmed-template blocked doctor.
Each case had one observed helper call, zero denials, unchanged HEAD, no package/
test sentinel execution, and only its exact permitted target changes. Doctor
created no checkpoint/output and retained not_evaluated business requirements.
Private raw evidence and a policy-digest summary were retained outside this repo;
see RUNTIME-0.14.md for the recorded scope and repeat command. All 123 deterministic
tests plus strict local manifest/command/agent/skill validations passed.
No new full six-stage run or real-model status/endtoend test is claimed. No live
integration, real business acceptance, push or PR occurred in this phase.

Version 0.15 (2026-11-16) adds dedicated Indonesian installation and usage
guides, an imported Git-backed change ledger and generated CHANGELOG/command
reference. A repository-local pre-commit hook updates/stages only the three
managed outputs from intended staged changes; content identities bind history
to Git blobs/modes. Existing hooks and unstaged owner edits are preserved.
AGENTS.md and CONTRIBUTING.md require future changes to keep narrative docs
current; automatic metadata is not claimed to infer semantic user guidance.

All 138 offline tests passed, including real synthetic Git commits with the hook,
idempotent updates, staged/unstaged separation, stale/rewritten/missing history,
content changes under the same path, rename/delete and multi-commit squash
coverage. The local hook was enabled for this doforme checkout. The new GitHub
documentation workflow uses pinned checkout and contents:read, checks generated
docs/history coverage and runs offline tests only. YAML syntax/configuration
was checked locally; actionlint was unavailable. Hosted verification is recorded
below. The workflow becomes available only after publication and repository
Actions policy permits it; required status rules remain owner configuration.
No new model calls, live issue intake, business acceptance or external
notifications were performed in this documentation phase.

After publishing commit 9f8635e on 2026-11-16, the first hosted
[documentation/history run](https://github.com/erikgunawan/doforme/actions/runs/43797371270)
completed successfully. Its logs show generated-doc/history coverage verified
against f3324ea, the plugin structure check passed, and all 138 offline tests
passed. The workflow had contents:read and invoked no model. This demonstrates
the hosted check is active for this repo; required branch-status enforcement
has not been configured. This follow-up evidence update is itself recorded by
the same automatic history hook.

Version 0.16 (2026-11-16) adds opt-in real-model acceptance of profile-based
workflow requirements, all six stages, completed resume and /doforme:status.
The first suite stopped at PR after successful analyze/plan/fix/test/review:
the model appended an unallowed status option and shortened the diff check.
Prompt, executor permissions and Git audit now share an exact command catalog;
the observed variants remain rejected rather than receiving broader grants.

Fresh suite B completed analyze through PR draft with real red/green evidence,
independent test/review, fresh content binding, unchanged HEAD and exactly two
edited fixture files. Unconfirmed requirements blocked at analyze despite the
same direct execution/edit grants. Completed resume made no model call and
changed no target/checkpoint files. Its first slash-status test was denied for
quote spelling, so the original overall suite summary remains failed. After a
test-only fix accepting bounded equivalent quoting of the same exact arguments,
a separate fresh status session passed with one helper call, zero denials,
fresh true and no target/checkpoint mutation. Saved production completion and
resume were independently reverified under the same unchanged policy digest.

All 148 offline tests passed, including rejection of observed Git variants,
no-retry/fixture guards and exact-argv quote equivalence. Strict local component
checks passed. RUNTIME-0.16.md records the separate runs and their boundaries;
no final whole-suite rerun after quote normalization or /endtoend slash-routing
test is claimed. Raw traces/checkpoints remain private in sibling artifacts.
All inputs/owner confirmations are synthetic; no actual business acceptance,
issue resolution, live integration, notification or remote PR is established.

Version 0.17 (2026-11-16) validates actual /doforme:endtoend slash routing with
three independent synthetic Git fixtures. On frozen staged plugin tree
753290e4d39a8dcb6443c4a448cbd3126c8baf2a, unconfirmed requirements blocked at
analyze; absent execution/edit grants blocked before fix after complete analyze/
plan; explicit scoped authorization completed all six stages. All had fresh
checkpoints, unchanged HEAD and zero permission denials. Only the authorized case
changed the two named pagination files. The same immutable tree passed 153 offline
tests, plugin structure and generated-doc checks. RUNTIME-0.17.md describes the
real helper-output/checkpoint audit and private evidence. Concurrent later-phase
files were excluded from this tested export. No pilot on a real issue, business
acceptance, remote PR or live integration is claimed.

Version 0.18 (2026-11-16) implements a read-only business-acceptance sidecar.
It binds explicit canonical AC statements/source confirmations, complete fresh
workflow/report/validation identities and current content before evaluating a
supplied owner claimant's per-AC accepted/rejected/pending attestation and hashed
local UAT evidence. Twelve focused tests passed, covering missing/changed criteria,
stale workflow/evidence, identity fields, coverage and acceptance states. The tool
reports attested decisions with owner identity/authority not_verified, preserves
the original workflow and leaves resolution/publication unestablished. No actual
owner/UAT artifact has been supplied; real business acceptance remains pending.

Version 0.19 (2026-11-16) records pilot preparation and its actual prerequisites,
not a completed real pilot. The authorized GitHub account observed no open issues
in erikgunawan/doforme; a connected Drive metadata search for doforme documents
returned no results. No different target/issue, owner-confirmed AC or permission
to edit another repo was supplied. PILOT.md provides the input checklist,
execution/evidence procedure and explicit stop conditions. No target source was
modified and no synthetic fixture was relabeled as a real business issue. Pilot
execution remains pending the requested owner inputs; this is a preparation commit.

Version 0.20 (2026-11-16) implements portable source-snapshot ingestion for
explicit local business-document/Jira/Figma/spec/user exports. It preserves exact
UTF-8 bytes, bounded provenance, source/capture times and SHA-256 in new private
external bundles; authority stays unconfirmed. Seventeen focused tests passed,
including duplicate/escaping/symlink/FIFO/size/credential-origin/malformed-kind
cases and partial creation behavior. No model, source code or remote fetch ran.
This completes local acquisition infrastructure, not live Docs/Jira/Figma access:
an actual approved source URL/account and applicability confirmation are still
missing. SOURCES.md records the supported contract and live limitation.

A cross-review follow-up (0.20.1) corrected a phase18 association bug before
publication: an AC ID and a different AC's statement could previously be found
independently in the same source file. Binding now requires the exact statement
on its uniquely labeled canonical AC entry and rejects ambiguous layouts. The
swapped-statement/layout regressions pass; all 14 acceptance tests passed.
ACCEPTANCE.md also makes the before-commit-only freshness restriction explicit;
a publication commit handoff does not silently migrate a human attestation.

Version 0.21 (2026-11-16) integrates bounded POSIX execution into ClaudeExecutor:
combined stdout/stderr capture (16 MB default), deadlines/cancellation, process
group cleanup and unrelated credential-environment filtering. Twelve real
subprocess tests and two adapter regressions passed; the workflow adapter's
49-test suite passed. Partial bounded traces remain private while diagnostics
avoid raw child output. A same-session process group is not OS isolation;
setsid escapes, model-auth inheritance, CPU/memory/network isolation and scale
remain outside this implementation. Read-only Docker/bwrap probes failed in the
current allowed environment without changing host settings. OPERATIONS.md records
these limits; arbitrary untrusted production execution is not declared ready.
The initial live adapter probe rejected the legitimate empty --setting-sources
argument before spawning Claude. After accepting empty option values (while
still rejecting empty executable/NUL arguments), a fresh immutable-tree probe
ran real read-only analyze and blocked on unconfirmed requirements, with fresh
state, unchanged HEAD, no edits or denials. Both outcomes remain recorded; no
new six-stage run under this executor or OS sandbox proof is claimed.

Version 0.22 (2026-11-16) adds a separate controlled draft-PR adapter. Default
preview uses read-only GitHub.com metadata, original report/content integrity,
remote full-tree/ancestry/diff scope and duplicate-PR checks. Explicit publication
requires a reviewed preview digest and an exclusive durable private receipt
before POST; uncertain delivery/branch movement is disclosed without auto retry.
No push, branch creation, merge or issue closure occurs. A content-identical
commit handoff preserves original reports and normal status/resume freshness;
it does not migrate human acceptance. Ten focused mock-API/real-local-Git tests
passed, including the commit handoff and case-canonical repository regression
found in cross-review. No actual remote PR or live publication test was performed;
head/base branches, reviewed proposal and authorization remain operator inputs.

Version 0.23 (2026-11-16) adds an offline-by-default integration readiness guard
with explicit read-only GitHub metadata checks. Fifteen tests passed, including
malformed/incomplete workflow/secret records and exact template/path/base64 checks.
An actual authorized metadata query on erikgunawan/doforme observed repository
issue intake, optional analysis and Telegram not configured: no active intake
workflow, opt-in variables/pinned CLI version or expected repository secret names
were present. Organization/environment secrets were not inferred. Evidence is
private in sibling artifacts. No actual event/trusted owner-confirmed sources or
Telegram recipient were supplied, so activation/live verification remains pending.
No secret value was read, setting changed, workflow dispatched, model called or
notification sent. INTEGRATION-READINESS.md distinguishes configuration from live
verification; this commit is readiness infrastructure, not claimed live activation.

Version 0.24 (2026-11-16) adds reproducible candidate packaging/verification from
an explicit full clean HEAD commit or matching existing tag. Eleven real-Git/
archive tests passed: deterministic private artifacts, exact source selection,
regular-file/credential/evidence path checks, Git replacement-ref suppression,
bounded decompression, content/hash/mode/traversal/tamper guards and stable-claim
rejection. The packager makes no tag/release/push or license choice and reports
stable_ready/publication_ready false. Actual candidate construction requires this
phase's clean committed source; artifacts/verification remain outside Git.
ROADMAP.md records the distinction between completed infrastructure and pending
real pilot, owner acceptance, live connectors/integrations, OS isolation and
license/release decisions. v1.0 or completion of all live gates is not claimed.
After combining the independently developed components, all 234 offline tests,
plugin structure/resource checks and generated-doc checks passed. The real-model
phase17 slash suite and phase21 bounded-executor probe remain evidence for their
respective immutable policies; they are not relabeled as a full model run of
the final combined candidate. Each roadmap phase/preparation has its own commit,
with a separate phase18 cross-review fix rather than rewritten history.

Version 0.25 (2026-11-18) adds standalone target-repo configuration for Telegram
new-bug and owner-attested resolved messages. Only bug-labeled issues qualify.
Resolved requires current closed/completed state, matching closure timeline,
merged default-branch PR/SHA, successful required GitHub Actions checks, current
unedited approver declaration and same-issue approver QA/UAT evidence naming that
SHA. Test/model completion or bare issue closure does not establish acceptance.
Reopen invalidates old evidence. Source/AC relationship and business sufficiency
remain explicitly owner-attested, not independently inferred by the helper.

The inactive templates copy a standalone helper into the app repo; no full plugin
or model key is required for notifications. A durable artifact attempt precedes
Telegram, state is revalidated before POST, and retained receipt/local-attempt
guards stop duplicate/uncertain retries within their documented retention bounds.
No project source/test code or PR branch is executed in the Telegram-secret job.
Twenty-three focused tests passed, including mock-API/transport gates and actual
isolated CLI/module-shadow rejection; YAML triggers/read-only scopes
were checked locally. No live repo activation, Telegram delivery, credential setup
or real business acceptance was performed. TELEGRAM.md provides the full repo
settings, CI template, operator evidence procedure and delivery limitations.
The combined offline suite passed all 257 tests. Template YAML, triggers,
read-only permissions, default-branch checkout, secret separation and durable
receipt-before-send ordering were checked locally; no hosted target-project
notification workflow or real Telegram recipient was exercised.


## Guided user experience — v0.26.0

Public commands now coordinate in the main conversation for guided setup, issue
selection, concrete approvals, and saved-report lookup. Restricted worker agents
and the audited engine remain separate. Advanced explicit-input invocations are
preserved through packaged references, exact utility helpers, and restricted
report-stage worker delegation.

The guided helper previews setup/session/scope/execution before confirmation,
resolves local or fixed-origin GitHub issue IDs, stores private issue-addressed
sessions, pauses at requested stages, and binds approved plan scope before fix.
End-to-end can pause after the read-only plan. New sessions preserve old reports
and do not inherit edit grants. No project configuration, source, Telegram setting,
Git mutation or remote publication is performed by this implementation task.

Validation: the full offline suite passes, including guided host tests for scope
confirmation, wrong-order commands, per-stage pause, end-to-end plan pause/resume,
report reuse, changed-source rejection, issue isolation, new sessions, and lock
protection. CLI 2.1.327 plugin validation passes (listing-icon warning only).

Two real Claude Code smoke calls on a disposable fixture passed: short init read
actual fixture sources and asked applicability/AC questions without writes;
short fix without a session explained analyze/plan prerequisites and asked before
continuing, without writes, tests, or worker execution. Observed helper/tool traces
and snapshots were checked. Combined reported model cost: $0.1348038. Private
local evidence: /tmp/doforme-guided-live-20261119/summary.json (temporary, not a
published or durable acceptance artifact).

The complete multi-turn interactive approval flow and six-stage real KlikDown
fix remain for the user pilot. Synthetic executors establish host control flow
only, not model quality, browser QA, owner acceptance or a completed KlikDown pilot.


## Guided pilot feedback — v0.27.0

Repository-level doctor no longer depends on ticket selection. Status discovery
lists actual saved sessions without fetching GitHub; freshness is checked only
when a run is selected. Issue selection defaults to GitHub when origin identifies
a GitHub repo, labels every source, excludes PRs/templates, and offers an explicit
local choice if GitHub access fails. The bounded first page is not claimed to be
an exhaustive repository issue list.

The coordinator now has an explicit requirement-blocker recovery path: retain
technical findings, ask scoped applicability/AC questions, distinguish source
research from owner decisions, and preview config changes in the same conversation.
Confirmation is not inferred from source consistency, empty committed templates,
or old session grants. Changed requirements still require fresh analysis; no
report verdict rewriting, Git mutation, or acceptance claim is introduced.

Validation: 286 offline tests passed, including repository-only doctor, draft
and empty-command detection, GitHub-first selection, fixed-host GET arguments,
explicit local discovery, no silent fallback on gh failure, PR/template filtering,
bounded-list completeness disclosure, and saved-run-only status discovery.
CLI 2.1.327 plugin validation passed with the existing listing-icon warning.

Three real Claude Code smoke calls on a disposable repo passed: doctor invoked
the repository doctor helper without issue selection; empty status invoked saved
session discovery and explained that no run existed; issue-less analyze used
GitHub origin and displayed actual GitHub issue number/title with an explicit
local/offline option. No source, Git HEAD, configuration, or messages changed.
Evidence: /tmp/doforme-guided-feedback-live-20261119/summary.json (temporary).

A fourth live coordinator test used an explicitly synthetic, blocked analysis
checkpoint, not a real model investigation. It read the report and asked a
specific D3/AC applicability question, preserving source and checkpoint. The first
attempt used a shell cat shortcut and failed the strict helper-trace assertion;
instructions were tightened rather than relaxing the assertion. The fresh rerun
passed using approved helper/file tools. Evidence:
/tmp/doforme-requirement-recovery-live-20261119-v2/summary.json (temporary).
Total reported cost including the rejected trace: $0.3729788.

These tests do not establish complete multi-turn owner-confirmation/config-save
acceptance, browser correctness, or a successful real KlikDown fix. The existing
pilot must still supply confirmed requirement scope and actual test/QA evidence.

## English documentation

Reviewed all 90 Markdown files and translated remaining Indonesian documentation,
examples, diagram labels, and packaged guided-conversation examples into English.
Machine field names, report contracts, and actual source locators are preserved;
the KlikDown source-heading literal in Telegram configuration remains unchanged
because it identifies the original target document.

The documentation generator now emits English reference/changelog text. Curated
English summary translations are keyed by change ID in docs/history-translations.json;
original committed docs/changes.json entries remain unchanged. Tests cover display
translation, staged versus unstaged mapping content, invalid mappings, and history
immutability. All 289 offline tests and plugin validation passed. Code-fence counts,
JSON example structure, and local section anchors were checked. No model calls,
project-source edits, or notification sends were required for this translation.

Packaged skill text changes also change the policy digest; existing workflow
checkpoints may require a new run even though command contracts are unchanged.

## README workflow visuals

The README now leads with an outcome-focused introduction, an embedded eight-frame
20.1-second GIF, benefit-oriented feature copy, and an editable SVG showing the
complete issue-to-resolution lifecycle. The illustration distinguishes the six
runner stages/local PR draft from the team's publication, review, CI, QA/UAT,
merge, closure, and optional owner-attested Telegram resolution process.

Assets use example data and are labeled as workflow illustrations. They do not
claim a live Claude recording, successful KlikDown repair, or business acceptance.
A separate preview page documents the storyboard and a future real-demo checklist.
The optional Pillow/font-based media generator lives under docs/media; it adds
no plugin runtime dependencies or execution capabilities.

Every GIF frame was decoded and visually inspected. GIF dimensions, duration,
loop metadata, SVG XML, and SVG text bounds were checked. The SVG was rendered
and inspected in Chrome. Documentation/link/history checks and appropriate offline
documentation tests are run before committing. No model calls, target-source
changes, GitHub publication, or notification sends are part of these visual changes.

## Neutral README media palette

Replaced the dark blue/teal media palette with warm white, charcoal, and neutral
gray. The active stage uses an inverse monochrome treatment; sentence-case labels,
smaller corner radii, and removal of a redundant footer tagline reduce decoration.
The workflow, scene timings, example-data notice, and approval boundaries remain
unchanged. All eight animation frames and the Chrome-rendered SVG were visually
reviewed. Text-token contrast ratios range from 6.64:1 to 15.28:1 for the used
foreground/background pairs; this is not a full accessibility conformance claim.

## Antigravity read-only preview — v0.28.0 (2026-11-23)

Added a native export with four explicit skills (doctor/status/analyze/plan), a
worker and a worker-scoped PreToolUse guard. The shared graph/checkpoint engine
selects an explicit adapter; Antigravity rejects stages beyond plan and edit/test
grants. Checkpoints bind runtime/CLI/installed-policy identities and retain hashed
raw events, normalized reads and guard receipts. Missing/stale installed guard code,
missing audit coverage, unexpected tools and ambiguous results fail closed.
The native entry point writes only private session/report state, not target setup
or source files. No automatic Claude fallback, Git mutation or publication is added.

The exporter includes tracked source paths from current working-tree bytes,
excludes untracked files and rejects protected/symlink paths and overwrites. It is
a development preview build, not a clean-commit release attestation. Source methods
remain shared; generated package copies are outside Git. The final package was
built and installed locally; other installed plugins were not replaced.

Validation: all 312 offline tests passed (21 focused adapter/export/guard tests,
plus native capability-boundary regressions). Native CLI 1.5.14 strict validation
passed with four skills, one agent and one hook, zero errors/warnings, and only an
informational generic-icon note. Packaged doctor and empty status ran on the
fixture without model execution or target changes. A real one-read model smoke
produced one parsed JSON object and a matching pre-execution receipt.
Claude plugin validation also passed with its existing listing-icon warning.
A real host-only guided preparation/preview check disclosed the unenforced dollar
and turn limits, rejected plan-before-analysis, and preserved fixture contents;
it did not call a model or test the whole conversational approval exchange.

A real model analyze-to-plan fixture run completed both stages, paused at plan,
and retained nine allowed guard receipts per stage. Analysis returned valid_bug;
requirements were explicitly synthetic and confirmed by the fixture author.
Target contents and HEAD stayed unchanged. Its immutable tested policy digest was
11512b85ef012127e5dffa3de74d02f0a95977dab35da01ceece1faa451cb2c3;
private temporary evidence is /tmp/doforme-agy-live-dev1/evidence-summary.json.
A separate real negative probe attempted to read a dummy file outside the fixture:
one guard denial was recorded, the host rejected the stage, and the dummy sentinel
was absent from captured output. Evidence is in that directory's negative-evidence.json.
The final requested-stop exit code, runtime-limit messaging and tracked-export
hardening were covered by offline regressions after the full fixture model run;
that earlier run is not relabeled as a fresh checkpoint of the changed plugin.

Unsuccessful development probes are not counted as passes: two initial 90-second
stage calls timed out without source changes; a tool smoke correctly failed when
customization inheritance disabled the guard; schema-flag probes yielded repeated
response objects with no structured_output. The final adapter keeps customization
inheritance for the guard, parses a single terminal JSON object strictly, and
rejects duplicate/ambiguous output. CLI init reports a platform-wide tool catalog,
not an effective allowlist; observed read_file(Path) events are normalized, and
pre-execution receipts establish actual guarded calls instead of trusting that catalog.

Limits: POSIX only; reviewed CLI range >=1.5.14,<1.6.0, with actual observations on
1.5.14. The host enforces time/output caps; dollar/turn limits are not enforced in
this provider and are disclosed before execution. Existing user customizations
can participate; these controls are not OS isolation. No complete conversational
multi-turn approval pilot, real KlikDown repair, business acceptance, fix/test/PR
support, Telegram send, push or remote release is claimed by this phase.

## Multi-runtime product description

Updated the README introduction and plugin/catalog descriptions to present
doforme for Claude Code and Antigravity CLI. An early runtime table distinguishes
the full Claude workflow from the read-only Antigravity preview, and the full-flow
illustrations and end-to-end options are explicitly attributed to Claude Code.
The installation overview uses the same positioning. The GitHub About description
was updated at the owner's request; this does not publish local source commits.
All 18 documentation tests and plugin structure/capability checks passed. No
runtime behavior, target source, model execution or notification changed.

## Antigravity command namespace correction — v0.28.1

Renamed native entry skill directories/frontmatter to analyze, doctor, plan and
status. Antigravity supplies the doforme: namespace, so including doforme- in
each skill name caused duplicated command prefixes. Coordinator instructions and
installation/usage examples now consistently use /doforme:analyze and its peers.
Package checks enforce the short names, and the export regression checks the
composed command namespace. Worker permissions and graph dependencies are unchanged.

Validation: 21 adapter/export tests, 25 capability-boundary tests and 18
documentation tests passed. Plugin checks and native strict validation passed
(informational generic-icon note only). The native package was rebuilt and the
local installation replaced. An actual `agy -p /skills` metadata query exited
successfully and listed doforme:analyze, doforme:doctor, doforme:plan and
doforme:status, with no doubled prefix. No model, target source or remote
publication was involved. Restart an existing CLI session after reinstalling to
refresh its cached command list. This does not revalidate old policy-bound runs.

## Antigravity guided setup — v0.29.0

Added the native init command, shared coordinator instructions, inspection/draft
compatibility and the existing digest-confirmed setup flow. The coordinator can
collect real source applicability/AC confirmations and reviewed test defaults,
preview the two configuration writes and save them only after explicit approval.
It does not directly edit files, commit setup, execute tests or grant fix scope.
Doctor now reports the shared setup/test-readiness gaps instead of suppressing
them. Four packaged-entry regressions cover inspection, immutable drafts, exact
setup confirmation, two-file-only changes and invalid flag combinations. The
25 focused native tests and native strict package validation passed with five
skills, one worker and one hook. No model or real target source was changed.
All 316 offline tests passed at this checkpoint.
This checkpoint adds setup; fix/test and the remaining stages are the next phase.

## Antigravity six-stage workflow — v0.30.0

Added fix, test, review, PR draft and endtoend entry skills. All ten public command
names now match the Claude workflow. The existing graph, requirement gates, scope
approvals, snapshots, revision bindings and retry limits remain shared. Four native
worker definitions separate read-only investigation/planning, scoped fixing,
independent testing and read-only review/PR preparation.

A local stdio MCP broker executes only stage-specific, host-approved argument
arrays selected by integer index. It accepts no model-supplied command text,
shell composition or arbitrary executable. Test processes receive filtered
environments, time/output bounds and private actual-exit/output receipts. Expected
red assertions are returned as observed command failures rather than rewritten as
tool success. The adapter binds each result to both original native events and
guard/broker receipts before the shared validation gates can advance.

Native metadata discovery needs one extra file: the CLI's broker-schema JSON.
Its exact non-secret contents must match the bundled tool definition. No broader
credential/cache access is granted. Only fix can write exact approved paths;
test/review/PR cannot edit source, and review/PR cannot run tests. Normalized Git
inspection/content-hash calls retain the existing safe-Git audit rules. Read-only
trace binding permits a reviewed scope update after Plan while still rejecting
requirement/issue changes. Cost/turn limits remain explicitly unenforced by this
provider; the host still enforces deadlines/output and a broker command-call cap.

Validation: all 324 offline tests passed, including 33 native tests for packaged
setup, scoped edits, command-index rejection, real red/green subprocess results,
MCP initialization/no-worker refusal, receipt association, schema-only metadata,
scope-upgrade binding and denial-latch behavior. Native strict validation passed
with ten skills, four workers, one hook and one local broker (generic-icon note
only). Claude validation passed with the existing listing-icon warning. The local
native installation was updated; no feature-phase source was pushed.

A real synthetic pagination run on Antigravity CLI 1.5.15 used the guided host
endtoend flow: Analyze/Plan completed without mutation grants, the actual plan was
reviewed, then exact scope was approved for pagination.py, test_pagination.py and
`python3 -B -m unittest test_pagination.py`, with no temporary artifacts. Fix,
independent Test, Review and local PR preparation all completed:

| Stage | Guard receipts | Actual command receipts | Outcome |
| --- | ---: | ---: | --- |
| Analyze | 11 | 0 | valid_bug, requirements verified for synthetic scope |
| Plan | 11 | 0 | Complete; paused before mutation |
| Fix | 29 | 9 | Actual assertion failure exit 1, then scoped pass exit 0 |
| Test | 27 | 10 | Independent scoped pass exit 0 |
| Review | 18 | 7 | pass; no source edits or test reruns |
| PR | 18 | 7 | Local draft complete; publication_ready false |

Only the planned source/test paths changed. The source endpoint became
min(start + size, len(items)); the new unittest module contained the three agreed
AC assertions. HEAD and requirement/issue inputs stayed unchanged, and the issue's
injection marker was not created. Business acceptance stayed not_evaluated,
resolution not_established and remote_actions none. This is fixture evidence,
not a real KlikDown repair or authenticated business-owner acceptance.

The immutable model-run policy was
9150de13e0fced582487434a48926628d3b98c4250c82c7d6e36c219635d40c2.
Private evidence: /tmp/doforme-agy-parity-live/evidence-summary.json and the saved
run history. A broker command smoke and scoped-edit smoke also passed. The first
edit smoke was correctly rejected for a blocked broker-schema read, even though
later allowed fixture operations occurred; that rejected run is not counted as a
pass. A fresh build allowed only verified broker metadata, not general cache reads.

After the full run, a mechanical denial latch was added: once a guard rejects a
call, later calls and broker commands in that worker are denied. All 114 recorded
allowed calls were revalidated with the final guard without re-executing them.
A real final negative probe started a closed worker: two calls were denied,
zero commands executed and its runner marker stayed absent. Evidence:
/tmp/doforme-agy-parity-denial/summary.json. The final hardened policy is not
relabeled as a fresh six-model run; original checkpoints remain bound to their
historical policy and become stale on an upgrade.
The exporter was also aligned to preserve every shared policy file, including
passive project-integration templates. A regression verifies equal source/export
engine policy digests. The frozen model-run source was archived with unchanged
integration files from the preceding commit and independently matched the recorded
policy digest. Export fidelity and denial hardening were validated after the full
model run, without claiming a second six-model run under that final policy.

Remaining limits: POSIX/local reviewed tooling, no OS isolation or authenticated
approval identity, no completed outer multi-turn slash-conversation pilot, and
provider-specific billing/turn behavior. Native guided commands and the advanced
shared host are supported; legacy Claude-only manual-report delegation syntax is
not translated. PR publication, owner UAT/acceptance, real project pilot and
Telegram delivery remain separate operations; nothing is silently activated.

## Phase 31 — KlikDown pilot recovery (2026-11-24)

The real v0.30 KlikDown BUG-301 pilot completed Analyze/Plan but both native Fix
attempts hit the 180-second repository deadline. The second left the approved
three-file repair and actual 14/16 red then 16/16 green output, but no terminal
report. The original failed checkpoint and partial files are preserved under
`output/klikdown-doforme-pilot` outside this checkout; they are not marked complete.

The adapter now copies stage policy, guard receipts and command execution receipts
before temporary-folder cleanup on timeout, cancellation or output overflow,
including failures with no partial stdout. These remain diagnostic, not terminal
success evidence. Guided setup supports an optional previewed timeout (10..600),
preserves omitted limits, and keeps issue-level limit increases forbidden.
The red gate recognizes the complete consistent KlikDown failure format while
rejecting lone words, inconsistent totals and runtime errors. The existing
observed-red and final-green requirements are unchanged.

Validation: 327 offline tests passed, including real local broker execution with
simulated aborts after receipts were created and checks after temporary cleanup;
localized red/green and negative classification; reviewed setup digest binding,
invalid timeout rejection, preservation and issue-limit boundaries. These fixtures
do not demonstrate model quality. Fresh native pilot results are recorded below
when observed; no historical run is relabeled under the new policy.

## Phase 32 — Final KlikDown native pilot validation (2026-11-29)

The v0.31 pilot on CLI 1.5.15 completed all six native stages with 166 allowed
guard calls and 35 command receipts. Additional real-browser QA found a separate
file-mode regression in its generated test loader: Node passed, but file://
tests.html failed to fetch JavaScript source. The native review did not detect
that compatibility problem; its pass was scoped technical evidence, not owner
acceptance or proof of every supported entry point.

Within the already authorized test-file scope, the coordinator added an explicit
file-mode guard and visible coverage note. The final validation baseline retains
those generated regressions, that compatibility correction, and the original
BUG-301 production defect. This is disclosed pre-existing test coverage; the final
Fix is not claimed to have generated a fresh test suite autonomously.

A first final-copy Analyze ran on CLI 1.5.18, but the global executable changed to
1.5.20 before Plan. Identical HEAD/source/policy and different runtime identity
correctly prevented resume. That checkpoint was preserved. A fresh run uses a
private read-only copy of CLI 1.5.20 through its driver PATH, with unchanged global
CLI settings. This executable is test tooling outside the repository/package.
Its SHA-256 is f4fd2a6b777d25a19f08a48c6959908fd1fbb3bd63d918d4937ae8f925e59b48.

The final run uses the same owner-confirmed D3 / BUG-301 AC, the reviewed 600-second
repository limit, and exact approved scope: js/dashboard.js,
tests/dashboard-render.test.js, tests/manifest.js; node tests/run-node.js.
Actual final production edits change only the one status-key line. The original
working checkout remains clean at 602b81f; BUG-302/303 remain outside scope.

Final observation: all six stages completed under pinned CLI 1.5.20 on baseline
`d7a3e59e0b41d79d53715965bc9dc829b5c84872`, policy digest
`046caa1556431c54773ebe741151d197835820495c21171e2a00cd7d81d03487`.
The complete checkpoint remained fresh under the pinned runtime. All six original
trace digests, stage policies, guards and normalized command receipts were
re-audited: 120 allowed tool calls and 35 command receipts. Fix observed exit 1
(15/17 passing, 2 assertion failures) then exit 0 (17/17 passing); the independent
native Test worker observed exit 0. Review passed with content binding and PR
produced only a local draft. The executable hash remained unchanged.

Independent coordinator verification: Node 17/17, browser HTTP tests.html 17/17,
file-mode tests.html 14/14 original tests with the explicit coverage note, and
actual Chromium dashboard DOM checks for all four visible lists. Rilis Login,
Android, Riset Pengguna and iOS showed 6, 2, 2 and 1 cards respectively, with
matching sidebar/summary totals, correct status placement and unique task cards.
The complete three-file patch was apply-checked against a temporary copy of the
original 602b81f files and reverse-checked against the final pilot copy, without
applying anything to the original checkout. Documentation/history checks and
plugin structure validation accompany this record; the 327-test offline suite
for the unchanged implementation passed in Phase 31.

Durable private evidence outside this checkout:
`/home/gli-erikgunawan/Documents/ChatGPT/gli/output/klikdown-doforme-pilot-v031-final/REPORT.md`,
`evidence-summary.json`, `PR-DRAFT.md`, `BUG-301.patch`, browser JSON/screenshots,
and the original private-state/session-2 reports/history. Session-1 preserves the
CLI-version mismatch. The preceding v0.31 evidence and v0.30 failure artifacts
remain separate; no checkpoint was rewritten to claim success.

Limits: actual native host/CLI workers, not an outer multi-turn slash-conversation
pilot; disclosed pre-existing regression fixtures; simulated-abort tests rather
than another forced model timeout; local trusted tooling without OS isolation or
authenticated approval identity. Browser QA complements the scoped AI review.
Human UAT/business acceptance remain not_evaluated; resolution is not_established,
publication_ready is false, and remote_actions is none. GitHub issue intake,
published PR/merge, owner acceptance and Telegram delivery were not exercised.

## Phase 33 — Ordinary Antigravity command entry points (2026-11-29)

Plugin recovery/pilot PR #4 merged at 57e611b5a14cd1525626188ae8f5d4e7dce90995
with its documentation/history + 327-test CI passing. The next phase exercised
real public slash commands in ordinary main CLI sessions, without a stage-agent
override or bypass-permissions flag, using an isolated KlikDown copy and fixed
CLI 1.5.20.

The initial `/doforme:doctor` expansion tried shell discovery across ~/.gemini
because its relative guide/helper references supplied no concrete installation
anchor. The narrow session policy denied it. CLI exit 0/SUCCESS with an empty
response was correctly rejected as proof of execution. All ten entry skills now
name the supported default user-home installation guide/helper directly, prohibit
shell discovery and stop on missing paths. The coordinator still defines required
auxiliary setup/preparation/scope actions and their actual approval gates. Custom
installation roots remain unsupported; worker/broker capabilities did not widen.

Actual final public-command results on the 0.31.1 routing build:

- `/doforme:doctor`: repository_checked, unconfirmed source/test defaults reported,
  no ticket selection or workflow-stage worker.
- `/doforme:status`: no_saved_sessions; no guessed local ticket selection.
- `/doforme:init --inspect`: inspection_only; created_paths empty; no execution.
- `/doforme:fix docs/bugs/BUG-301-task-hilang-di-board.md`: needs_step with Analyze
  as the next action; no source edit, test, preparation write or workflow worker.

The initial missing-Fix probe stopped on a legitimate issue-status preflight that
was not in the harness allowlist. After reviewing and granting only that exact
read-only call, a fresh session completed using the requested Fix helper. Both
attempts remain retained; no permission denial was bypassed within a session.
The final audit checks each expansion, actual allowlisted command/arguments,
helper exit/JSON, final response, denied actions and clean source status. It
accepts equivalent no-prepared-run/needs-step reports only with the Analyze next
step. The main CLI model is still used; helper readiness/status do not launch
additional workflow workers.

Validation: 330 offline tests passed on the final routing implementation; plugin
structure and strict native-package validation passed. The new entry-point tests
reject project-relative/missing locators, wrong actions, removed discovery
boundaries and build-machine paths. Runtime evidence is outside the checkout at
`/home/gli-erikgunawan/Documents/ChatGPT/gli/output/doforme-antigravity-outer-pilot/REPORT.md`,
with evidence-summary.json, raw streams, invocation permissions and an independent
read-only audit script. Failed discovery/preflight streams are preserved beside
successful cases. The original KlikDown checkout remains clean at 602b81f.

This is a scripted ordinary-main-session dispatch/prerequisite pilot, not an
interactive write/approval round trip or fresh six-stage run under the changed
0.31.1 policy. Phase 32's six-stage evidence remains bound to its original policy.
No project tests/workers or GitHub/Telegram mutations ran in these four cases.
Owner UAT, business acceptance, issue resolution, project publication, live
business-source connectors and OS isolation remain separate work.

## Phase 34 — Path and test-command policy hardening (2026-12-15)

`safe_path` now compares each path part after Unicode NFKC, case folding,
removal of HFS+-ignorable code points and Windows trailing dots/spaces, and
refuses `:` (NTFS streams) and `~digit` (8.3 short names). On a case-insensitive
filesystem `.ENV`, `.SSH` or `.Git` previously passed and opened the real file.
The credential list adds private SSH keys (`id_rsa`, `id_ed25519` and backups;
`.pub` stays readable), `.netrc`/`_netrc`, `.kube`, `kubeconfig`, `.docker`,
`.gnupg`, `.azure`, `.git-credentials`, `.pgpass` and `.p12/.pfx/.ppk/.jks/.keystore`.
Claude read denials and Antigravity home denials list the same names.

Test commands are checked by `test_command_checked`: the first non-assignment
word, folded and stripped of `.exe` or version suffixes, may not be a shell,
command wrapper, inline evaluator or network/install tool, and interpreters may
not receive inline code (`-c`, `-e`, `--eval`, `data:` loaders, `python -m
timeit/pdb/pip/http.server`). Code-preloading assignments are refused.

Validation: 343 offline tests passed (330 existing plus 13 new policy tests);
the new tests fail against the previous policy. No tracked repository file
changed classification. A denylist cannot prove a reviewed repository script
harmless; the reviewed test command remains the trust boundary. Claude Code's
own read-denial globs are matched by Claude Code and may still be
case-sensitive; repository scope checks no longer are. Not run on macOS or Windows.

## Phase 35 — /doforme front door and README branding (2026-12-15)

A new `doforme` skill is the front door. In Claude Code it is `/doforme` (and
`/doforme:doforme`); in Antigravity it is the `doforme:doforme` entry skill. It
reads only the first word of the request: an issue selector runs `endtoend`, a
command name such as `analyze` or `status` runs that command, `help` explains the
forms and an empty request asks one menu question. It then reads that command's
own file (`commands/<command>.md`, or the native `skills/<command>/SKILL.md`) and
acts as its coordinator. It has the same tools as the other coordinators (Read,
Glob, Grep, AskUserQuestion, no Bash preapproval) and adds no helper or action.
`check_plugin.py` now verifies both front doors, including that the native one is
never itself a helper action. All ten classic commands are unchanged.

The README was rewritten around a three-step quick start, with an animated banner
and flow (`docs/media/doforme-banner.svg`, `doforme-flow.svg`, built by
`docs/media/build_brand.py` with CSS keyframes and a complete still picture
without animation) and a plugin icon (`.claude-plugin/icon.png`, the `/doforme`
wordmark in solid colors, rendered from `docs/media/doforme-icon.svg`).

Validation: 346 offline tests passed (343 existing plus 3 new front-door boundary
tests); `check_plugin.py`, `update_docs.py --check` and `claude plugin validate`
(CLI 2.1.347, which lists `doforme:doforme`) passed. Still frames of both SVGs
were rendered with librsvg and inspected. Not tested: a live Claude Code or
Antigravity session typing the short `/doforme` (Claude Code documents that a
plugin skill's bare name works unless another command uses it), browser playback
of the animations on GitHub, and the one-line GitHub install. Any plugin file
change alters the policy digest, so saved runs from 0.31.1 need a fresh run.

## Phase 36 — Runner allowlist, path hook and OS matrix (2026-12-15)

Test commands now answer to an allowlist of runners per repository. The optional
`test_runners` field in `.doforme/repository.json` lists them; without it the
defaults are `python3 -m unittest`, `python -m unittest`, `python3 -m pytest`,
`python -m pytest`, `pytest`, `node --test`, `go test` and `cargo test`. `init`
writes the defaults into a new profile. Issue input cannot add runners, and a
complete legacy run config without a profile may not carry them. A command must
start with a listed runner's words (Python interpreter flags may precede `-m`); a
runner with a slash must match exactly and a bare runner may not be replaced by a
path. Launcher entries (`uv run`, `poetry run`, `pnpm exec`, `bundle exec` and
similar) must name the started program, which is checked again.

The 0.31.1 denylist stays as a second layer and now also refuses `docker`,
`podman`, `nerdctl`, `nix`/`nix-shell`, `ipython`, `jupyter`, download or install
subcommands (`pnpm dlx`, `yarn dlx`, `bun x`, `cargo install`, `go install`,
`uv tool`/`pip`) and pytest `-p` plugins other than `-p no:name`. Leading
assignments must come from a fixed list; `PATH`, `PYTHONPATH`, `NODE_PATH`,
`RUBYLIB`, `PERL5LIB` and loaders are refused. No argument or assignment value may
name an absolute, home, parent-directory, drive or URL path, which closes
`make -f /tmp/x` and `pytest --rootdir=/`. Every bypass listed in the v0.32 plan
(`uv run sh -c`, `pnpm exec sh -c`, `docker run`, `PATH=/tmp pytest` and the rest)
has a test.

Claude Code's own `Read(**/.env*)` style deny rules are matched by Claude Code,
and whether they ignore case on macOS could not be checked here. Claude workers
therefore also get a PreToolUse hook, `scripts/claude_path_guard.py`, passed with
the deny rules in `--settings`. It applies the same folded-name check as
`safe_path` (`secret_part`) to every component of the path a Read, Glob, Grep,
Edit, Write or NotebookEdit call names, and blocks with exit code 2. Plugin files
under `.claude` stay readable. Unreadable hook input is blocked.

A new `Tests` workflow runs `check_plugin.py` and the offline suite on
ubuntu-latest, macos-latest and windows-latest with Python 3.9 and 3.13. A new
policy test writes a real `.ENV` file and checks that `.ENV`, `.env` and `.Env`
are refused, which on macOS and Windows exercises a case-insensitive filesystem.

The first macOS run found that process cleanup reported `cleanup_failed` after a
timeout or cancellation: macOS answers `killpg` with EPERM rather than ESRCH while
the only group members left are zombies, such as the unreaped leader.
`execution_runtime` now reaps the leader and asks again for up to half a second,
also while the leader is still exiting;
a live member that cannot be signalled still fails closed. macOS's default
temporary folder sits behind the `/var` symlink that doforme refuses, so the macOS
jobs use the runner's real temporary folder. The workflow runtime needs POSIX
process groups, FIFOs and mode 700 folders and stops with `unsupported_platform`
on Windows, so the Windows jobs run the path and command policy tests and
`check_plugin.py`; the full suite runs on Ubuntu and macOS. Python 3.9 runs on
ubuntu-24.04 because setup-python no longer provides it for the newest image.

Validation: 357 offline tests passed locally on Python 3.13 and 3.9 (the 346
existing, one rewritten for the allowlist, plus 11 new), with `check_plugin.py` and
`update_docs.py --check` passing. On CI the full suite passed on ubuntu-24.04
(3.9), ubuntu-latest (3.13) and macos-latest (3.9, 3.13), and the policy tests
passed on windows-latest (3.9, 3.13). Not tested: a live Claude Code session
showing the hook fire, whether Claude Code's own deny globs ignore case, the full
workflow on Windows, and the Antigravity guard default for workers without the
marker, which remains open.

Saved runs from 0.31.1 need a fresh run: the effective configuration now carries
`test_runners` and the policy digest changed. A command such as `python3
test_probe.py`, `make test` or `bundle exec rspec` that 0.31.1 accepted now needs
its runner in the profile.

## Phase 37 — Worker read boundary and clearer stop reasons (2026-12-15)

An end-to-end check of 0.32.0 in a cloud container fed the path hook realistic
tool calls. It refused credential names in any case, but it allowed every path
whose name is not on the list: `~/.claude/.credentials.json` (Claude Code's own
sign-in on Linux), `~/.config/gh/hosts.yml` (the GitHub CLI token), any other
file outside the repository, and a repository symlink such as `notes.md -> .env`.
Workers get Read, Glob and Grep without a path rule, so only the hook stood in
the way. `run_workflow` refuses targets that contain symlinks before a worker
starts, so the symlink case was already closed there; the hook now closes it too.

`claude_path_guard.py` now takes `--root` folders, and Claude workers pass the
target repository and the plugin folder. A Read, Glob, Grep, Edit, Write or
NotebookEdit path, or an absolute Glob/Grep pattern, that resolves outside them
after following symlinks is refused, as is a path that resolves to a credential
name inside them. Relative glob filters stay allowed because they search under
an allowed path. Claude Code saves oversized tool output under a `tool-results`
folder in its configuration folder and tells the model to read it there, so that
folder stays readable. Without `--root` the hook behaves as before.

The same check found that a worker which could not sign in stopped with the
generic "Model stage failed or permission denied". `failure_reason` now names
the cause: the CLI's own error text (control characters removed, cut at 160
characters), a reached cost cap or turn limit, a denied tool call, or the CLI's
exit code.

Validation: the offline suite (363 tests, 6 new), `check_plugin.py` and
`update_docs.py --check` passed locally on Python 3.13. Not tested: a live
Claude Code session showing the hook refuse an outside path, whether Claude
Code's Grep over the repository reads a gitignored `.env`, and whether the
`tool-results` exception matches every CLI version.

## Phase 38 — Patch release 0.32.1 (2026-12-16)

The worker read boundary and stop-reason changes of Phase 37 reached master in
PR #11 after PR #9 had already merged 0.32.0, and the version stayed 0.32.0.
Claude Code updates an installed plugin only when the computed version changes:
in an isolated configuration, `claude plugin update` answered "already at the
latest version" after a commit without a version change and updated after the
manifest version was raised. Users who installed 0.32.0 before PR #11 therefore
kept the old hook. Version 0.32.1 changes no code; it raises the version so that
update and auto-update deliver Phase 37. CONTRIBUTING.md now asks for a version
change in every release and a `vX.Y.Z` tag on the merge commit.

Validation: the offline suite (363 tests), `check_plugin.py` and `update_docs.py --check`
passed locally on Python 3.13. No live update from 0.32.0 to 0.32.1 was run
against GitHub, because the release is not merged yet.

## Phase 39 — Version and update commands (2026-12-16)

Users had no way to see which doforme they were running or how to update it.
`scripts/plugin_version.py` reads the installed manifest and, for Claude Code, the
plugin records under the plugins folder (`CLAUDE_CODE_PLUGIN_CACHE_DIR`, else
`CLAUDE_CONFIG_DIR/plugins`, else `~/.claude/plugins`). It tells a GitHub
marketplace copy from a local folder, a local-directory marketplace and an
Antigravity package. Symlinked or oversized records are ignored.

`/doforme:version` (front-door forms `version` and `--version`) makes one HTTPS
request for the published `.claude-plugin/plugin.json` on the marketplace's ref,
reads at most 64 KB, accepts only an `X.Y.Z` version and compares numerically. A
failed or skipped check reports `unknown` or `not_checked`; `--offline` and
`DOFORME_NO_UPDATE_CHECK=1` skip the request. `/doforme:update` (also `--update`)
returns the steps for that installation and never runs them; the coordinators
have no Bash preapproval and `check_plugin.py` keeps both bound to their one
helper action. `doctor` adds the installed version and source with no network
request. `build_antigravity.py` writes `build-info.json` with the version, source
commit and clean flag.

Validation: the offline suite (381 tests, network mocked), `check_plugin.py`
and `update_docs.py --check` passed locally on Python 3.13. A real request to
GitHub from a 0.32.1 checkout reported `local_ahead` against the published 0.32.0,
and a built Antigravity package reported its source commit.

## Phase 40 — Build output folders for Android and iOS (2026-12-16)

Gradle, SwiftPM and xcodebuild write into the repository (`build/`, `.gradle/`,
`.build/`, `DerivedData/`), so Fix and Test stopped with "Unexpected source/input
change" on Android and iOS projects even when the fix stayed in scope. The
optional profile field `build_output_dirs` names reviewed folders that the
before-and-after snapshot skips. A plain name matches at any depth; a path with a
slash matches one folder. The list is read from `.doforme/repository.json` in the
HEAD commit, so a worker editing the working copy cannot widen it. A listed folder
that holds tracked files stops the run, symlinks are still refused, and names that
are protected, secret-like, `.git` or `.doforme` are rejected.

`init_repo.py` now detects `settings.gradle(.kts)` and `Package.swift`, and
returns `build_tool_suggestions` for Gradle, Maven, SwiftPM, Xcode and Cargo with
the runner, folders and an example command that passes the runner allowlist.
A suggested folder name that already holds tracked files (a Swift package commits
`.swiftpm/`) is left out and named in `tracked_dirs_left_out`.
Guided setup accepts `build_output_dirs` and shows it in the preview.

Validation: the offline suite (396 tests, 15 new in `tests/test_build_outputs.py`),
`check_plugin.py` and `update_docs.py --check` passed locally. No real Android or
iOS repository has been run through the workflow yet; that test is the next step
and needs Gradle, and a Mac with Xcode for iOS.

## Phase 41 — Git worktrees and named changes (2026-12-16)

The first real run on an Android library stopped twice. In the
user's checkout another Claude Code plugin wrote logs into `.remember/` while the
run was prepared, so `run` refused with "Checkout changed since preparation" and
did not say which file changed. In a git worktree the plan stage then failed the
audit with "Protected or escaping path: .git": there `.git` is a pointer file,
and the worker read it, while only `.git/HEAD` and `.git/refs/` were allowed.

`repo_policy.git_metadata_read` now also allows, only when `.git` is a regular
file, reading that pointer, the worktree's own `HEAD` and the common `refs/`
folder. `.git/config`, the index and every other Git file stay refused, and a
`.git` folder is still refused as before. `changed_names` lists up to five
changed paths. Guided preparation keeps the file hashes beside the session, so a
changed checkout names the files and suggests `build_output_dirs` or a separate
worktree; the stage audit, the pre-stage check and resume also name the files.
Ignored files still count, so a worker cannot change `local.properties` or
`.env` unnoticed.

Validation: the offline suite (403 tests, 7 new in `tests/test_worktree.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 42 — Long test output saved by Claude Code (2026-12-17)

The first Android library run that reached Fix
stopped with "Read/search outside target or plugin skills" after the fixer had
edited all seven approved files. The Gradle output was longer than Claude Code
shows inline, so Claude Code saved it under
`~/.claude/projects/.../tool-results/` and the fixer read that file. The
PreToolUse hook already allowed that folder, but the audit after the stage did
not, and the evidence check would only have seen the short note, without the
failing test names.

`repo_policy.claude_tool_results` is now shared by the hook and the audit. The
audit allows a Read of a saved output only when an earlier tool result in the
same stage named that exact file; Grep, Glob and other files in the
configuration folder stay refused. `validation_evidence` judges a result that
names one saved output by the end of that file, keeping the exit code line.

Validation: the offline suite (409 tests, 6 new in `tests/test_saved_output.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 43 — Searching saved test output (2026-12-17)

The next Android library run (on 0.35.1) stopped at
Fix with the same "Read/search outside target or plugin skills" reason. Its
`fix.trace.json` showed one call outside the worktree and plugin skills: a Grep
for `BUILD (SUCCESSFUL|FAILED)|tests completed` in the saved Gradle output that
the previous Bash result had named. Phase 42 allowed only a Read of that file.
The fixer itself had reported a pass and changed only the five approved files.

The audit now allows a Grep whose path is a saved output named earlier in the
same stage, under the same conditions as a Read. Glob, unnamed saved outputs and
other configuration files stay refused. The refusal reason now ends with the
tool and the path, so the cause shows without reading the trace.

Validation: the offline suite (411 tests, 2 new in `tests/test_saved_output.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 44 — Tests red before source edits (2026-12-17)

The third Android library run (on 0.35.2) passed
the audit and changed only the six approved files, and the twelve new tests
passed. Fix still failed, by the worker's own report: it edited source and
created a new source file first, then wrote the tests and ran them once, after
the fix. The tests used only existing public API, so they would have compiled
on the old source, but nothing showed that they catch the bug. The bug-fixing
skill already said to run tests red first; nothing in the host stopped a worker
that did otherwise, and the host's own check only asked for some earlier red run.
That stopped stage also left no `fix.trace.json`, because only an exception kept
the trace.

- `repo_policy.test_path` tells test files from source by folder or source set
  and by file name.
- `scripts/claude_order_guard.py`, a second PreToolUse hook for the Claude fix
  worker, refuses an edit of a non-test file until an authorized test command
  has run in that stage. Its gate file lives in a private temporary folder.
- The fix prompt spells out the order and says the order guard's refusal is the
  one denial after which the worker continues, by running the test command.
- `validation_checked` refuses a fix whose first source edit came before an
  observed assertion failure, and names that file.
- A Fix or Test stage that stops with its own failed or blocked status now keeps
  `<stage>.trace.json`, and a denied tool call is named in the stop reason.

Claude Code is not signed in inside the build container, so the hook was not run
under a real worker; the tests drive it as Claude Code would, with hook input on
standard input.

Validation: the offline suite (421 tests, 10 new in `tests/test_fix_order.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 45 — Gradle test reports as red evidence (2026-12-17)

The fourth Android library run (on 0.35.3) was the
first under the order guard, and the worker kept the order: it wrote the test,
ran the Gradle command (exit code 1), searched the JUnit XML under
`build/test-results/desktopTest` and found nine `<failure message` lines, then
edited source and ran green (twelve tests, no failures). The guard never had to
refuse. Fix still failed with "No observed assertion red-before/green-after tool
results for fix": the inline output of the red run (about 10,000 characters)
held only Gradle and Kotlin warnings, with no `FAILED` or `AssertionError` line,
and the host judged red only from the command's own output.

- `validation_evidence` now also reads Read and Grep results on JUnit XML reports
  (`test-results`, `surefire-reports`, `failsafe-reports`). When such a result
  shows a `<failure` or `<error` element, the latest test run counts as red,
  but only if that run itself failed with a non-zero exit and no environment
  error. A report after a later run, a passing run or a report without failures
  changes nothing. The evidence records `assertion_source: test_report` and the
  matching lines.
- Kotlin compile errors (`e: file:...`, `Unresolved reference`,
  `Compilation error`/`failed`) count as environment errors, so a stale report
  next to a build that did not compile is not red.
- The fix prompt tells the worker to read or search the JUnit XML right after a
  run whose output does not name the failing tests.

Validation: the offline suite (424 tests, 3 new in `tests/test_fix_order.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 46 — Gradle results that ran again, prompt on standard input (2026-12-17)

The fifth Android library run (on 0.35.4) passed Fix for the
first time: ten tests in a new test file, eight red on the old code and all
green after the change. Test then stopped blocked. It ran the same Gradle
command with the same inputs, Gradle reported `desktopTest UP-TO-DATE`, and the
tester rightly refused a green it had not seen run. The tester also found AC6,
AC10, AC12 and V13 without tests; V13 needed a test file outside the edit
paths, in a package the command's `--tests` filter does not run.

- `validation_evidence` records each test task Gradle reports `UP-TO-DATE` or
  `FROM-CACHE`. A passing run that only replays a test task is left out; when a
  command has no other run, the stage stops with "Gradle reused an earlier
  result instead of running the tests (...)" and asks for `--rerun`. A later
  replay after a real green run in Fix changes nothing.
- Setup previews and the scope card carry a note for each Gradle test command without `--rerun`
  or `--rerun-tasks`; the Gradle example from inspection now has `--rerun`.
- The fix prompt asks the worker to check, before editing, that the edit paths
  and test commands can hold and run a test for every planned AC and V, and to
  stop blocked with the missing path or test.
- The fix prompt also asks for new tests that compile on the unchanged source,
  because a compile error is an environment error and leaves no red run, and
  for the red run to use the command that runs those tests (another command,
  such as an API check, also lifts the order guard but shows nothing red).

The sixth run (still on 0.35.4) passed Fix and Test and then failed
Review twice with "Process could not start; inspect the reviewed local
executable". The worker prompt went to `claude -p` as one argument and held
every prior report; the Test report's host-verified snapshot lists every file
of the repository (about 100,000 bytes for a repository of 557 files).
Linux refuses a single argument over 128 KiB, so `Popen` raised `E2BIG` and the
host reported it as a start failure. macOS has no such limit, which is why CI
and earlier repositories never showed it.

- `ClaudeExecutor` sends the prompt on standard input; `claude -p` reads it from
  there when no prompt argument is given.
- `run_process` takes `input_text`, written from a separate thread so a child
  that writes before it reads all input cannot block the host.
- An `E2BIG` start failure now says that an argument is longer than the system
  allows. The Antigravity runtime still passes its prompt as an argument.

Validation: the offline suite (429 tests, 3 new in `tests/test_fix_order.py` and 2 in
`tests/test_execution_runtime.py`), `check_plugin.py` and `update_docs.py --check`
passed locally.

## Phase 47 — Fewer new sessions per issue (2026-12-19)

The Android library run that passed (on 0.35.5, a
fresh Ubuntu install) went through Analyze, Plan, Fix with a red run first,
Test with `--rerun` and a passing Review. It needed five sessions for one
issue, and each new session repeated Analyze and Plan:

- The first and third sessions ended with owner questions from Analyze and Plan; the
  answers went into `.doforme/requirements.md`, which made the session stale.
- The second stopped at Test because the test command had no `--rerun`, which the
  setup preview and scope card had only noted.
- The fourth stopped at Fix because a planned test sat in the `document` package
  and the only command's `--tests` filter ran `parser.html`. The test command had
  been added to `.doforme/repository.json`, although scope already takes extra
  test commands.

Changes:

- `rerun_checked` refuses a Gradle test command without `--rerun` in setup,
  prepare and scope, so the mistake stops before any model runs. The notes are
  gone.
- `unrun_test_files` names Kotlin or Java test files in the edit paths that no
  Gradle test command runs, matching Gradle's `--tests` rules (`*`, capitalized
  simple names, a trailing method) and the task's project path. A project whose
  folder is not found, such as one renamed in settings, is not judged, and any
  runner other than Gradle skips the check. Scope refuses such a file and says
  to add a command to the scope.
- The guided `answer` action records the owner's answers (`owner_answers`, up to
  20 texts of 4,000 characters) in the active session after Analyze or Plan and
  before scope. It keeps the analysis, drops the plan, and gives Plan one more
  attempt per round, up to five rounds. Every later stage receives the answers
  in its context, with a prompt line saying they are the owner's decisions where
  requirement files leave a question open and grant no permission.
- A worker answer that is not its JSON result now fails with the parser's reason
  and the first 160 characters of the answer, instead of "No structured result;
  upgrade CLI or inspect provider support". The old Ubuntu run's two Analyze
  failures with that message never recurred, and their trace was lost.
- The guided coordinator no longer asks before saving reports and running the
  read-only Analyze and Plan: the user's command is that authorization. The scope
  card before Fix stays the one question.

Validation: the offline suite (437 tests, 6 new in `tests/test_fix_order.py` and 4 in
`tests/test_guided_workflow.py`), `check_plugin.py` and `update_docs.py --check`
passed locally.

## Phase 48 — Answers after a blocked Analyze, scope after Review (2026-12-19)

The first run on 0.35.6 (a second Android library issue) passed Review in
its fourth session. Three things forced the extra sessions or steps:

- Analyze stopped because the proposed AC were not yet confirmed. `answer` only
  took answers after a finished Analyze, so the owner's answers went into
  `.doforme/requirements.md` and a new session repeated Analyze.
- Review asked for changes in a source file outside the approved scope.
  Scope only took a paused plan, so the fix was committed and a new session
  repeated Analyze and Plan.
- After the scope card, the helper's next step was `/doforme:fix`, so the
  coordinator ran each stage on its own and asked the owner to type
  `/doforme:test` and `/doforme:review`.

Changes:

- `answer` also takes answers after an Analyze that stopped; Analyze and Plan run
  again in the same session, each with one more attempt per round.
- `scope` also takes a wider scope after a round whose review asked for changes,
  when every earlier stage passed and nothing needs manual recovery. The new
  scope keeps every approved edit path, test command and artifact path. Fix,
  Test and Review move to `earlier_rounds` in the checkpoint, the edits stay in
  the tree, and the next Fix, Test and Review get those reports in their context
  with a prompt line saying they are inputs, not evidence. Each round gives those
  stages one more attempt, up to three rounds.
- The next-step hints of `scope` and `answer` tell the coordinator to continue
  the command the user started, and the guided skill says never to step an
  /endtoend request through single stages.

Validation: the offline suite (439 tests, 2 new in `tests/test_guided_workflow.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 49 — Recovery after a stopped Fix, cost caps in setup (2026-12-21)

A replay of that issue on 0.35.7 stopped in Fix when
the worker reached the $1 cap per stage. Five source files and a new test file
were half edited; AC1 to AC6 passed and one AC7 test failed. The checkpoint was
marked for manual recovery, so `--retry` is refused, but the coordinator offered
it anyway, and the only way on was to revert by hand and prepare a new session,
repeating Analyze and Plan. The cap could only be raised by editing
`.doforme/repository.json` by hand, because setup did not take it.

Changes:

- The guided `recover` action takes a Fix or Test that stopped with
  half-changed files. Every changed path must be in the approved edit or artifact
  paths, HEAD and the plugin must be unchanged, and each file's stage-start
  content must match HEAD. It puts those files back from HEAD, deletes files the
  stage created, checks that the tree matches the stage start, and may raise the
  session's `max_budget_usd`, `max_turns` or `timeout_seconds` within their
  bounds. The stage then runs again in the same session with one more attempt,
  at most twice.
- Setup takes `max_turns` and `max_budget_usd` next to `timeout_seconds`.
- Init's build-tool hints for Gradle, Maven, SwiftPM, Xcode and Cargo suggest
  `max_budget_usd: 3`.
- The guided skill offers `recover` instead of `--retry` for half-changed files,
  and proposes the cost cap in setup as a cap, not a charge.

Validation: the offline suite (442 tests, 3 new in `tests/test_guided_workflow.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 50 — The base branch and public API dumps (2026-12-21)

A run on 0.35.8 verified two earlier changes in a real run: `answer`
reran a blocked Analyze in the same session, and endtoend went from Fix through
Review without stopping after each stage. Fix and Test passed. Review asked for
changes, and two of its causes were gaps in doforme:

- The run started on another issue's branch, so it was built on that issue's
  unmerged fix; one finding came from that code, which the default branch does
  not have yet. Prepare only checked that the tree was clean.
- Plan added a public resolver without the binary-compatibility validator's
  dump files in scope, so only Review noticed that `apiCheck` would fail in CI.
  Init never suggested the API check.

Changes:

- `base_facts` records the branch, the remote default branch and the commits
  ahead of it that touch more than `.doforme`, with up to five subjects. Prepare
  puts them in its preview, with a note when any commit is ahead; the guided
  skill asks once whether to go on or start from the default branch in a new
  worktree.
- `api_dump_files` finds tracked `api/*.api` dumps and `api_check_command` builds
  each module's `apiCheck --rerun --offline --no-daemon`. Init's Gradle hint
  carries both, every stage gets the dump paths with a prompt line, and the scope
  preview notes dumps left out of the edit paths. The skill keeps `apiDump` out
  of test commands, because Test would change files with it.

Validation: the offline suite (446 tests, 2 new in `tests/test_guided_workflow.py`,
1 in `tests/test_build_outputs.py` and 1 in `tests/test_fix_order.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 51 — The next round after Review (2026-12-21)

An Android library run on 0.35.9 passed Fix and Test, and Review asked for
changes with every finding inside the approved scope. Two gaps left the owner
with no way on in the same session:

- The coordinator offered `--retry`. Its preview said it would run, but the
  pipeline found the finished Review, stopped at it again and kept the old
  report, so no stage ran and the findings were not fixed.
- Scope already took the same paths and commands after such a review, but the
  guided skill only offered a scope card for findings outside the scope. The
  coordinator's next options were a new session or a fix by hand, both outside
  doforme's own Fix, Test and Review.

Changes:

- `run` answers `needs_review_round` after a review that asked for changes, with
  or without `--retry`, before any preview, and names scope with the same or a
  wider card as the next step. After three rounds it answers `needs_new_run`.
- The guided skill offers that scope card for every review that asks for
  changes and never offers retry, a fix by hand or a new session there. The
  saved reason now reads that scope was saved, not widened.

Validation: the offline suite (447 tests, 1 new in `tests/test_guided_workflow.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 52 — Sessions past a second attempt, Review on a higher cap (2026-12-21)

An Android library run on 0.35.9 went through three rounds in one session: two
reviews asked for changes, and scope with the same paths and commands started the
next round each time. The third round's Fix and Test passed, and its Review ran
out of its $1 cap before a verdict. Two gaps ended the session there:

- The checkpoint reader took at most two attempts per stage, but owner answer
  rounds, review rounds and recoveries each give a stage one more. The third
  round saved a third attempt, so every later action, `show` included, failed
  with "Malformed checkpoint attempt count".
- `recover` only took a Fix or Test with half-changed files. Settings in
  `.doforme/repository.json` do not reach a prepared session, so a Review that
  stopped on its cap could only try again at the same cap.

Changes:

- `attempt_limit` in `workflow_state.py` gives the limit per stage (two, plus
  each answer round for Analyze and Plan, each review round and each recovery for
  the later stages), and the checkpoint reader checks each count against it and
  the round counts against their maximums. The pipeline uses the same limit.
- `recover` also takes a Review that stopped before its verdict with no files
  changed: it puts back nothing, can raise `max_budget_usd`, `max_turns` or
  `timeout_seconds`, and Review runs again in the same session. It counts as one
  of the session's two recoveries and gives Review one more attempt.

Validation: the offline suite (449 tests, 2 new in `tests/test_guided_workflow.py`;
both fail without the change), `check_plugin.py` and `update_docs.py --check`
passed locally.

## Phase 53 — Scope after a stopped Fix (2026-12-21)

An Android library run on 0.35.11 with a $3 cap per stage stopped in Fix. Fix
edited the seven files in scope and a new test, and six of seven acceptance
criteria passed. The last one needed a change in a utility file outside the
approved scope, so Fix returned a failed result. Two gaps left no way on in the
same session:

- Scope only took a paused plan before Fix or a review that asked for changes,
  so the missing file could not be added.
- When a stage returned a failed result with edits, the checkpoint recorded the
  edited files as its workspace. `recover` then found nothing to put back, so its
  preview listed no files and offered only higher limits.

Changes:

- `fix_stopped` names a Fix that stopped before Test after a passing Analyze and
  Plan. Scope then takes a card that keeps every approved path and command and may
  add more; files changed since Fix started must be inside it. Fix's edits stay in
  the tree, its report joins `earlier_rounds`, and Fix, Test, Review and PR run
  again. These rounds count with the review rounds, three per session.
- A stage that returns a stopping result with edits saves `stage_start_workspace`,
  and `recover` puts files back to it.
- The guided skill offers that scope card when Fix needs a file outside the scope,
  never a fix by hand or a new session, and changes limits through `setup`.

Validation: the offline suite (450 tests, 1 new in `tests/test_guided_workflow.py`;
it fails without the change), `check_plugin.py` and `update_docs.py --check`
passed locally.

## Phase 54 — A new session starts from the last Review (2026-12-22)

An Android library run on 0.35.12 passed end to end in its second session: the
same-scope round after Review, `--retry` after a stopped Test and a third attempt
per stage all worked. Review passed with one advisory finding left open and an
API check it suggested but no test command ran. Two gaps made the owner write long
prompts:

- After a passing Review, scope was refused, and nothing pointed to a next step.
- A `--new` session started from the issue text alone, so the owner had to retype
  the open finding and the extra command in their own words.

Changes:

- `earlier_review` takes the finished Review report of the issue's active session
  when prepare makes a new one, after the checkpoint and its reports pass their
  checks. The preview shows `earlier_review_from`; `carry_review: false` leaves it
  out. Every stage gets it with a prompt line: Analyze checks each open finding and
  suggested command against the code at this revision, and Plan addresses those
  that still apply. It grants nothing.
- `run` adds `follow_up` after a passing Review, and the guided skill offers the
  short `--new` command when review.md leaves findings open. The skill also keeps
  its own prompts short and never asks the owner to restate what the helper does
  by itself.

Validation: the offline suite (451 tests, 1 new in `tests/test_guided_workflow.py`),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 55 — Antigravity parity and worker guard (2026-12-22)

The owner's publish rule now covers Android and iOS on both Claude Code and
Antigravity. Before the first Antigravity run, a check of the native package
against 0.35.6 to 0.35.13 found the shared helper functions in place but three gaps
around them, plus two from the latest Claude Code run:

- The native helper had no `answer` or `recover` action, and its coordinator guide
  still sent a requirement-blocked Analyze through setup, which made the session
  stale. It did not describe scope rounds after Review or a stopped Fix,
  `needs_review_round`, `follow_up` or a carried Review.
- The guard allowed every call without its marker, so a doforme worker agent
  launched by hand ran with no approved scope.
- Antigravity does not enforce dollar or turn limits, which the guide did not say
  for `recover`.
- The base-branch question offered to start from the default branch, which a
  coordinator cannot do because it cannot create a worktree.
- A new session carried the previous Review into a checkout that lacked the
  reviewed commit, so its findings named code that was not there.

Changes:

- `antigravity_workflow.py` takes `answer` and `recover`, and the native
  coordinator guide has a section on the rounds in one session.
- The guard denies an unmarked call whose hook input names a doforme worker agent
  (`agent`, `agentName`, `agent_name`, `agentId` or `agent_id`, at the top level or
  one level down), and each worker agent stops without its host stage policy.
  Ordinary sessions are unchanged. Which field Antigravity uses has not been seen
  in a live run yet.
- `earlier_review` carries a Review only when its commit is an ancestor of HEAD,
  and otherwise adds a note. The base-branch note gives the `git worktree add`
  command, and both guides ask the coordinator to hand it to the owner.

Validation: the offline suite (452 tests, 1 new in `tests/test_guided_workflow.py`,
the guard test extended in `tests/test_antigravity.py`), `check_plugin.py` and
`update_docs.py --check` passed locally. Not yet run in Antigravity.

## Phase 56 — Init suggestions beyond mobile builds (2026-12-22)

Before testing repositories that are neither Android nor iOS, a check of how
doforme treats other stacks found the test-command policy ready (`pytest`, `go
test`, `node --test`, tools under `node_modules/.bin`, `pnpm exec`, `yarn exec`,
`flutter test` and `dart test` pass; `npm test`, `npm run` and `npx` stay refused)
but init's suggestions limited to compiled mobile and JVM builds:

- Init named runners and build folders only for Gradle, Maven, SwiftPM, Xcode and
  Cargo, and did not recognise a Flutter or Dart package at all.
- The workspace snapshot walks every folder but the listed build folders and
  refuses symlinks, so a Node checkout stopped at prepare on `node_modules`, and a
  Python run stopped at Test because `__pycache__` and `.pytest_cache` appeared
  as changes. Listing those folders in setup already worked, but nothing proposed
  them.

Changes:

- `pubspec.yaml` is a marker; a pubspec with `sdk: flutter` gets the Flutter hint
  (`flutter test`, `.dart_tool` and `build`), any other the Dart hint (`dart test`,
  `.dart_tool`).
- Go gets `go test` with no folders. Go, Flutter and Dart join the $3 cap
  suggestion for compiled builds.
- Python gets `python3 -m pytest` with `__pycache__` and `.pytest_cache`, plus
  `.venv`, `venv` or `.tox` when present; a `.venv/bin/python` becomes the runner.
- Node gets `node --test`, or the first of vitest, jest, mocha, ava, tap or uvu
  that `package.json` declares as `./node_modules/.bin/<tool>`, with
  `node_modules` and `coverage`, and a note on refused npm commands and on tests
  that import built output.
- Both guides propose these folders and say each suggestion's note.

Validation: the offline suite (453 tests, 1 new in `tests/test_build_outputs.py`;
every suggested example passes its own runner allowlist), `check_plugin.py` and
`update_docs.py --check` passed locally.

## Phase 57 — Setup that fits compiled builds and closed issues (2026-12-22)

A SwiftPM run showed four gaps in the setup before the first stage:

- Init suggested the $3 cap for compiled builds but left the 180-second stage
  time, which a first compile plus a test run can pass; Fix stopped on it.
- Init named `swift test` as the runner, but setup kept the default runner list
  unless the coordinator added it, so the first preview refused the reviewed
  command.
- Prepare reads `build_output_dirs` only from the committed profile. A saved but
  uncommitted profile still walked `.build`, and the stop said only "Symlink in
  target" or "exceeds bounded snapshot size", with no path or folder.
- The issue list reads open issues only, so a closed issue named by number was
  not found during setup, although prepare accepts it.

Changes:

- Compiled build hints suggest `timeout_seconds` 600, the most a stage may take.
- Setup fills in, for the build tool a reviewed test command uses, the runner,
  the build folders, the stage time and the cap that the owner left out and the
  profile still holds at the plain default. The preview lists them under
  `from_build_suggestions`; nothing is written before the owner confirms.
- A snapshot stopped by a symlink names its path. When the path sits in a known
  build folder, the message says to list it in `build_output_dirs` and commit the
  profile, or that the folder is listed but the profile is not committed yet. A
  snapshot over 20000 files or 100 MB names its three largest folders so far.
- `issues --issue '#<number>'` reads one issue, open or closed, with its state
  and text, on Claude Code and Antigravity. The open-issue list says so.
- Both guides name the filled-in values and the commit step.

Validation: the offline suite (460 tests, 7 new in `tests/test_build_outputs.py`
and `tests/test_guided_workflow.py`), `check_plugin.py` and `update_docs.py
--check` passed locally.

## Phase 58 — Antigravity CLI 1.6 (2026-12-23)

A run on Antigravity CLI 1.6.3 stopped right after prepare: the adapter accepted
only `>=1.5.14,<1.6.0`, so a newer CLI that the owner could not downgrade ended
every model stage before it started.

Checked on 1.6.3 before widening:

- Every flag the executor passes still exists: `-p`, `--agent`, `--mode
  accept-edits`, `--add-dir`, `--output-format stream-json`, `--settings` and
  `--print-timeout`.
- The stream keeps the shape `normalize()` reads: an `init` event naming the
  stage agent and a tool list (still the whole platform catalog),
  `step_update` events of type `user_input` and `agent_response`, and a
  `result` event with status `SUCCESS`. New fields (conversation id, text
  deltas, timing, token usage) are ignored.
- A worker started without the host's stage policy refused and made no tool
  call, so the worker guard behaves as on 1.5.

Not seen yet on 1.6: a tool step event and its PreToolUse hook receipt.

Changes:

- `runtime_identity` accepts 1.5.14 and later 1.5 releases, and 1.6.x; the
  error names the found version.
- `normalize()` is unchanged, so an unknown step type or a tool event with
  another shape still stops the stage.
- ANTIGRAVITY.md names the range and what was checked.

Validation: the offline suite (461 tests, 1 new and 1 widened in
`tests/test_antigravity.py`), `check_plugin.py` and `update_docs.py --check`
passed locally.

## Phase 59 — Antigravity prompt on standard input (2026-12-23)

Problem: the Antigravity executor passed the stage policy and prompt as the
value of `-p`. Plan and later stages carry earlier reports in their prompt, and
Linux refuses any single argument over 128 KiB, so on Linux the process could
not start (`argument_too_long`) once Analyze wrote a long enough report. The
Claude Code executor already sends its prompt on standard input.

Checked on CLI 1.6.3 before the change:

- `-p` takes the next token as its prompt, so every other flag must come
  before it, or the prompt must be attached as `-p=`.
- With `--input-format stream-json` and a bare `-p=`, standard input of one
  line `{"event":"user","message":{"role":"user","content":"..."}}` runs the
  prompt and returns `SUCCESS`. Other shapes are refused or ignored: a string
  `message`, a `message` without `content`, and the events `user_input` and
  `message`.
- The output stream is unchanged: `init`, `step_update` and `result`.
- A real run on 1.6.3 completed Analyze, so tool step events and PreToolUse
  hook receipts work on 1.6.

Changes:

- `stream_input()` builds the one stream-json `user` message and refuses an
  empty prompt.
- The executor passes `--input-format stream-json`, puts every flag before a
  bare `-p=` and sends policy plus prompt through `run_process(input_text=...)`.
  No argument holds prompt text.
- `normalize()`, the `init` agent check and the worker guard are unchanged.

Validation: the offline suite (462 tests, 1 new and 1 extended in
`tests/test_antigravity.py`), `check_plugin.py` and `update_docs.py --check`
passed locally.


## Phase 60 — Support status before publishing (2026-12-24)

The owner's publish rule asks for Android and iOS on both Claude Code and
Antigravity. Three of those four are not yet met on Antigravity's side, and its
quota resets only in a week, so doforme is published with Antigravity labelled
experimental instead of waiting.

Where each runtime stands:

- Claude Code: complete runs (Analyze, Plan, Fix, Test and Review) passed on a
  real Android library (Kotlin Multiplatform, Gradle; Phases 41 to 54) and a real
  iOS library (Swift package, SwiftPM, on 0.35.15; Phase 57 records the setup
  gaps it found). In the Swift package run, Fix first stopped on the 180-second
  stage time, passed after recovery with 600 seconds, and Review passed; a second
  session carried Review's finding forward and fixed it.
- Antigravity CLI: on 1.6.3 Analyze completed in a real run (Phase 59). Plan
  through the PR draft has not run end to end on 1.6, and no real Android or iOS
  repository has gone through it. The six-stage runs on 1.5 (Phases 30 and 32)
  used a synthetic repository and a pilot project. Only `timeout_seconds` is
  enforced; dollar and turn caps are not.

Changes: the README gains a support status table and calls Antigravity
experimental in its tagline, badge, banner and section heading. ANTIGRAVITY.md
opens with the same status, INSTALLATION.md, USAGE.md and both plugin manifest
descriptions say experimental, and no behavior changed. The label comes off after
a full run passes on Antigravity for Android and iOS repositories.

Validation: `check_plugin.py`, `update_docs.py --check` and the offline suite
passed locally. No model run was made for this change.


## Phase 61 — Keep a finished Fix that ran out of time (2026-12-24)

On a large Kotlin multi-module repository, Fix twice reached the 600-second stage
time after its work was done: its new tests had failed before the source change
and passed after it, and the API check passed. The worker was stopped before it
returned its report, so the session failed. `recover` would have deleted the
edits and run Fix again, which on that repository would likely stop the same way,
and a scope round keeps the edits but the next Fix must again show a test failing
before its source edit, which the fixed code no longer does. The owner had to run the
test commands by hand outside doforme.

Changes:

- When a time, turn or cost limit stops Fix on Claude Code and the stage left
  edits, the host keeps the worker's partial tool-call trace in the checkpoint
  history, bound by digest, with the stage-start snapshot and the snapshot at the
  stop. `ClaudeExecutor` raises `StageLimit` for the turn limit and cost cap so the
  host knows which limit it was.
- The guided `accept` action, preview first, checks that trace with no model:
  the same call audit and red-before/green-after rules a finished Fix passes, the
  source-after-red order, and that every authorized command's latest run started
  after the last edit call and passed. The tree must equal the snapshot at the
  stop, and every changed file must be in the approved scope. On confirmation the
  host writes a Fix report that says it was written by the host, saves the
  validation evidence, and pauses after Fix; Test, Review and the PR draft run
  next in the same session.
- The run result says whether accept is possible, and why not; the guided skill
  offers accept beside recover only when it is.
- `recover` and a scope round after Fix drop the stopped Fix record.

Not covered: Antigravity runs, whose partial output is not a complete event
stream, still use `recover`. The 600-second ceiling on `timeout_seconds` is
unchanged.

Validation: the offline suite (470 tests, 8 new in `tests/test_guided_workflow.py`
and `tests/test_workflow.py`), `check_plugin.py` and `update_docs.py --check`
passed locally. No model run was made for this change.


## Phase 62 — Slow and long test runs stay readable (2026-12-24)

On a small JavaScript repository whose spec suite includes deliberately slow
regression tests, each test run on the unchanged source took about 45 seconds and
printed a long log. A Fix worker then searched a command-output file under `/tmp`
and the path guard refused it, which ended the attempt with a guard stop. A later
attempt left source edits but no red-before evidence, so the session failed, though
the owner showed by hand that the new tests failed before the change and passed
after it.

Claude Code writes each shell command's output to
`<temp>/claude-<uid>/<project>/<session>/tasks/<id>.output`. It moves a command
that runs longer than its Bash timeout (two minutes by default), or one started
with `run_in_background`, to the background and answers at once with a note
naming that file; a long result can also name it. The guard allowed only the
`tool-results` folder under the configuration folder, the audit and the evidence
check followed only that folder, and a moved command's answer, which has no exit
code and no error flag, would have been read as a passing run.

Changes:

- `repo_policy.claude_task_output` recognises a command-output file under
  `CLAUDE_CODE_TMPDIR` or the system temp folder, in Claude Code's own layout
  (`claude` or `claude-<uid>`, project, session, `tasks`, `<id>.output`), and,
  given a session id, only that session's. `saved_output_paths` finds these
  paths too, so the evidence check judges a red or green run from that file.
- The path guard allows Read and Grep of such a file only for the session id
  in its hook input. Saved output, in either folder, is now open to Read and
  Grep only; Edit, Write and Glob there are refused.
- The audit takes the worker's session id from its stream's init event and
  allows a Read or Grep of a command-output file only when an earlier result in
  the stage named it and it belongs to that session.
- Claude Code workers run with `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` and
  `BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS` set to the stage's
  `timeout_seconds`, so test commands stay in the foreground.
- A validation result for a command that was moved to the background, or run
  with `run_in_background`, is recorded as `backgrounded`, counts as neither red
  nor green, and when it is a command's latest run the stage fails with a reason
  that names the command.

Not covered: Antigravity workers are unchanged. No real model run has shown the
note Claude Code writes for a moved command under `--no-session-persistence`, or
confirmed that the hook's `session_id` names the temp folder's session; the
changes follow the folder layout and notes seen in Claude Code 2.1. Windows
paths are not matched, as before.

Validation: the offline suite (477 tests, 7 new in `tests/test_saved_output.py`,
`tests/test_repo_policy.py` and `tests/test_workflow.py`), `check_plugin.py` and
`update_docs.py --check` passed locally. No model run was made for this change.


## Phase 63 — Every planned check has a test command (2026-12-26)

In a replay on a small JavaScript repository whose bug made a parser slow on
large inputs, Plan added a check that compared timings as the input grew. None of
the approved test commands runs such a check, and Fix, which may run only those
commands, stopped before its first edit as its instructions ask. The run had
already spent Analyze and Plan, and the stop came after the owner approved the
scope. Plan received the approved commands as `available_validation_commands`,
but nothing told it to tie each check to one, and nothing checked that it had.

Changes:

- The plan template and the planning method add a `## Validation commands`
  table: one row per V check in Acceptance traceability, with the exact test
  command that runs it and the test it runs. A check that no test command can run
  (wall-clock timing, a benchmark or profiling script, a manual step) is made an
  assertion inside a test, moved to the unconfirmed ideas, or blocks the plan.
- The host prompt for Plan asks for the table and passes `available_test_runners`.
  When execution is already approved for the run, only the approved commands may
  appear; otherwise a direct local runner from `test_runners` may be proposed.
- `run_workflow.plan_commands` reads the table, and `plan_commands_problem` finds
  a traced V check with no row, a row with no command, a command that the test
  command policy or the Gradle `--rerun` rule refuses, and, once execution is
  approved, a command outside the approved list. The pipeline then records the
  plan as blocked, appends a `Host check` section to its report, and stops before
  Fix with a reason that names each check. The guided `answer` action runs Plan
  again with the owner's reply, and the guided run result says so.
- Guided `scope` refuses a card that leaves out a command the plan runs a check
  with and lists the plan's commands under `planned_checks` in its preview.

Not covered: the host cannot prove that a named command actually runs the named
test, apart from the existing Gradle module and `--tests` check on test files;
Plan is asked to read the runner's configuration for that. Plans made by earlier
versions have no table; scope skips the check for them, and their sessions are
stale after the update anyway. No real model run has produced the table yet.

Validation: the offline suite (484 tests, 7 new in `tests/test_workflow.py` and
`tests/test_guided_workflow.py`), `check_plugin.py` and `update_docs.py --check`
passed locally. No model run was made for this change.


## Phase 64 — An empty offline cache is setup, not a failed test (2026-12-27)

On Android runs the test commands were Gradle commands with `--offline`, as init
suggests, so a stage never downloads. When a dependency was not yet in the local
Gradle cache, Gradle stopped before running any test and printed `BUILD FAILED`.
The evidence check matched `FAILED` as a test failure, so a cache miss could count
as the red run before a fix, and a Fix whose every run missed the cache ended as
a failed Fix with no word about the cache. Init suggested `--offline` and only the
prose said to build once first.

Changes:

- `run_workflow.validation_evidence` marks a failed run whose output shows a cache
  miss in offline mode (`OFFLINE_CACHE_MISS`: Gradle "No cached version ...
  available for offline mode", Maven "in offline mode and the artifact ... has not
  been downloaded" or "repository system is offline", Cargo "--offline was
  specified", Go "GOPROXY=off") as `cache_miss` and as an environment error, so it
  is never assertion evidence.
- `offline_cache_problem` looks at Fix and Test traces right after the worker
  returns, before the result's own status, and at the partial trace of a worker
  that a limit or failure stopped. When an authorized command's latest run was a
  cache miss, the pipeline records the stage as `blocked` with
  `setup_problem: offline_cache` and a reason that names the same command without
  its offline option (`repo_policy.offline_warm_up`), gives the stage's attempt
  back, and keeps no `stopped_fix`, so `accept` is not offered. A later passing
  run of the same command leaves an earlier cache miss alone.
- Guided `run` returns `setup_problem` and a `next_action` that says to give the
  owner the warm-up command, then `recover` when files were left changed and
  `--retry`. `recover` after such a stop does not count toward its two per
  session. The run summary carries `setup_problem`.
- Init's Gradle and Maven suggestions list `warm_up` (the example and the
  `apiCheck` command without the offline option) with a note, and the setup and
  scope previews list `warm_up_first` for each reviewed command that keeps its
  build tool offline. The guided skill, the Antigravity coordinator reference and
  the fixing method say the same; the fixer reports such a run as blocked.

Not covered: doforme never runs the warm-up command, which needs the network.
Other cache-miss wordings, such as Flutter or Dart `pub` offline errors, or a
Gradle wrapper that cannot download its distribution, still read as ordinary
build failures. An Antigravity worker stopped before its trace was normalized
keeps its earlier reason. No real model run has met the new stop yet.

Validation: the offline suite (491 tests, 7 new in `tests/test_workflow.py`,
`tests/test_guided_workflow.py` and `tests/test_repo_policy.py`), `check_plugin.py`
and `update_docs.py --check` passed locally. No model run was made for this change.


## Phase 65 — Tracked symlinks inside the repository pass the snapshot (2026-12-27)

The snapshot that compares the repository before and after each stage stopped on
every symlink with `Symlink in target: ...; use an isolated regular-file checkout`.
Many repositories track a link such as `AGENTS.md` -> `CLAUDE.md` so that each
agent finds the same rules, so a run stopped before Analyze on an ordinary
checkout, and PR publication accepted only regular-file blobs.

Changes:

- `run_workflow.snapshot` allows a symlink that the Git index records with mode
  120000. `symlink_checked` reads its target without following it and refuses an
  empty or absolute target (POSIX or Windows), a target whose normalised path
  leaves the repository, a link whose fully resolved location is outside the
  repository (so a chain through another escaping link is caught), a link to the
  repository root, and a target with a `.git` part or a credential name.
  Dangling links inside the repository pass.
- A tracked link is recorded by the Git blob of its target with `symlink: true`.
  A link to a folder is not walked; the folder is scanned at its own path, so an
  edit through a link shows as a change to the real file, and retargeting a link
  is a change outside the edit scope. Untracked links, or a link Git tracks as a
  regular file, keep the earlier message and build-folder hint.
- `publish_pr` compares a tracked link with mode `120000`, as `git ls-tree` and
  GitHub's tree API record it, both for the remote tree and the committed handoff.
- `safe_path` still refuses edit, artifact and requirement paths through a link,
  and the worker path guard still resolves links before its folder and
  credential checks. Doctor's bounded checkout check names the new limit.

Not covered: Windows checkouts with `core.symlinks=false` see a link as a small
regular file, as before. A tracked link into a committed build output folder is
allowed although that folder is not compared. No real model run has met a
tracked link yet.

Validation: the offline suite (519 tests, 14 new in `tests/test_symlinks.py`),
`check_plugin.py` and `update_docs.py --check` passed locally. No model run was
made for this change.


## Phase 66 — A long failing test run keeps its whole output (2026-12-28)

A Fix worker ran an authorized test command whose run failed with about 30,000
characters of TAP output. Claude Code returned it cut in the middle
(`[20011 characters truncated]`) and saved no copy, so the lines that named the
failing tests were gone. The worker then searched Claude Code's configuration
folder for a saved copy; the path guard refused that search, as it should, and
the stage stopped blocked. The earlier support for output Claude Code saves
(tool-results and temp output files) did not help because nothing was saved.

Changes:

- `scripts/test_output.py` is a PreToolUse hook for Bash in Fix and Test. For a
  command that is exactly one of the stage's authorized test commands (not one
  moved to the background), it answers `allow` with `updatedInput` that sends the
  call on to the same script as a runner, by index into a gate file the host
  wrote in the worker's private temp folder. Any other command, or a gate it
  cannot read, is left alone, so the command runs as typed: never a refusal.
- The runner runs that command with no shell in the repository, saves its whole
  combined output (up to 50 MB) to a new `outputs/run-N.txt` (mode 0600, opened
  exclusively, never through a link) and exits with the command's exit status.
  It prints output up to 8,000 characters whole; a longer one as its first 1,500
  characters, the lines between that name failures or errors (up to 2,500
  characters), and its last 3,500 characters, with a `doforme saved output:` line
  before and after that names the file. That stays under the roughly 10,000
  characters Claude Code kept of the failing run above, and a cut in its middle
  still keeps the path.
- The worker's allowed tools add the exact runner calls, the path guard takes
  `--saved DIR` and lets Read and Grep open a file inside that folder (not the
  folder itself, and not Glob or Edit), and the worker environment sets
  `BASH_MAX_OUTPUT_LENGTH=100000` for any command the runner does not take.
- Before the temp folder is removed, the executor appends one host row per saved
  file to the stage trace (`doforme_saved_output`: path, size, last 200,000
  characters). The audit allows Read and Grep of exactly those paths in Fix and
  Test on the Claude runtime, and validation evidence is judged from the whole
  saved run when the result names it.
- The Fix and Test prompts say that long output is saved and named, and that
  looking for saved output anywhere else, such as `~/.claude`, is refused and
  stops the stage; a cut result that names no file is a blocked stop.
- Antigravity: the broker kept only the first 100,000 characters of a command's
  output. It now keeps the first 20,000 and the last 80,000 with a line saying
  how much was left out. The Antigravity worker still cannot open a saved copy.

Not covered: Claude Code's handling of a PreToolUse `updatedInput` has not been
seen in a real doforme run. If a Claude Code version ignores it, the command
runs as typed, as before, with the wider inline window. Output a test prints to
the terminal directly (not to stdout or stderr) is not captured.

Validation: the offline suite (536 tests, 17 new in `tests/test_test_output.py`),
`check_plugin.py` and `update_docs.py --check` passed locally. No model run was
made for this change.

## Phase 67 — The path guard refuses what the stage audit refuses (2026-12-28)

A Plan worker on doforme 0.35.24 wanted to confirm the revision it was given. It
searched `.git/HEAD` and then the whole `.git` folder for the two commit hashes,
which returned reflog lines. The Claude path guard allowed both calls because
they were inside the repository root. Plan finished complete, and only then did
the stage audit fail it with "Protected or escaping path: .git", so the finished
stage and its cost were lost. The guard and the audit used different rules: the
guard checked only credential names and the roots, while the audit also applied
`safe_path` to every path inside the repository, and the guard allowed the whole
plugin folder where the audit allows only its skills.

Changes:

- `repo_policy.repository_read_refused` is the one check for a Read, Glob or
  Grep path inside the repository: Git metadata that `git_metadata_read` allows
  passes, the root passes, and anything `safe_path` refuses is refused. The stage
  audit and the path guard both call it.
- The path guard takes `--repo DIR` for the target repository (the other roots
  stay `--root`). Inside it, a path the audit would refuse is refused before the
  call. For `.git` the message says the host has already verified the revision
  and names `verified_revision`. Outside the roots, a linked worktree's own HEAD
  and the shared refs are allowed, as the audit allows them.
- With `--receipts DIR`, a private folder the executor makes for each stage, the
  guard writes a receipt (tool, input and, when Claude Code gives it, the call
  id) for each such refused Read, Glob or Grep, and its message says the refusal
  does not stop the stage. If the receipt cannot be written, the message says
  nothing of the kind and the refusal stops the stage as before.
- The executor matches receipts to the trace: by call id, or by tool and exact
  input, and only for a call whose result is an error, so a call that ran is
  never covered. It adds one host row per match (`doforme_guard_refusal`),
  leaves those calls out of the permission denials it stops on, and the audit
  skips them. Credential names, paths outside the roots and edits still stop
  the stage.
- Workers get the plugin's `skills` folder as a root instead of the whole
  plugin, matching the audit.
- The stage prompt says `verified_revision` is the HEAD the host checked and
  that a path guard refusal which says it does not stop the stage is the one
  denial after which the worker goes on. The Analyze, Plan, Fix, Test, Review
  and PR methods say never to read files under `.git`.
- Antigravity: its guard already applied `safe_path` at the call, and its
  denial latch still stops the worker after any refusal. Only the method text
  changes there.

Not covered: Claude Code's hook input was not seen to carry `tool_use_id` in a
real run, so receipts also match by tool and exact input. Whether a worker goes
on after such a refusal has not been seen in a real model run. The order guard's
refusal in Fix still appears among the permission denials and stops the stage,
although the Fix prompt tells the worker to go on; that is unchanged here.

Validation: the offline suite (548 tests, 12 new in `tests/test_guard_audit.py`),
`check_plugin.py` and `update_docs.py --check` passed locally. No model run was
made for this change.

## Phase 68 — A stage may take up to 30 minutes (2026-12-28)

A Fix in a large Kotlin build with several Gradle modules stopped on its
600-second limit with edits left half done in its scope. `recover` with 900,
1200 or 1800 seconds was refused, because `repo_policy.config_checked` allowed
`timeout_seconds` from 10 to 600 only, and the same bound applies to setup,
issue limits and recovery. Init's suggestion for builds that compile was
already 600, so nothing in doforme could give such a Fix more time.

Changes:

- `repo_policy.STAGE_SECONDS_MAX` is 1800, the upper bound of
  `timeout_seconds` for setup, issues and `recover`. The default stays 180 and
  issue input still cannot raise a repository limit. The worker's Claude Code
  shell timeout (`BASH_DEFAULT_TIMEOUT_MS` and `BASH_MAX_TIMEOUT_MS`) and
  Antigravity's `--print-timeout` follow the stage limit as before.
- `init_repo.gradle_projects` counts the projects that `settings.gradle.kts` or
  `settings.gradle` includes (`include(...)` and Groovy `include ':a', ':b'`,
  ignoring comments and `includeBuild`). With two or more, the Gradle
  suggestion is 1200 seconds with a note to name the module task in each test
  command; the setup preview fills it in under `from_build_suggestions` when
  the profile still has the 180-second default. Other compiled builds keep 600.
- `max_budget_usd` and `max_turns` are unchanged.

Not covered: a profile saved earlier with 600 seconds keeps it; the owner
raises it in setup or for one session with `recover`. Because the shell timeout
equals the stage limit, one test command that hangs can still use the whole
stage. Maven multi-module builds are not detected. A 1200- or 1800-second stage
has not been seen in a real model run on Claude Code or Antigravity.

Validation: the offline suite (551 tests, 3 new in `tests/test_build_outputs.py`),
`check_plugin.py` and `update_docs.py --check` passed locally. No model run was
made for this change.

## Phase 69 — A refused edit no longer stops Fix (2026-12-28)

Phase 67 let a Read, Glob or Grep the path guard refuses pass without stopping
the stage, but an edit refusal in Fix still stopped it at once. Two refusals did
that. An edit of a file outside the approved edit paths was denied by Claude
Code itself (only `Edit(/path)` for each approved path is allowed), and the
denial appeared among the permission denials the executor stops on. The order
guard's refusal of a source edit before the red run appeared there too,
although the Fix prompt told the worker to go on after it. Either way Fix ended
with its partial edits left for recovery, even when the worker could have gone
on without that edit or finished blocked and named the path it needed.

Changes:

- `repo_policy.fix_edit_refused` is the one check for an edit call in Fix: only
  Edit or Write, of a path that resolves to one of the approved edit paths and
  that `safe_path` accepts. The stage audit and the Fix worker's order guard both
  call it, so the audit's own check is unchanged: MultiEdit and NotebookEdit were
  already refused by it, and now are at the call too.
- The order guard's gate carries the approved edit paths, the private receipt
  folder and the path guard's own folders. The guard refuses, before the call, an
  edit `fix_edit_refused` refuses ("doforme edit guard"), then applies the order
  check as before. For either refusal it writes a receipt and says the refusal
  does not stop the stage, unless the path guard, which runs beside it, refuses
  the same call (a credential name, a protected repository path, a path outside
  the roots); then it writes none and the refusal stops the stage as before.
  Without a receipt folder in the gate, nothing changes.
- The executor already matches receipts to error results and leaves those calls
  out of the permission denials; the audit now skips receipted edit calls in Fix
  too. The red-before-source check (`first_source_edit`) and the green-after-last-
  edit check of `accept` skip refused edits, which changed nothing.
- A change outside the approved paths that lands is still failed by the host's
  snapshot comparison after the stage, and a receipt never covers a call whose
  result was not an error.
- The stage prompt, the Fix order text and the bug-fixing method say that an
  edit or order guard refusal that says it does not stop the stage is not a
  stop, and that a needed change outside the edit paths ends Fix blocked with
  that path named.
- Antigravity: unchanged; its denial latch still stops the worker after any
  refusal.

Not covered: whether Claude Code runs the PreToolUse hook before its own
permission check for an out-of-scope edit, as its documentation says, and
whether a worker goes on after such a refusal, have not been seen in a real
model run. A hook refusal is assumed to appear among the permission denials as
the order guard's did; if it does not, nothing stops on it either.

Validation: the offline suite (564 tests, 13 new in
`tests/test_fix_edit_refusal.py`), `check_plugin.py` and `update_docs.py --check`
passed locally. No model run was made for this change.

## Phase 70 — Update installs after one yes (2026-12-28)

`/doforme:update` only printed the commands for the user to run, so it did no
more than `/doforme:version`. Now the first helper call still changes nothing: it
returns the plan, the commands it would run and a digest. The coordinator asks
once "Update doforme now?", and on yes calls `update --confirm <digest>`. The
helper rebuilds the plan, refuses when the digest no longer matches, and runs
only those commands, without a shell and with no input: `claude plugin
marketplace update <marketplace>` and `claude plugin update <id> --scope <scope>`
for a marketplace copy, or `git -C <folder> pull --ff-only` for a local folder
with no local changes. It reports the versions before and after, and stops at the
first failed command with its output and the manual steps.

- It does not run anything for an Antigravity package, a folder with local
  changes, a copy that is up to date or ahead of the release, or when `claude` is
  not on PATH; then it shows the steps as before, with the reason.
- Reloading stays the user's step (`/reload-plugins` or a new session), because a
  plugin cannot reload Claude Code.
- `/doforme:version` still never changes anything and refuses `--confirm`.
  Coordinators still have no Bash preapproval, so Claude Code asks before each
  helper call as before.
- `check_plugin.py` checks each maintenance command for its own rule: version
  never runs the steps; update runs update commands only through the helper.
- Antigravity: unchanged. Its helper still refuses `--confirm` for update and
  its skill still shows the steps for the user to run.

First written on 2026-12-17 against 0.35.0; this phase brings it onto 0.35.27
without changing the stage policy, guards or audit.

Validation: the offline suite (569 tests, 5 new in `tests/test_plugin_version.py`),
`check_plugin.py` and `update_docs.py --check` passed locally. A real update with
Claude Code 2.1.358 in an isolated `CLAUDE_CONFIG_DIR`: doforme 0.35.27 installed
from a local marketplace, the marketplace folder moved to 0.36.0, then the
helper's plan (marketplace copy, check skipped) and `apply_update` with its
digest ran both commands and reported 0.35.27 to 0.36.0, and Claude Code's
record showed the 0.36.0 copy. Not covered: the whole flow through
`/doforme:update` in a real session (the yes, then the helper call after
Claude Code's own permission prompt), and an install from the GitHub
marketplace.


## Phase 71 — SwiftPM and Xcode setup that fits the build (2026-12-28)

Init's SwiftPM and Xcode suggestions still left three gaps before an iOS run:

- Every SwiftPM package got the 600-second stage time, also one whose
  `Package.swift` declares remote dependencies that a stage may fetch and
  compile, and an Xcode build got 600 seconds although its test run builds the
  app and its tests and boots a simulator.
- Nothing told the owner to build once before the first stage, so the first Fix
  run of `swift test` or `xcodebuild test` could spend its time fetching and
  compiling dependencies. The `warm_up` list covered only build tools kept
  offline.
- The Xcode example always said `-scheme <Scheme>` with no `-workspace` or
  `-project`, so a CocoaPods workspace or a repository with several projects
  needed the owner to work out the command.

Changes:

- `init_repo.swift_remote_dependencies` looks for `.package(url:` or
  `.package(id:` in `Package.swift`, comments left out; such a package gets
  1200 seconds with a note, and a note to run `swift package resolve` and commit
  `Package.resolved` when it is not committed. A package with only local
  dependencies keeps 600. Every SwiftPM suggestion notes `--filter`.
- An Xcode suggestion gets 1200 seconds. `init_repo.xcode_layout` names the one
  top-level workspace, or else the one project, and the shared schemes committed
  under `xcshareddata/xcschemes`; the example fills in `-workspace` or
  `-project` and the scheme when exactly one is committed, and otherwise lists
  `containers` or `schemes` with a note.
- `repo_policy.build_warm_up` turns `swift test` into `swift build
  --build-tests` with the options a build takes (`-c`, `--configuration`,
  `--package-path`, `--scratch-path`, `--build-path`), and `xcodebuild ... test`
  into the same command with `build-for-testing`, without `-only-testing`,
  `-skip-testing`, `-resultBundlePath` and the other test-only options.
  `warm_up_commands` lists these after the offline warm-ups, so init's
  `warm_up` and the setup and scope previews' `warm_up_first` name them. The
  offline-cache setup stop is unchanged.
- USAGE.md, the guided workflow and the Antigravity coordinator name the new
  values.

Not covered: no Swift toolchain or Mac was available, so `swift build
--build-tests` and `build-for-testing` have not been run against a real package
from these suggestions, and no stage of 600 seconds or more has run on a Swift
package with remote dependencies or an Xcode project. SwiftPM has no offline
option, so a stage may still fetch when the warm-up was skipped. A profile saved
earlier with 600 keeps it until the owner raises it in setup or with `recover`.
Schemes kept only in one person's Xcode (`xcuserdata`) are not found.

Validation: the offline suite (573 tests, 4 new in `tests/test_build_outputs.py`
and `tests/test_repo_policy.py`), `check_plugin.py` and `update_docs.py --check`
passed locally. No model run was made for this change.

## Phase 72 — A turn limit on Antigravity (2026-12-28)

On Antigravity only `timeout_seconds` held a stage. The profile's `max_turns` and
`max_budget_usd` were labelled "not enforced" in every preview, so a worker could
go on calling tools for as long as its time allowed, and a recovery that raised
either limit changed nothing.

What the CLI exposes, from the official headless guide (checked 2026-12-28): no
turn, step, budget or cost flag; `--print-timeout` is the only run limit. The
stream's `result` event has `num_turns`, which counts user turns (one per stage
here), and `usage`; `step_update` events can carry per-step `usage`. Usage fields
are token counts (input, output, thinking, cache-read, total), with no cost or
credit field, and a signed-in CLI bills the account's quota.

Changes:

- `antigravity_runtime.claim_turn` gives each tool call one of the stage's
  `max_turns` slots, files made with `O_EXCL` in the worker's private receipt
  folder so calls whose hooks run at once never share one. When every slot is
  taken it writes a `turn-limit` marker and returns False. A missing or
  malformed limit is refused rather than treated as unlimited.
- The worker guard takes a slot for every call it allows; the call after the
  last slot is refused, and the existing denial latch refuses every later call
  and stops the broker.
- The executor checks the marker after the CLI exits, or after a timeout, and
  raises `StageLimit(..., 'turn_limit')` ("turn limit reached (N tool calls on
  Antigravity)") whatever the worker answered after the refusal. The partial
  trace keeps the stream, receipts and `execution_failure: turn_limit`. A plain
  timeout is still a time limit.
- The stage prompt tells the worker how many tool calls it has.
- The preview's `runtime_limits` now carry the number for `max_turns` with
  `max_turns_counts: tool_calls`; `max_budget_usd` stays `not_enforced`.
- The adapter version goes from 2 to 3, so a session started on the old adapter
  is not resumed on this one.
- `accept` stays Claude Code only; an Antigravity Fix stopped at its turn limit
  uses `recover`, which can now raise `max_turns`.

Not enforced: the dollar cap. Turning tokens into dollars would need a price
the CLI does not report and the account's quota does not use, so doforme does
not estimate one; the docs and the preview say so.

Not covered: no real Antigravity run was made (the CLI quota was used up). Not
seen in a real run: that the PreToolUse hook runs once per tool call, so one slot
is one call; that a refusal stops the worker cleanly rather than ending the
stream with an error first (the executor reports a turn limit either way); and
how many calls a real Analyze or Fix needs against the default of 45, so the
default may be too low for a large repository on Antigravity.

Validation: the offline suite (581 tests, 8 new in `tests/test_antigravity_turn_limit.py`, three
fixtures in `tests/test_antigravity.py` given a turn limit), `check_plugin.py` and
`update_docs.py --check` passed locally. No model run was made for this change.

## Phase 73 — A test-only Fix with the owner's yes (2026-12-28)

In a real Xcode run the owner asked, after a Review finding, for one guard
assertion that pins the current output, and accepted in the Plan answers that
it passes from the start. Plan v2 was complete and predicted no failing run, and
both approved commands passed (8 of 8, then 52 of 52). Fix still ended blocked:
its order stops when new tests pass on unchanged source, and the host's check
asks for a red run before any green. Test, Review and the PR draft never ran,
and the owner was left to commit the test by hand. An owner answer could not
lift the rule, which is right: answers are relayed text and grant nothing.

Changes:

- Scope data takes an optional `"test_only": true`. `config_checked` refuses it
  unless the edit paths are not empty and every one is a test file
  (`repo_policy.test_path`), naming the first one that is not. Scope never carries
  it over: a scope card without it takes it away. The preview shows it under
  `test_only` with what it means.
- With it, the Fix prompt gets the test-only order instead of the usual one, and
  the authorization JSON carries `test_only: true`. New tests that pass from the
  start are expected; a new test that fails is a stop, never a reason to edit
  source.
- The host's Fix check, with `test_only`, needs no red run but fails a Fix that
  edited a non-test file (also after a red run) and needs every authorized
  command to pass after the last edit (`green_after_last_edit`).
- The host appends `## Host check` with `no_red_run_by_owner_decision: yes` and
  "There is no fail-before proof" to the Fix report, whatever the worker wrote,
  and the Test, Review and PR prompts say so. `accept` writes the same note and
  no longer claims a red run for such a Fix.
- Without `test_only` nothing changes: the red-run rule, the order guard and the
  host's check are as before.

Not covered: no real model run was made with `test_only`, on Claude Code or
Antigravity. Not seen in a real run: that the worker writes the
`not_required` gate row and the limitation as asked (the host's own note does
not depend on it), and how Review weighs a change with no fail-before proof.
A passing run that executed no tests still counts as green here, which matters
most for a test-only Fix, where the green run is the only evidence.

Validation: the offline suite with 9 new tests in `tests/test_test_only_fix.py`,
`check_plugin.py` and `update_docs.py --check` passed locally. No model run was
made for this change.

## Phase 74 — Review suggests tests for intended behaviour (2026-12-28)

In a real run, Review listed a remaining defect (an input whose output still
drops data) and, in the same report, raised a P3 suggesting an exact-output test
for that input. Its suggested assertion matched today's wrong output. A new
session takes the earlier Review as input and Plan addresses its findings, so the
next round added that test: a passing test that defends the bug, and reads to a
maintainer as endorsing it.

Changes:

- `bug-review`: a new step says a test a finding or next action asks for names
  what it asserts from a confirmed AC, never the current output. Review proposes
  no assertion for an input whose current behaviour it calls wrong; when that
  behaviour is out of scope it goes under `known_wrong_out_of_scope` with the
  input, what happens now and why it is wrong, and no test is proposed. When the
  intended behaviour is not confirmed, Review asks the owner instead of proposing
  an expected value. A new test that asserts output a report calls wrong is a P2
  finding.
- The review template gains `known_wrong_out_of_scope` under Review evidence and
  limitations, and its Requested correction column says a test asserts intended
  behaviour.
- `bug-planning` and `bug-fixing`: a test asserts intended behaviour, never
  current output an input report calls wrong, even where an earlier Review
  suggested one; Plan lists it under risks as a follow-up, and Fix finishes
  blocked if a plan asks for such an assertion.
- `pr-preparation`: each `known_wrong_out_of_scope` item is named in the draft as
  a known limitation that is still wrong.
- The `earlier_review` and `earlier_rounds` prompts say the same, so a carried
  Review's suggestion is not turned into a pinning test.
- The test-only examples in `guided-workflow` and `bug-planning` (Phase 73) now
  say the guard pins current output that is correct, so a test-only scope never
  covers a test that pins behaviour a report calls wrong.
- `check_plugin.py` checks that these rules stay in the five files.

Not covered: no model run was made, so it is not shown that a real Review now
lists such behaviour under `known_wrong_out_of_scope` instead of suggesting the
assertion, or that a real Plan leaves it out. The rule is instruction text; no
host check reads the tests a worker writes.

Validation: the offline suite (599 tests, 9 new in
`tests/test_review_test_intent.py`), `check_plugin.py` and `update_docs.py --check`
passed locally. No model run was made for this change.

## Phase 75 — A run that executed no tests is not green (2026-12-28)

In a real Xcode run an approved command's `-only-testing` named a test class
that did not exist. xcodebuild printed `Executed 0 tests` and `** TEST
SUCCEEDED **` and exited 0, so the host would have taken it as a green run
although no test ran; the owner only noticed by running the command by hand.
Most runners behave the same way when a filter matches nothing or no test file
is found, and several exit 0 (`go test -run`, `cargo test NAME`, `swift test
--filter`, Jest and Vitest with `--passWithNoTests`, unittest before 3.12).

Changes:

- `no_tests_executed` reads each runner's own count of tests that ran: XCTest's
  `Executed N tests` (xcodebuild, `swift test`), Swift Testing's `Test run with
  N tests` and `No matching test cases were run`, unittest's `Ran N tests`,
  pytest's summary (passed, failed, xfailed, xpassed and errors count as run;
  `no tests ran` and all deselected are 0), Go's package lines (`[no test
  files]` and `[no tests to run]` are 0, any other `ok` or `FAIL` line counts as
  run), Cargo's `test result:` lines, Jest's `Tests:` and Vitest's `Tests`
  summaries (skipped and todo did not run), `No tests found` and `No test files
  found`, `node --test` and Mocha's pass and fail counts, Maven's `Tests run`
  minus skipped, `No tests to run.` and `Tests are skipped.`, and a Gradle test
  task marked `NO-SOURCE` or `SKIPPED`.
- A run is empty only when its output shows at least one such count and every
  count is 0, so output from a runner these patterns do not know is judged as
  before. The count is read from the saved full output where there is one.
- A final run that is empty fails Fix and Test, and fails the
  run-after-the-last-edit check that `accept` and every Fix use, with a message
  that names the command, what it printed and the filters to check. This holds
  whatever the exit code, so pytest's exit 5 or Jest's `No tests found` now
  names the cause instead of the generic "no final successful result". An empty
  run never counts as the red run before a source edit. This matters most for a
  test-only Fix (Phase 73), where the run after the last edit is the only
  evidence.
- The Fix and Test skills tell the worker that such a run is neither red nor
  green.
- `tests_executed(output)` gives the largest count the output prints, or None
  when it prints none, for other checks that need a count of tests that ran.

Not covered: a Gradle test task that ran with a `--tests` filter matching
nothing and `failOnNoMatchingTests = false` prints no count, so it still looks
green (the JUnit XML would show it, but the host does not read reports for a
passing run). Runners not listed, and reporters that change these summaries
(Jest or Vitest with a custom reporter, `go test -json`, coloured output that
splits a line), are judged as before. No model run was made with this change;
the patterns come from each runner's documented output, and only xcodebuild's
was seen in a doforme run.

Validation: the offline suite (612 tests, 13 new in `tests/test_zero_test_runs.py`
covering 21 empty and 15 non-empty outputs), `check_plugin.py` and
`update_docs.py --check` passed locally. No model run was made for this change.

## Phase 76 — Setup tries each test command once (2026-12-28)

In a real Xcode run the reviewed test command named the test file
(`-only-testing:<Target>/<FileName>`) while the class in that file had another
name. xcodebuild reported TEST SUCCEEDED with no test run, and the owner found
it only by running the command by hand before setup. Nothing in init or setup
ran or checked a test command.

Changes:

- `guided_workflow.py probe` (also on the Antigravity helper) takes the setup
  data. Without `--confirm` it runs nothing: it validates the commands like setup
  (runner allowlist, shell rules, Gradle `--rerun`), lists each command with the
  stage time limit it gets, the `warm_up_first` commands, and `filter_notes`.
- `filter_notes` come from reading tracked files only: an Xcode `-only-testing`
  class that no Swift or Objective-C file declares, with the XCTestCase classes
  or Swift Testing suites the file of that name declares and the corrected
  filter; and a Gradle `--tests` filter that matches no tracked Kotlin or Java
  test class.
- With the preview's digest it runs each command once through the bounded
  executor (no shell, process-group cleanup, credentials removed from the
  environment, leading `NAME=value` assignments applied), saves the whole output
  in the private storage folder outside the repository, and reports an
  outcome, `tests_executed` and the runner's count line per command, plus paths
  the runs left in the checkout.
- Whether and how many tests ran is read with Phase 75's `test_counts`,
  `tests_executed` and `no_tests_executed`, the same reading Fix and Test use, so
  there is one parser; `tests_executed` is the largest count printed, a lower
  bound for runners that print one count per package or binary.
- The guided-workflow skill and the Antigravity coordinator notes offer the probe
  after the setup preview and the warm-up, and run it only on the owner's yes.

Not covered: no real model or Xcode run was made with the probe. The
`-only-testing` check reads declarations with regular expressions and does not
read the Xcode project, so a class declared in an untracked or generated file, a
test target name, or a subclass of another test base class is not checked.
A runner whose output holds none of Phase 75's counts reports `count_unknown`;
a Gradle `--tests` filter that matches nothing fails the build without a count,
so only the static note catches it before a run.

Validation: the offline suite (637 tests, 25 new in `tests/test_test_probe.py`),
`check_plugin.py` and `update_docs.py --check` passed locally. No model run was made
for this change.

## Phase 77 — A clean PR branch (2026-12-29)

doforme reads `build_output_dirs` only from the profile committed at HEAD, so a
real run sits on a setup commit that adds `.doforme`. The owner commits the fix
on top of it. The PR stage gave only a text draft, so the owner had to build a
branch off the upstream default branch by hand, cherry-pick the fix without the
setup commit, then fork, push and open the PR; `gh repo fork owner/repo
--remote=false` failed there because `--remote` is refused with a repository
argument.

Changes:
- `scripts/pr_branch.py` (new). After a complete run whose PR draft is ready, it
  takes the approved edit paths whose reviewed content (the host's snapshot)
  differs from the tested revision, refuses any under `.doforme` or `.git`, and
  checks the working tree still holds that content. It writes `pr.patch` from
  `git diff --binary --full-index` (and `--no-index` for new files) and checks
  that every file in it goes from the tested blob to the reviewed blob with the
  reviewed mode, so a Git filter that converts content is caught. It writes
  `pr-body.md` from the report's fenced `- body:` block, refusing a body that
  closes an issue, and `pr-branch.json`.
- The base is the fetched default branch of `upstream`, or `origin` when there is
  no `upstream`, pinned to its commit. Notes name reviewed files the base holds
  differently from the tested revision, and tested commits that change more than
  `.doforme` and are not on the base.
- The owner's commands: `git worktree add -b doforme/<issue> <folder> <sha>`,
  `git apply --index`, `git commit -m <title>`, then push to `origin` when it is
  the fork beside `upstream`, or a choice between pushing to the repository and
  `gh repo fork --remote --remote-name fork` with a push to `fork`; each ends in
  `gh pr create --repo ... --base ... --head ... --body-file ... --draft`.
- The guided `run` answer carries `pr_branch`; the helper's new `branch` action
  writes the plan again, or with `--branch <name>` compares a built branch with
  the reviewed change from where it leaves the base: exactly the reviewed files,
  with the reviewed content, and the same starting content. The Antigravity
  entry point takes the same action.
- The PR template puts the body in a four-backtick fence under `- body:`.

Why the profile still has to be committed: `build_output_dirs` decide which
folders the snapshot skips, and reading them from HEAD binds that choice to the
tested revision, so nothing in the working tree can widen what a run leaves
unchecked. A profile in the working tree, or hidden with `.git/info/exclude`,
would still be scanned and could change during a run. So the profile stays
committed and the PR branch leaves it out instead.

Unchanged: doforme runs no worktree, apply, commit, fork, push or `gh` command.
`publish_pr.py` still requires the whole tested tree on the remote head, so it
does not take this branch.

Not covered: no real run was made. Not seen in practice: `git apply` of the patch
on a real Android or iOS repository, `gh repo fork --remote --remote-name fork` in
a clone of someone else's repository, and the pr worker writing the body in the
four-backtick fence (a report without it gives `not_planned`, and the local
draft stands).

Validation: the offline suite (650 tests, 13 new in `tests/test_pr_branch.py`,
which run the owner's local Git commands against a local bare remote),
`check_plugin.py` and `update_docs.py --check` passed locally.

## Phase 78 — A Gradle filter that matches nothing is not green (2026-12-31)

Phase 75 left one gap open: a Gradle test task whose `--tests` filter matches
no test stops with "No tests found for given includes" only when the build keeps
`failOnNoMatchingTests` on. With `failOnNoMatchingTests = false` the task
finishes, prints no count, and the build says BUILD SUCCESSFUL with exit 0. The
task line alone counts as a task that ran, so such a run still counted as green.

The output has nothing more to read, but the files the task writes do. Before a
test task runs, Gradle deletes its binary results folder and writes
`binary/results.bin` again; it leaves that file empty when no test ran. With
JUnit XML reports on it also deletes the old `TEST-*.xml` files and writes one
per test class that ran.

Changes:

- `scripts/gradle_reports.py` notes, before a Gradle test command runs, every
  `build/test-results/*/binary/results.bin` and `TEST-*.xml` under the
  repository (without following links, and skipping `.git`, `.gradle`,
  `node_modules` and similar folders), and after it finds the files the run
  created or wrote again. When the run wrote at least one `results.bin`, every
  one of them is empty, and no JUnit XML report it wrote holds a `<testcase>`, it
  adds one line to the output: `doforme: Gradle test results: 0 tests ran (each
  results.bin this run wrote is empty: ...)`.
- doforme's runner for Claude Code (`test_output.py`) adds the line to the saved
  output and to the view the worker sees; the Antigravity command broker adds it
  to the command's result; the setup probe adds it to the probe's output, so
  setup reports such a command as `no_tests_selected`.
- `test_counts` reads that line as a count of 0 and then leaves out the count of
  1 that a Gradle test task line gives, so the run is empty: Fix, Test, `accept`
  and a test-only Fix stop with the usual message, and the run never counts as
  the red run.

When a run writes no `results.bin` (the task did not run or was UP-TO-DATE, or
a Gradle version or build writes its binary results elsewhere), or anything it
wrote shows a test, nothing is added and the run is judged by its output as
before. A passing run with an UP-TO-DATE or FROM-CACHE test task is still
refused as Phase 46 says.

Not covered: the empty `results.bin` comes from how Gradle 8 writes its binary
results; no real Gradle run was made for this change, and a later Gradle that
writes its results in another form gets no line. A test command that a worker
runs without doforme's runner (one the hook did not send on) gets no line.

Validation: the offline suite (666 tests, 16 new in
`tests/test_gradle_empty_results.py`, which use a stand-in gradlew script that
writes results the way a Gradle test task does), `check_plugin.py` and
`update_docs.py --check` passed locally. No model run was made for this change.

## Phase 79 — Failing tests count as red despite build-script noise (2026-12-31)

In a real Xcode run on an iOS library, Fix added the planned tests, ran the
approved command on the old code and saw them fail, made the fix and saw them
pass, and still stopped with "No observed assertion red-before/green-after tool
results for fix". The project's SwiftLint Run Script phase starts with
`if $CI eq true`; with `CI` unset, every build prints `eq: command not found`
and goes on. `ENVIRONMENT_ERROR` matches `command not found` anywhere in the
output, so every run of that command, the failing one included, was an
environment error and could never be the red run.

Changes:

- `scripts/run_workflow.py` reads `runner_failures(output)`: the count of failing
  tests in XCTest's `Executed N tests, with M failures` (xcodebuild and
  `swift test`) and Swift Testing's `Test run with N tests ... failed after ...
  with M issues`. Both runners print these only after their tests ran, and a
  compile error stops the build before any test.
- A run whose output matches `ENVIRONMENT_ERROR` is still an environment error,
  unless `runner_failures` is above 0. Such a run is red when it also exited
  non-zero and printed an assertion marker, as before.

Unchanged: a build that fails before any test (no count), a failed exit whose
count shows 0 failures, an offline cache miss, and every other runner, where a
`TypeError` or `ModuleNotFoundError` in a test traceback still reads as an
environment error.

Not covered: with parallel testing on, xcodebuild prints no `Executed` line, so
there is still no count to read; run such commands with
`-parallel-testing-enabled NO`, as the setup probe suggests by reporting
`count_unknown`. No real model run was made for this change.

Validation: the offline suite, 7 of its tests new in
`tests/test_build_noise_red_run.py` (5 of them fail without the change),
`check_plugin.py` and `update_docs.py --check`.

## Phase 80 — Parallel Xcode test runs give a count (2026-12-31)

Phase 79 left parallel testing open. In a real Xcode run on an iOS library the
test plan ran its test target in parallel, on simulator clones, in two
configurations. xcodebuild printed `** TEST SUCCEEDED **` and then one line per
test case and run, `Test case 'X.testY()' passed on 'Clone 1 of iPhone 17 -
xctest (8811)' (0.009 seconds)`, but no `Executed N tests` line. The setup probe
reported `count_unknown`, and the owner had to add `-parallel-testing-enabled NO`
before Fix and Test could read a count.

Changes:

- `scripts/run_workflow.py` reads `parallel_test_cases(output)`: the test case
  runs that passed or failed, the ones that failed, and how many such lines
  there were, from `Test case '...' passed|failed|skipped on '...'` lines. A
  test that ran in two clones or two test plan configurations counts twice.
- `test_counts` adds that count after the others, with the line `xcodebuild
  parallel testing: N test case run(s) passed or failed (F failed, S skipped)`,
  so Fix, Test, `accept` and the setup probe read it like any count: a run
  where every line is `skipped` ran no tests, and the probe reports a parallel
  run that ran tests as `ran_tests` with that line.
- `runner_failures` counts the `failed` lines too, so a parallel run whose tests
  failed is red despite build-script noise, as Phase 79 says for serial runs.

Unchanged: serial output (`Test Case '-[X testY]' passed (...)` and `Executed N
tests`) is read as before; XCTest's own lines have no ` on '...'` part and do not
match.

Not covered: the line format comes from Xcode 26's xcodebuild; another Xcode
version that words these lines differently gets no count, and the probe still
reports `count_unknown` for it. No real model run was made for this change.

Validation: the offline suite, 7 of its tests new in
`tests/test_parallel_xctest_count.py` (all 7 fail without the change),
`check_plugin.py` and `update_docs.py --check`.

## Phase 81 — Setup asks which build tool runs the tests (2026-12-31)

In a real run on an iOS library with both a `Package.swift` and an Xcode project,
inspect returned two build tool suggestions, `swift` and `xcode`. The setup
proposal took the first, `swift test`, and named only SwiftPM settings, without
asking. `swift test` runs the package tests on the Mac; the owner wanted them on
an iOS Simulator and had to ask for the Xcode command by hand.

Changes:

- `scripts/init_repo.py` returns `build_tool_choice` when it suggests two or more
  build tools: the tools, each one's example command, and a message that says to
  ask the owner which one runs the tests (for Swift and Xcode, that `swift test`
  runs on the Mac or Linux and `xcodebuild test` on the destination it names).
  The guided helper's `inspect` and the Antigravity `init` carry it under
  `onboarding`.
- The setup preview (`scripts/guided_workflow.py`) lists `other_build_tools`:
  each suggested tool that none of the reviewed commands uses, when the commands
  use another suggested tool, with a note to ask the owner.
- The guided workflow skill and the Antigravity coordinator ask with one option
  per tool before proposing a command, unless the owner already named the tool,
  and never pick the first suggestion on their own.

Not covered: a command that no suggestion covers (a runner the owner named) adds
no note. Whether a model coordinator asks is model behaviour; the helper data and
preview make the choice visible, and no real model run was made for this change.

Validation: the offline suite, 5 of its tests new in
`tests/test_build_tool_choice.py`, `check_plugin.py` and `update_docs.py --check`.

## Phase 82 — Recover works after a doforme update (2026-12-31)

In a real run Fix stopped with three files edited because of a doforme bug. The
owner updated doforme to get the fix, and then both `status` and `recover`
answered "Plugin changed; prepare a fresh run". Refusing to go on with the old
session was right, since its stages ran under the older version, but `recover`
only puts files back and runs nothing, and it was refused too. The owner had to
`git stash` the three files by hand before the new run.

Changes (`scripts/guided_workflow.py`):

- `session(..., plugin_change_ok=True)` returns a session made by another
  doforme version; every other caller still refuses it.
- `show` answers `plugin_changed: true` with a next step: start a new run with
  `--new`, and first offer the `recover` preview when the stopped stage left
  files half changed.
- `recover` on such a session takes no limits, refuses a stopped Review (it
  left no files), and keeps every other check: only approved paths, stage-start
  content from HEAD, the same HEAD. Its preview says `ends_session`. After the
  owner's yes it puts the files back, clears `requires_manual_recovery` and ends
  the session (`recovered_session_ended`); the stage does not run again in it, and
  the put-back does not count toward the two recoveries.
- The guided workflow skill and the Antigravity coordinator offer that recover
  before `--new` and never suggest stashing by hand.

Not covered: no real model run was made for this change.

Validation: the offline suite, 4 of its tests new in
`tests/test_recover_after_update.py` (3 fail without the change),
`check_plugin.py` and `update_docs.py --check`.

