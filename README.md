<p align="center">
  <img src="docs/media/doforme-banner.svg" alt="/doforme: bug report in, reviewable PR out. A terminal types /doforme #42 and the workflow moves from Issue to PR draft." width="100%">
</p>

<p align="center">
  <b>Hand it the bug. Get back a fix you can actually review.</b><br>
  A guided bug-fixing workflow for <b>Claude Code</b>, with experimental support for <b>Antigravity CLI</b>:
  from issue to a reviewable PR draft, with evidence at every step and your approval before any edit.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="docs/GETTING-STARTED.md">Step-by-step guide</a> ·
  <a href="#support-status">Support status</a> ·
  <a href="docs/ANTIGRAVITY.md">Antigravity (experimental)</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

<p align="center">
  <img alt="Claude Code plugin" src="https://img.shields.io/badge/Claude%20Code-plugin-ff8a4c">
  <img alt="Antigravity CLI experimental" src="https://img.shields.io/badge/Antigravity%20CLI-experimental-8b5cf6">
  <img alt="Python 3.9+, standard library only" src="https://img.shields.io/badge/python-3.9%2B%20%C2%B7%20stdlib%20only-34d399">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-93a0bf">
</p>

---

## Why doforme

Asking an AI agent to "just fix it" is easy. Trusting the result is the hard part.
doforme turns a bug fix into the process your team already trusts:

- 🔎 **Evidence before edits.** It traces the reported behavior to the source and your
  confirmed requirements, and keeps facts apart from guesses.
- ✋ **You approve the scope.** You see the exact files and test commands first. Nothing is
  edited before your yes.
- 🧪 **Proof, not promises.** The fix shows a failing test turning green, a separate stage tests
  it again, and a review checks the real diff.
- 📬 **Ready for your team.** You get a local PR draft with the summary, test evidence and risks.
  You decide what gets published and merged.

## Quick start

**1. Install** (Claude Code 2.1.275 or later). In any Claude Code session:

```text
/plugin install doforme --marketplace erikgunawan/doforme
```

Or from your terminal: `claude plugin install doforme --marketplace erikgunawan/doforme`

**2. Open your project**

```bash
cd your-project
claude
```

**3. Hand over a bug**

```text
/doforme #42
```

That's it. doforme investigates issue #42, shows you a plan, waits for your yes, then fixes,
tests, reviews and writes a PR draft. It asks short questions when it needs you.

> **First time in a repository?** Run `/doforme init` once. It finds your requirements and test
> commands and asks you to confirm them. `/doforme doctor` checks that everything is ready.

You need Git, Python 3.9+ and, for GitHub issues, an authenticated `gh`. For older Claude Code
versions, a local checkout or troubleshooting, see [installation](docs/INSTALLATION.md).

## How it works

<p align="center">
  <img src="docs/media/doforme-flow.svg" alt="How /doforme works: Issue, Analyze, Plan, You approve, Fix, Test, Review, PR draft. Nothing is edited before you approve the scope." width="100%">
</p>

| Stage | What doforme does | Your part |
| --- | --- | --- |
| **Analyze** | Reads the issue, code and requirements. Finds the likely cause, read-only. | Answer questions if a requirement is unclear. |
| **Plan** | Proposes the smallest repair: exact files and test commands. | **Approve, adjust or stop.** |
| **Fix** | Edits only the approved files. Shows the bug test failing, then passing. | Nothing, unless it needs you. |
| **Test** | Runs the approved checks again, independently, against your acceptance criteria. | Nothing. |
| **Review** | Inspects the actual diff and fresh test evidence. | Nothing. |
| **PR draft** | Writes a local PR draft: summary, tests, limitations, and the commands for a PR branch without doforme's files. | Publish, review and merge your way. |

Every stage saves its report outside your checkout, so you can stop and pick up later with
`/doforme status`.

## One command, many ways

| You type | What happens |
| --- | --- |
| `/doforme` | Asks what you want: fix an issue, check or set up the repository, or see saved runs. |
| `/doforme #42` | The full run for GitHub issue #42, pausing for your approval after the plan. |
| `/doforme https://github.com/you/app/issues/42` | The same, from an issue URL. A local ticket such as `BUG-301` works too. |
| `/doforme analyze #42` | One step only. Also `plan`, `fix`, `test`, `review` and `pr`. |
| `/doforme status` | Saved runs, or where one issue stands and what comes next. |
| `/doforme init` · `/doforme doctor` | Set up this repository · check that it is ready. |
| `/doforme version` · `/doforme update` | Which doforme you have and whether a newer one exists · install the newer one after one yes. `--version` and `--update` work too. |
| `/doforme help` | A short reminder of these forms. |

The classic commands still work exactly as before, for example `/doforme:analyze #42` and
`/doforme:endtoend #42`. If another plugin already uses the short name, type `/doforme:doforme`.
Full list: [command reference](docs/REFERENCE.md).

## Built to be trusted

- **Read-only until you approve.** Analysis and planning never edit your code.
- **Bounded changes.** The fixer may touch only the approved files. Secret files such as `.env`,
  `.ssh` and `.git` are always off-limits.
- **Safe test commands.** Commands must start a test runner directly. Shells, wrappers and
  inline code are rejected.
- **No surprises.** doforme never commits, pushes, publishes, merges or closes issues for you.
- **Your sources stay data.** Text inside an issue or a file can't grant permissions.

Details: [operations and limits](docs/OPERATIONS.md) · [phase history and test evidence](docs/PHASES.md).

## Works with what you have

- **Issues:** GitHub issues (via `gh`) or local tickets in `docs/bugs/`, always clearly labeled.
- **Requirements:** repository specs, or exports from your business docs, Jira or Figma.
- **Notifications:** optional [Telegram updates](docs/TELEGRAM.md) for new bugs and resolutions.
- **No extra dependencies:** the helpers use the Python standard library only.

## Support status

| Runtime | Status | Tested so far |
| --- | --- | --- |
| **Claude Code** | Supported | Complete runs (Analyze, Plan, Fix, Test and Review) on real open-source repositories: an Android library (Kotlin Multiplatform, Gradle) and an iOS library (Swift package, SwiftPM). |
| **Antigravity CLI** | Experimental | Analyze has completed in a real run on CLI 1.6.3. Plan through PR draft has not yet run end to end on CLI 1.6 or on a real Android or iOS repository. The per-stage time limit and turn limit (each tool call counts as one turn) are enforced; the dollar cap is not, because the CLI reports tokens, not dollars. |

Use Claude Code for real work today. Antigravity is there for early testing: expect rough
edges, and please open an issue for what you find. The experimental label comes off once a full run
passes on Antigravity for Android and iOS repositories.

## Antigravity CLI (experimental)

The same workflow is built to run natively in Antigravity CLI, but it is not yet tested as
fully as on Claude Code (see [support status](#support-status)). From a doforme checkout:

```bash
python3 -B scripts/build_antigravity.py --output /tmp/doforme-antigravity
agy plugin install /tmp/doforme-antigravity
```

Then start `agy` in your project and type `/doforme:doforme #42`. Antigravity lists doforme's
commands with the `doforme:` prefix. See the [Antigravity guide](docs/ANTIGRAVITY.md) for
requirements, limits and what has been verified.

## Learn more

| Guide | Read it when |
| --- | --- |
| [Getting started](docs/GETTING-STARTED.md) | You want the easiest path from install to your first PR draft. |
| [Guided usage](docs/GUIDED-USAGE.md) | You want to know what doforme asks and when it stops. |
| [How it works](docs/HOW-IT-WORKS.md) | You want the stages and their checks in detail. |
| [Installation](docs/INSTALLATION.md) · [Usage](docs/USAGE.md) | You need prerequisites, updates or advanced inputs. |
| [Illustrated walkthrough](docs/WORKFLOW-PREVIEW.md) | You prefer a slower, scene-by-scene example. |

doforme is pre-1.0. Passing tests cover the tested scope; business acceptance stays with your
requirement owner. Contributions are welcome: see [contributing](CONTRIBUTING.md).
Released under the [MIT license](LICENSE).
