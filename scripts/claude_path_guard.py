"""PreToolUse hook for Claude workers: keep file tools inside the run's folders.

Claude Code matches its own `Read(**/.env*)` deny rules, and doforme cannot prove
those globs ignore case on a case-insensitive filesystem (default macOS and
Windows), where `.ENV` opens `.env`. This hook applies the same folded-name check
as `repo_policy.safe_path` to every path a file tool names.

Called with one or more `--root DIR` arguments (the target repository and the
plugin), it also refuses any path that resolves outside those folders, after
following symlinks, so a worker cannot read `~/.claude/.credentials.json`,
`~/.config/gh/hosts.yml` or another credential that no name list covers. The
exceptions are read-only (Read and Grep) and cover output Claude Code saved for
the worker: its tool-results folder under the configuration folder, where it
saves tool output too large to show inline, and the worker session's own
command-output files under Claude Code's temp folder
(`<temp>/claude-<uid>/<project>/<session>/tasks/<id>.output`). The session is
the `session_id` of the hook input; without one, only tool-results count. With
`--saved DIR`, the folder in which doforme itself saves the whole output of the
stage's authorized test commands (scripts/test_output.py), Read and Grep of a
file inside it are allowed too.

It reads one JSON object from standard input and exits 2 with a reason to
block; 0 to continue.
"""
import json
import os
from pathlib import Path, PureWindowsPath
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from repo_policy import claude_task_output, claude_tool_results, secret_part  # noqa: E402

PATH_FIELDS = {'Read': ('file_path',), 'Edit': ('file_path',), 'MultiEdit': ('file_path',),
               'Write': ('file_path',), 'NotebookEdit': ('notebook_path',), 'NotebookRead': ('notebook_path',),
               'Glob': ('path', 'pattern'), 'Grep': ('path', 'glob')}
# Fields holding a glob filter rather than a location: only an absolute one is placed.
PATTERN_FIELDS = {('Glob', 'pattern'), ('Grep', 'glob')}
GLOB_CHARACTERS = '*?[{'
# Tools that may open output Claude Code saved for the worker; never Edit, Write or Glob.
SAVED_OUTPUT_TOOLS = ('Read', 'Grep')


def secret_named(value):
    # Windows separators too, so `C:\\repo\\.ENV` is split like `/repo/.ENV`.
    return any(secret_part(part.strip('\\/')) for part in PureWindowsPath(value).parts)


def inside(path, folder):
    try:
        return os.path.commonpath([path, folder]) == folder
    except ValueError:  # Different drives on Windows.
        return False


def saved_output(tool, path, session, saved=()):
    """A Read or Grep of output Claude Code, or doforme in a saved folder, kept for this worker session."""
    if tool not in SAVED_OUTPUT_TOOLS:
        return False
    if any(path != folder and inside(path, folder) for folder in saved):
        return True
    if claude_tool_results(path):
        return True
    return isinstance(session, str) and bool(session) and claude_task_output(path, session)


def placed(tool, field, value, roots, base, session=None, saved=()):
    """Why a value resolving outside the roots, or through a link to a credential, is refused."""
    if not roots:
        return None
    if (tool, field) in PATTERN_FIELDS:
        if not (os.path.isabs(value) or value.startswith('~')):
            return None  # A relative filter stays under the searched path.
        cut = min((value.index(c) for c in GLOB_CHARACTERS if c in value), default=len(value))
        value = value[:cut] or os.sep
    path = os.path.realpath(os.path.join(base, os.path.expanduser(value)))
    for root in roots:
        if inside(path, root):
            # A symlink such as notes.md -> .env resolves to a credential name.
            return 'credential path refused: ' + value if secret_named(os.path.relpath(path, root)) else None
    return None if saved_output(tool, path, session, saved) else 'path outside the repository and plugin refused: ' + value


def refused(tool, tool_input, roots=(), base=None, session=None, saved=()):
    """Return why a path the file tool would touch is refused, or None."""
    if not isinstance(tool_input, dict):
        return 'unreadable tool input'
    base = base or (roots[0] if roots else os.getcwd())
    for field in PATH_FIELDS.get(tool, ()):
        value = tool_input.get(field)
        if value is None:
            continue
        if not isinstance(value, str):
            return 'unreadable ' + field
        if secret_named(value):
            return 'credential path refused: ' + value
        reason = placed(tool, field, value, roots, base, session, saved)
        if reason is not None:
            return reason
    return None


def folders_from(argv):
    """The --root folders and the --saved folders of the arguments."""
    roots, saved = [], []
    arguments = list(argv)
    while arguments:
        flag = arguments.pop(0)
        if flag not in ('--root', '--saved') or not arguments:
            raise ValueError('usage: claude_path_guard.py [--root DIR]... [--saved DIR]...')
        (roots if flag == '--root' else saved).append(os.path.realpath(arguments.pop(0)))
    return roots, saved


def roots_from(argv):
    return folders_from(argv)[0]


def main(argv=None, stream=sys.stdin):
    try:
        roots, saved = folders_from(sys.argv[1:] if argv is None else argv)
    except ValueError as error:
        print('doforme path guard: ' + str(error), file=sys.stderr)
        return 2
    try:
        event = json.load(stream)
        tool, tool_input = event['tool_name'], event.get('tool_input', {})
        base, session = event.get('cwd'), event.get('session_id')
        if base is not None and not isinstance(base, str):
            raise TypeError('cwd')
        if session is not None and not isinstance(session, str):
            raise TypeError('session_id')
    except (ValueError, KeyError, TypeError):
        print('doforme path guard: unreadable hook input', file=sys.stderr)
        return 2
    reason = refused(tool, tool_input, roots, base, session, saved)
    if reason is not None:
        print('doforme path guard: ' + reason, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
