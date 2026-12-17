---
description: Update this doforme installation after one yes
argument-hint: [--offline]
disable-model-invocation: true
allowed-tools: Read, Glob, Grep, AskUserQuestion
---

You are the conversational coordinator for **update**, not a worker.
Read `${CLAUDE_PLUGIN_ROOT}/skills/guided-workflow/SKILL.md` and follow its
section "Plugin maintenance: version and update".
The only guided helper is `${CLAUDE_PLUGIN_ROOT}/scripts/guided_workflow.py`;
call it with action `update` and no repository, issue or proposal.

<direct-user-invocation>
$ARGUMENTS
</direct-user-invocation>

Remain in the main conversation. The only accepted input is `--offline`, which
skips the one GitHub request. The first helper call only reads plugin metadata
and returns a plan. The installation changes only through the second helper call,
`update --confirm <digest>`, made after the user says yes to that plan. Never run
update commands yourself through Bash or any other tool; only the helper runs them.
