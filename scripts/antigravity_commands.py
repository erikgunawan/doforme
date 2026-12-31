"""Exact approved command execution for a host-marked native worker only."""
import json
import os
from pathlib import Path
import shlex
import uuid

import gradle_reports
from execution_runtime import model_environment, run_process
from repo_policy import SAFE_GIT_PREFIX, config_checked
from workflow_state import write_json

VALIDATION_TOOL = {'name': 'run', 'description': 'Run one host-approved command by its supplied command_index. '
        'Returns actual exit status and captured output; a nonzero test result is data, not tool failure.',
        'inputSchema': {'type': 'object', 'properties': {'command_index': {'type': 'integer', 'minimum': 0}},
                        'required': ['command_index'], 'additionalProperties': False}}


OUTPUT_LIMIT = 100_000
OUTPUT_HEAD = 20_000


def kept_output(output):
    """All of a short output; of a long one its start and its end, where a test run sums up which tests
    failed, with how much was left out between them."""
    if len(output) <= OUTPUT_LIMIT:
        return output
    tail = OUTPUT_LIMIT - OUTPUT_HEAD
    return (output[:OUTPUT_HEAD] + '\n\n[doforme: ' + str(len(output) - OUTPUT_LIMIT) + ' characters left out here; '
            'this shows the first ' + str(OUTPUT_HEAD) + ' and the last ' + str(tail) + ' characters]\n\n' + output[-tail:])


def commands_for(stage, config):
    from run_workflow import permitted_bash_calls
    commands = permitted_bash_calls(stage, config) if stage in ('fix', 'test', 'review', 'pr') else []
    if stage in ('review', 'pr'):
        commands += [shlex.join([*SAFE_GIT_PREFIX, 'hash-object', '--no-filters', '--', path]) for path in config['edit_paths']]
    return commands


def execute(policy, index):
    if type(index) is not int or not isinstance(policy, dict):
        raise ValueError('An exact reviewed command index is required')
    repo = Path(policy['repo']).resolve()
    config = config_checked(repo, policy['config'], allow_existing_artifacts=True)
    commands = commands_for(policy['stage'], config)
    if policy.get('commands') != commands or not 0 <= index < len(commands):
        raise ValueError('Command is outside the reviewed worker scope')
    receipts = Path(policy['receipts'])
    if (not receipts.is_dir() or any(p.is_symlink() for p in (receipts, *receipts.parents)) or
            receipts.stat().st_mode & 0o077 or receipts.is_relative_to(repo)):
        raise ValueError('Execution receipts require a private external directory')
    if (receipts / 'denied').exists():
        raise ValueError('A previous permission denial stopped this worker')
    if len(list(receipts.glob('execution-*.json'))) >= 100:
        raise ValueError('Worker command limit reached; no automatic retry')
    env = model_environment()
    for name in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN', 'DOFORME_AGY_GUARD'):
        env.pop(name, None)
    gradle = gradle_reports.is_gradle(commands[index])
    results = gradle_reports.snapshot(repo) if gradle else None
    result = run_process(shlex.split(commands[index]), cwd=repo, env=env,
                         timeout_seconds=config['timeout_seconds'], termination_grace=.1)
    output = result.stdout + ('\n' + result.stderr if result.stderr else '')
    if gradle:
        # A Gradle test task whose filter matched nothing prints no count; its empty results show it.
        output = gradle_reports.with_note(output, gradle_reports.empty_run_note(repo, results))
    record = {'receipt_id': str(uuid.uuid4()), 'command_index': index, 'command': commands[index],
              'exit_code': result.returncode, 'output': kept_output(output),
              'output_truncated': len(output) > OUTPUT_LIMIT}
    write_json(receipts / ('execution-' + record['receipt_id'] + '.json'), record)
    return record
