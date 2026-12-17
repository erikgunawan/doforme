"""PreToolUse hook for the Claude fix worker: tests run red before source changes.

The bug-fixing method writes the planned tests first, runs an authorized test
command on the unchanged source, and only then edits source. A worker that wrote
both at once cannot show that its tests catch the bug, so the stage fails after
all its work. This hook refuses an edit of a file that is not a test file until
an authorized test command has run in this stage. After that run, source edits
stay allowed for the rest of the stage. Whether that run
was red is checked by the host from the tool results, after the stage.

Called with `--gate FILE`, a JSON object with `repo`, `test_commands` and
`state` (a file this hook keeps). It reads one hook event from standard input
and exits 2 with a reason to block; 0 to continue.
"""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_policy import test_path  # noqa: E402

EDIT_FIELDS = {'Edit': 'file_path', 'MultiEdit': 'file_path', 'Write': 'file_path', 'NotebookEdit': 'notebook_path'}


def relative(repo, value, base):
    path = os.path.realpath(os.path.join(base or repo, os.path.expanduser(value)))
    try:
        return os.path.relpath(path, repo)
    except ValueError:
        return value


def decide(gate, state, tool, tool_input, base=None):
    """Return (reason or None, new state)."""
    state = dict(state)
    if tool == 'Bash':
        if tool_input.get('command') in gate['test_commands']:
            state['source_unlocked'] = True
        return None, state
    field = EDIT_FIELDS.get(tool)
    if field is None or not isinstance(tool_input.get(field), str):
        return None, state
    name = relative(os.path.realpath(gate['repo']), tool_input[field], base)
    if test_path(name) or state.get('source_unlocked'):
        return None, state
    return ('doforme order guard: ' + name + ' is source. Write the planned tests first, run the authorized '
            'test command and record its failure on the unchanged source, then edit source.'), state


def main(argv=None, stream=sys.stdin):
    arguments = sys.argv[1:] if argv is None else list(argv)
    if len(arguments) != 2 or arguments[0] != '--gate':
        print('doforme order guard: usage: claude_order_guard.py --gate FILE', file=sys.stderr)
        return 2
    try:
        gate = json.loads(Path(arguments[1]).read_text())
        event = json.load(stream)
        tool, tool_input = event['tool_name'], event.get('tool_input', {})
        if not isinstance(tool_input, dict):
            raise TypeError('tool_input')
        state_file = Path(gate['state'])
        state = json.loads(state_file.read_text()) if state_file.exists() else {}
    except (OSError, ValueError, KeyError, TypeError):
        print('doforme order guard: unreadable gate or hook input', file=sys.stderr)
        return 2
    reason, state = decide(gate, state, tool, tool_input, event.get('cwd'))
    temporary = state_file.with_suffix('.tmp')
    temporary.write_text(json.dumps(state))
    os.replace(temporary, state_file)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
