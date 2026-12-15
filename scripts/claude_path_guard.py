"""PreToolUse hook for Claude workers: refuse credential paths whatever their case.

Claude Code matches its own `Read(**/.env*)` deny rules, and doforme cannot prove
those globs ignore case on a case-insensitive filesystem (default macOS and
Windows), where `.ENV` opens `.env`. This hook applies the same folded-name check
as `repo_policy.safe_path` to every path a file tool names. It reads one JSON
object from standard input and exits 2 with a reason to block; 0 to continue.
"""
import json
from pathlib import Path, PureWindowsPath
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_policy import secret_part  # noqa: E402

PATH_FIELDS = {'Read': ('file_path',), 'Edit': ('file_path',), 'MultiEdit': ('file_path',),
               'Write': ('file_path',), 'NotebookEdit': ('notebook_path',), 'NotebookRead': ('notebook_path',),
               'Glob': ('path', 'pattern'), 'Grep': ('path', 'glob')}


def refused(tool, tool_input):
    """Return the first credential path a file tool would touch, or None."""
    if not isinstance(tool_input, dict):
        return '<invalid input>'
    for field in PATH_FIELDS.get(tool, ()):
        value = tool_input.get(field)
        if value is None:
            continue
        if not isinstance(value, str):
            return '<invalid ' + field + '>'
        # Windows separators too, so `C:\\repo\\.ENV` is split like `/repo/.ENV`.
        for part in PureWindowsPath(value).parts:
            if secret_part(part.strip('\\/')):
                return value
    return None


def main(stream=sys.stdin):
    try:
        event = json.load(stream)
        tool, tool_input = event['tool_name'], event.get('tool_input', {})
    except (ValueError, KeyError, TypeError):
        print('doforme path guard: unreadable hook input', file=sys.stderr)
        return 2
    path = refused(tool, tool_input)
    if path is not None:
        print('doforme path guard: credential path refused: ' + path, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
