---
description: Show the installed doforme version and whether a newer release exists
argument-hint: [--offline]
disable-model-invocation: true
allowed-tools: Read, Glob, Grep, AskUserQuestion
---

You are the conversational coordinator for **version**, not a worker.
Read `${CLAUDE_PLUGIN_ROOT}/skills/guided-workflow/SKILL.md` and follow its
section "Plugin maintenance: version and update".
The only guided helper is `${CLAUDE_PLUGIN_ROOT}/scripts/guided_workflow.py`;
call it with action `version` and no repository, issue or proposal.

<direct-user-invocation>
$ARGUMENTS
</direct-user-invocation>

Remain in the main conversation. The only accepted input is `--offline`, which
skips the one GitHub request. This command reads plugin metadata only: it never
updates, pulls, installs, rebuilds or deletes anything, and never runs the steps
it shows. The user runs those steps themselves.
