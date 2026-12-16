# Getting started with /doforme

Three steps take you from nothing to your first reviewable PR draft. Each step
shows exactly what to type. See [guided usage](GUIDED-USAGE.md) for what doforme
asks along the way and when it stops.

![How /doforme works: Issue, Analyze, Plan, You approve, Fix, Test, Review, PR draft](media/doforme-flow.svg)

## Before you start

- Claude Code with active model access (2.1.275 or later for the one-line install).
- Git and Python 3.9+. doforme needs no other packages.
- For GitHub issues: GitHub CLI (`gh`), signed in with access to your project.
- A POSIX shell (Linux or macOS). Windows was not tested.

Model calls use your own Claude account and its limits.

## 1. Install once

In any Claude Code session, type:

```text
/plugin install doforme --marketplace erikgunawan/doforme
```

Or, from your terminal:

```bash
claude plugin install doforme --marketplace erikgunawan/doforme
```

This installs doforme for your user, so it is available in every project. On an
older Claude Code, or to install from a local checkout, follow
[installation](INSTALLATION.md).

## 2. Open your project and get it ready

```bash
cd /absolute/path/to/project
claude
```

The first time in a repository, type:

```text
/doforme init
```

doforme finds your requirement sources and test code, asks you to confirm which
acceptance criteria apply, and shows the two setup files before saving them. It
never pulls, commits, pushes or runs tests during setup, and finding a script is
not permission to run it. Review and commit the setup files yourself before a
run that needs a clean working tree.

Not sure the repository is ready? `/doforme doctor` checks it without choosing an
issue. `/doforme version` says which doforme you have and whether a newer one
exists, and `/doforme update` shows how to update it.

## 3. Hand over a bug

```text
/doforme #3
```

Replace `#3` with your GitHub issue number. An issue URL works too, and so does a
local ticket ID such as `BUG-301` (one file under `docs/bugs/`). Local IDs are
not mapped to GitHub numbers.

doforme analyzes and plans first, then shows the exact files it wants to change,
the test commands and any temporary artifacts. **Nothing is edited before you
approve that scope.** After your yes it fixes, tests, reviews and writes a local
PR draft. Unclear requirements or missing evidence stop the run with one clear
question. Reports are saved automatically outside your checkout.

Just type `/doforme` if you'd rather pick from a short menu.

### Prefer one step at a time?

```text
/doforme analyze #3
/doforme plan #3
/doforme fix #3
/doforme test #3
/doforme review #3
/doforme pr #3
```

Keep the same issue between stages. Every short form also has a classic name:
`/doforme #3` is `/doforme:endtoend #3`, and `/doforme analyze #3` is
`/doforme:analyze #3`. If another plugin already uses the short `/doforme`, type
`/doforme:doforme` instead.

## 4. Inspect progress or start a new run

```text
/doforme status
/doforme status #3
/doforme analyze #3 --new
```

Status without an ID lists saved runs for this checkout. Status with an issue
checks that run. A new run preserves earlier reports and does not inherit earlier
edit grants. Requirement, source, or plugin-policy changes may require a new
analysis session.

If blocked, read the reason and answer the relevant question. Do not modify a
report or force resume to obtain a different verdict. See [guided usage](GUIDED-USAGE.md)
for retries and scope approval, or [advanced usage](USAGE.md) for explicit inputs and paths.

## 5. Review, acceptance, and notifications

The PR stage produces a local draft. Publication, human review, CI, QA/UAT, merge,
and issue closure follow the project's permissions and process. Passing tests
and a complete workflow establish technical results within the tested scope;
the requirement owner still decides business acceptance.

For notifications, follow [Telegram template installation](INSTALLATION.md#4-optional-install-the-telegram-template)
in the project repository and [Telegram lifecycle configuration](TELEGRAM.md).
Telegram is optional. A new-issue notification does not automatically run Claude
or repair source code.

## Updating the plugin

```bash
claude plugin update doforme@doforme-marketplace --scope user
```

If you installed from a local checkout, update that checkout first with
`git -C "$HOME/doforme" pull --ff-only`.

Restart Claude after updating. Read [CHANGELOG](../CHANGELOG.md) for change history.
See [operations](OPERATIONS.md) for execution and isolation limits. The plugin
uses the [MIT license](../LICENSE).
