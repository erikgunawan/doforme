"""Tell from the files a Gradle test task writes whether it ran any test.

A Gradle test task whose `--tests` filter matches nothing stops with "No tests found
for given includes", unless the build sets `failOnNoMatchingTests = false`. Then the
task finishes, prints no count and the build says BUILD SUCCESSFUL, so the output
alone looks like a green run. The task still writes its results: Gradle deletes the
task's binary results folder before it runs, writes `binary/results.bin` again, and
leaves that file empty when no test ran; with JUnit XML reports on, it also deletes
the old `TEST-*.xml` files and writes one per test class that ran.

doforme runs each authorized test command itself. For a Gradle command it notes these
files before the run (`snapshot`) and, after it, adds one line to the output
(`empty_run_note`) when every `results.bin` the run wrote is empty and no JUnit XML
report it wrote holds a test case. The host reads that line as a count of 0, so the
run is neither green nor red. When the run wrote no `results.bin` (the task did not
run, or a Gradle version or build writes its results elsewhere), or anything it wrote
shows a test, no line is added and the run is judged by its output as before.
"""
import os
from pathlib import Path
import re

from repo_policy import gradle_runs

NOTE_PREFIX = 'doforme: Gradle test results: '
NOTE = re.compile('^' + re.escape(NOTE_PREFIX) + r'0 tests ran\b.*$', re.M)
# Folders that never hold a Gradle project's build folder, or are too large to walk for one.
SKIPPED = frozenset(('.git', '.gradle', '.kotlin', '.idea', 'node_modules', '.doforme', '.build', 'DerivedData', 'Pods'))
FOLDER_LIMIT = 50_000
XML_LIMIT = 20_000_000
TEST_CASE = re.compile(rb'<testcase[\s>/]')


def is_gradle(command):
    return bool(gradle_runs(command))


def _stamp(path):
    try:
        stat = path.stat()
    except OSError:
        return None
    return stat.st_ino, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size


def _result_folders(repo):
    """Each `build/test-results` folder under repo, without following links."""
    found, seen = [], 0
    for folder, names, _ in os.walk(repo, followlinks=False):
        seen += 1
        if seen > FOLDER_LIMIT:
            break
        if Path(folder).name == 'build':
            if 'test-results' in names:
                found.append(Path(folder) / 'test-results')
            names[:] = []
            continue
        names[:] = [name for name in names if name not in SKIPPED]
    return found


def snapshot(repo):
    """The results files of every Gradle test task under repo, by path, with what identifies each version."""
    files = {}
    for results in _result_folders(repo):
        try:
            tasks = [task for task in results.iterdir() if task.is_dir() and not task.is_symlink()]
        except OSError:
            continue
        for task in tasks:
            for path in [task / 'binary' / 'results.bin', *task.glob('TEST-*.xml')]:
                if not path.is_symlink() and path.is_file():
                    files[str(path)] = _stamp(path)
    return files


def written(before, after):
    """The files in after that the run created or wrote again."""
    return [Path(path) for path, stamp in after.items() if stamp is not None and before.get(path) != stamp]


def _holds_a_test(path):
    try:
        if path.stat().st_size > XML_LIMIT:
            return True  # Too large to read here; a report this size has tests in it.
        return bool(TEST_CASE.search(path.read_bytes()))
    except OSError:
        return True


def empty_run_note(repo, before):
    """The line to add to a Gradle run's output when the results it wrote show that no test ran, or ''."""
    changed = written(before, snapshot(repo))
    binary = [path for path in changed if path.name == 'results.bin']
    if not binary:
        return ''
    try:
        if any(path.stat().st_size for path in binary):
            return ''
    except OSError:
        return ''
    if any(_holds_a_test(path) for path in changed if path.suffix == '.xml'):
        return ''
    names = sorted(os.path.relpath(path, repo) for path in binary)
    return (NOTE_PREFIX + '0 tests ran (each results.bin this run wrote is empty: ' + ', '.join(names[:5])
            + (' and ' + str(len(names) - 5) + ' more' if len(names) > 5 else '') + ')')


def with_note(output, note):
    if not note:
        return output
    return output + ('' if not output or output.endswith('\n') else '\n') + note + '\n'
