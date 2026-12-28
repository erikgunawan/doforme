"""PreToolUse hook for the Claude fix worker: edits stay in scope, and tests run red before source changes.

The bug-fixing method writes the planned tests first, runs an authorized test
command on the unchanged source, and only then edits source. A worker that wrote
both at once cannot show that its tests catch the bug, so the stage fails after
all its work. This hook refuses an edit of a file that is not a test file until
an authorized test command has run in this stage. After that run, source edits
stay allowed for the rest of the stage. Whether that run
was red is checked by the host from the tool results, after the stage.

It also refuses, before the call, every edit the stage audit would refuse after
the stage (`repo_policy.fix_edit_refused`): a tool other than Edit or Write, or a
path that is not one of the approved edit paths. Before, Claude Code itself denied
an edit outside the approved paths, and that denial stopped the stage.

Called with `--gate FILE`, a JSON object with `repo`, `test_commands`,
`edit_paths` and `state` (a file this hook keeps). With `receipts` (a private
folder) and `path_guard` (the path guard's `repo`, `roots` and `saved`), the hook
writes a receipt for each edit it refuses and tells the worker to go on without
it; the host lets those receipted refusals pass. It writes none when the path
guard refuses the same call (a credential name, a path outside the roots, a
protected repository path), so such a refusal still stops the stage.

It reads one hook event from standard input and exits 2 with a reason to block;
0 to continue.
"""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from claude_path_guard import receipted, refused as path_refused  # noqa: E402
from repo_policy import fix_edit_refused, test_path  # noqa: E402

EDIT_FIELDS = {'Edit': 'file_path', 'MultiEdit': 'file_path', 'Write': 'file_path', 'NotebookEdit': 'notebook_path'}
GOES_ON = ' This refusal does not stop the stage: continue without this call.'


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
    if field is None:
        return None, state
    value = tool_input.get(field)
    if 'edit_paths' in gate:
        reason = fix_edit_refused(gate['repo'], gate['edit_paths'], tool, value, base)
        if reason is not None:
            return ('doforme edit guard: ' + reason + '. Edit only the authorized edit paths, with Edit or Write; '
                    'if the plan needs a change elsewhere, finish with status blocked and name that path.'), state
    if not isinstance(value, str):
        return None, state
    name = relative(os.path.realpath(gate['repo']), value, base)
    if test_path(name) or state.get('source_unlocked'):
        return None, state
    return ('doforme order guard: ' + name + ' is source. Write the planned tests first, run the authorized '
            'test command and record its failure on the unchanged source, then edit source.'), state


def receipt_allowed(gate, tool, tool_input, event):
    """Whether the stage may go on without this refused call: only when the path guard, which runs
    beside this hook, does not refuse it too."""
    guard = gate.get('path_guard')
    if not isinstance(gate.get('receipts'), str) or not isinstance(guard, dict):
        return False
    try:
        repo, roots, saved = guard['repo'], list(guard['roots']), list(guard.get('saved', []))
    except (KeyError, TypeError):
        return False
    return path_refused(tool, tool_input, roots, event.get('cwd'), event.get('session_id'), saved, repo) is None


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
        for key in ('cwd', 'session_id'):
            if event.get(key) is not None and not isinstance(event[key], str):
                raise TypeError(key)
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
        if (receipt_allowed(gate, tool, tool_input, event)
                and receipted(gate['receipts'], tool, tool_input, event.get('tool_use_id'))):
            reason += GOES_ON
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
