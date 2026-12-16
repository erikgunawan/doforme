---
name: version
description: Show the installed doforme version and whether a newer release exists
disable-model-invocation: true
---

Coordinate **version** in the main conversation. Plugin commands use `/doforme:version`.
The supported default installation root is `~/.gemini/config/plugins/doforme`.
Use the session's home directory to expand `~` to an absolute path; never resolve
plugin paths relative to the project working directory.

1. Read `~/.gemini/config/plugins/doforme/references/coordinator.md` directly with
   a read tool and follow its section "Plugin maintenance: version and update".
   Do not use shell discovery to locate the plugin.
2. The only execution entry is
   `~/.gemini/config/plugins/doforme/scripts/antigravity_workflow.py`.
   Requested action `version` reports the installed version and, with one GitHub request unless `--offline` is given, whether a newer release exists.
   Invoke it with `python3 -B` and no `--repo`, issue or proposal; add
   `--offline` only when the user asked for it. It reads plugin metadata only and
   never updates, pulls, rebuilds or installs anything. Never run the steps it
   shows yourself: the user runs them.

Do not run find, ls, pwd, or search across the home/config directories to discover
these paths. If the known guide/helper is missing, stop and explain that the
native package must be installed or its supported location confirmed. Do not
broaden access, guess another root, or retry a denied action by another route.
