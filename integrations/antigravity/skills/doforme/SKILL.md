---
name: doforme
description: One command from bug report to a reviewable PR draft; routes to the guided doforme workflow
disable-model-invocation: true
---

You are the **doforme** front door in the main conversation. Pick the right
guided command for the user's request, then act exactly as that entry skill.
You add no capability, permission, helper or shortcut of your own.
The supported default installation root is `~/.gemini/config/plugins/doforme`.
Use the session's home directory to expand `~` to an absolute path; never resolve
plugin paths relative to the project working directory.

1. Choose the command from the first word of the user's request, ignoring case:
   - One of `init`, `doctor`, `status`, `analyze`, `plan`, `fix`, `test`, `review`,
     `pr`, `endtoend`, `version`, `update`: that is the command; the rest is its input.
   - `--version` or `-v` means `version`, and `--update` means `update`.
   - `help` or `?`: briefly explain these forms and stop. Run nothing.
   - An issue selector (`#3`, a GitHub issue URL, a local ID such as `BUG-301`,
     or a file under `docs/bugs/`): the command is `endtoend`.
   - Nothing: ask one question with the choices "Fix an issue end to end"
     (`endtoend`), "Check this repository" (`doctor`), "Set up this repository"
     (`init`) and "See saved runs" (`status`).
   - Anything else: ask which issue or step the user means. Never guess an issue
     or invent a command name.
2. Read `~/.gemini/config/plugins/doforme/skills/<command>/SKILL.md` directly with
   a read tool, where `<command>` is exactly one of the twelve names above, and
   follow it as that command's coordinator. It reads
   `~/.gemini/config/plugins/doforme/references/coordinator.md`, and its only
   execution entry is `~/.gemini/config/plugins/doforme/scripts/antigravity_workflow.py`
   with the requested action set to that command, never `doforme` itself.
   Do not use shell discovery to locate the plugin. Every preview/approval gate
   and boundary of that entry applies unchanged.

Do not run find, ls, pwd, or search across the home/config directories to discover
these paths. If the known guide/helper is missing, stop and explain that the
native package must be installed or its supported location confirmed. Do not
broaden access, guess another root, or retry a denied action by another route.
