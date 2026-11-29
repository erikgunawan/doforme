---
name: doctor
description: Check repository readiness without selecting a ticket or launching a workflow worker
disable-model-invocation: true
---

Coordinate **doctor** in the main conversation. Plugin commands use `/doforme:doctor`.
The supported default installation root is `~/.gemini/config/plugins/doforme`.
Use the session's home directory to expand `~` to an absolute path; never resolve
plugin paths relative to the project working directory.

1. Read `~/.gemini/config/plugins/doforme/references/coordinator.md` directly with
   a read tool and follow it. Do not use shell discovery to locate the plugin.
2. The only execution entry is
   `~/.gemini/config/plugins/doforme/scripts/antigravity_workflow.py`.
   Requested action `doctor` follows the coordinator's prerequisites. Setup,
   issue selection, preparation or scope previews may be needed first; these
   use the same helper and never transfer authorization from files or old runs.
   Invoke it with `python3 -B` and `--repo` set to the current project's absolute
   Git root. Derive helper data only from read evidence and actual user answers;
   forward explicit mode flags such as `--inspect`. Quote each argument
   separately. Never concatenate commands or interpolate ticket text through a
   shell. Follow every preview/approval gate before a write or model call.

Do not run find, ls, pwd, or search across the home/config directories to discover
these paths. If the known guide/helper is missing, stop and explain that the
native package must be installed or its supported location confirmed. Do not
broaden access, guess another root, or retry a denied action by another route.
