"""Keep the whole output of an authorized test command where the worker can read it.

A long failing test run is the run the worker most needs to read, and Claude Code
can cut such a result in the middle without saving the rest, so the names of the
failing tests are lost. doforme therefore runs the command itself:

- As a PreToolUse hook for Bash (`--hook --gate FILE`), it sends an exact
  authorized test command of the stage on to this runner. The worker still types
  the authorized command; the host still checks that command in the trace.
- As the runner (`--gate FILE --run INDEX`), it runs that command (no shell), in the
  repository, saves its whole combined output to a new file in the stage's private
  folder, prints a short view (the start, the lines between that name failures or
  errors, and the end) with the path of the saved file, and exits with the
  command's exit status. The worker may Read or Grep that file.

The gate file is a JSON object the host writes in a private folder outside the
repository: `repo`, `test_commands` and `outputs` (the folder for saved output).
"""
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys

import gradle_reports

# Claude Code has kept as little as about 10,000 characters of a failing command's output, so the view
# stays below that and names the saved file at its start and its end, which such a cut keeps.
INLINE_LIMIT = 8_000
HEAD_CHARS = 1_500
TAIL_CHARS = 3_500
MARKED_CHARS = 2_500
SAVED_LIMIT_BYTES = 50_000_000
SAVED_NAME = re.compile(r'^run-[0-9]{1,4}\.txt$')
SAVED_NOTE = 'doforme saved output: '
MARKED_LINE = re.compile(r'not ok|\bfail|\berror|assert|exception|panic|✖|✗|\bgagal\b', re.I)


def runner_call(gate, index):
    """The Bash command that runs authorized test command INDEX through this runner."""
    return shlex.join([sys.executable, '-B', str(Path(__file__).resolve()), '--gate', str(gate), '--run', str(index)])


def bounded_view(text, inline_limit=INLINE_LIMIT):
    """The output itself when short; otherwise its start, the lines in between that name failures
    or errors (as many as fit), its end, and how much was left out."""
    if len(text) <= inline_limit:
        return text, False
    head, middle, tail = text[:HEAD_CHARS], text[HEAD_CHARS:-TAIL_CHARS], text[-TAIL_CHARS:]
    marked, size = [], 0
    for line in middle.splitlines():
        if MARKED_LINE.search(line):
            line = line[:500]
            if size + len(line) + 1 > MARKED_CHARS:
                marked.append('[more lines that name failures or errors are in the saved output]')
                break
            marked.append(line)
            size += len(line) + 1
    parts = [head, '\n\n[doforme: the output was ' + str(len(text)) + ' characters, too long to show whole. '
             'This shows its first ' + str(HEAD_CHARS) + ' characters, the lines between that name failures or '
             'errors, and its last ' + str(TAIL_CHARS) + ' characters.]\n']
    if marked:
        parts.append('[doforme: lines between that name failures or errors]\n' + '\n'.join(marked) + '\n')
    parts.append('[doforme: the last ' + str(TAIL_CHARS) + ' characters]\n' + tail)
    return ''.join(parts), True


def gate_checked(path):
    gate = json.loads(Path(path).read_text())
    if (not isinstance(gate, dict) or not isinstance(gate.get('repo'), str) or not isinstance(gate.get('outputs'), str)
            or not isinstance(gate.get('test_commands'), list)
            or not all(isinstance(command, str) for command in gate['test_commands'])):
        raise ValueError('malformed gate')
    return gate


def hook(gate_path, event):
    """The PreToolUse answer for one event: None, or the JSON that sends the command on to the runner."""
    gate = gate_checked(gate_path)
    if not isinstance(event, dict) or event.get('tool_name') != 'Bash':
        return None
    tool_input = event.get('tool_input')
    if not isinstance(tool_input, dict) or tool_input.get('run_in_background') is True:
        return None
    command = tool_input.get('command')
    if command not in gate['test_commands']:
        return None
    call = runner_call(gate_path, gate['test_commands'].index(command))
    return {'hookSpecificOutput': {
        'hookEventName': 'PreToolUse', 'permissionDecision': 'allow',
        'permissionDecisionReason': 'doforme runs this authorized test command and saves its whole output',
        'updatedInput': {**tool_input, 'command': call}}}


def saved_file(outputs):
    """A new file for one run in the private outputs folder, opened exclusively."""
    folder = Path(outputs)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('saved output folder missing')
    for number in range(1, 10_000):
        path = folder / ('run-' + str(number) + '.txt')
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        except FileExistsError:
            continue
        return path, os.fdopen(descriptor, 'wb')
    raise ValueError('saved output limit reached')


def run(gate_path, index, out=sys.stdout):
    gate = gate_checked(gate_path)
    commands = gate['test_commands']
    if not 0 <= index < len(commands):
        raise ValueError('not an authorized test command')
    path, saved = saved_file(gate['outputs'])
    gradle = gradle_reports.is_gradle(commands[index])
    results = gradle_reports.snapshot(gate['repo']) if gradle else None
    process = subprocess.Popen(shlex.split(commands[index]), cwd=gate['repo'], stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)

    def stop(signum, frame):
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except OSError:
            pass
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    read = written = 0
    last = b''
    with saved:
        while True:
            chunk = process.stdout.read(65536)
            if not chunk:
                break
            read += len(chunk)
            if written < SAVED_LIMIT_BYTES:
                kept = chunk[:SAVED_LIMIT_BYTES - written]
                saved.write(kept)
                last = kept[-1:] or last
                written = min(read, SAVED_LIMIT_BYTES)
        code = process.wait()
        # Gradle prints no count for a test task whose filter matched nothing when the build allows that;
        # the results the task wrote show it, and doforme adds a line that says so.
        note = gradle_reports.empty_run_note(gate['repo'], results) if gradle else ''
        if note:
            saved.write((b'\n' if last not in (b'', b'\n') else b'') + note.encode() + b'\n')
    text = path.read_bytes().decode('utf-8', errors='replace')
    view, shortened = bounded_view(text)
    if shortened or read > written:
        note = ('[doforme: the whole output' + (' (its first ' + str(SAVED_LIMIT_BYTES) + ' bytes)' if read > written else '')
                + ' is saved in the file named on the next line. Read or Grep that file to see the rest; do not '
                'look for saved output anywhere else.]\n' + SAVED_NOTE + str(path) + '\n')
        view = note + '\n' + view + '\n\n' + note
    out.write(view)
    out.flush()
    return code if code >= 0 else 128 - code


def main(argv=None, stream=sys.stdin):
    arguments = sys.argv[1:] if argv is None else list(argv)
    try:
        if arguments[:1] == ['--hook'] and len(arguments) == 3 and arguments[1] == '--gate':
            try:
                answer = hook(arguments[2], json.load(stream))
            except (OSError, ValueError, KeyError, TypeError):
                return 0  # The command then runs as typed, still checked by the host; never a refusal.
            if answer is not None:
                print(json.dumps(answer))
            return 0
        if len(arguments) == 4 and arguments[0] == '--gate' and arguments[2] == '--run' and arguments[3].isdigit():
            return run(arguments[1], int(arguments[3]))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print('doforme test output: ' + str(error), file=sys.stderr)
        return 2
    print('doforme test output: usage: test_output.py --hook --gate FILE | --gate FILE --run INDEX', file=sys.stderr)
    return 2


if __name__ == '__main__':
    sys.exit(main())
