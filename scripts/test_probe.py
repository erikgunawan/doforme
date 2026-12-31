"""Try each reviewed test command once during setup, so a filter that selects no test shows up then.

A test command can pass review and still run nothing: an Xcode `-only-testing` filter that names a
file instead of the test class in it, or a Gradle `--tests` filter that matches no test class, makes
the runner report success with zero tests, or stop with "no tests found". Without a try, that only
shows up in a stage, after a model has spent its time. This module:

- notes, without running anything, a filter that names no test class in the repository, and for
  Xcode reads the file the filter names to list the test classes it declares (`static_notes`);
- runs each reviewed command once, only for the owner's approved probe digest, without a shell, in
  the repository, with the stage time limit, saves its whole output outside the repository and
  says how many tests it ran (`probe`).

It never edits source, never downloads on purpose (an offline command stays offline) and never
counts as a stage. It reads whether tests ran with the same table of runner counts Fix and Test use.
"""
from pathlib import Path
import re
import shlex
import subprocess
import time

import gradle_reports
from execution_runtime import ExecutionError, model_environment, run_process
from run_workflow import OFFLINE_CACHE_MISS, no_tests_executed, test_counts, tests_executed
from repo_policy import (ASSIGNMENT, executable_name, filter_matches, git, gradle_runs, offline_warm_up, safe_path,
                         test_class, test_path)
from test_output import saved_file

PROBE_OUTPUT_LIMIT = 50_000_000
SOURCE_LIMIT = 1_000_000
# Exit codes a shell gives a program it could not find or start; doforme runs without a shell,
# but a wrapper such as gradlew or a launcher passes them on.
NOT_STARTED_CODES = (126, 127)
NOT_STARTED = re.compile(r'command not found|No such file or directory|is not recognized as an internal|'
                         r'xcodebuild: error: (?:The (?:workspace|project) named|Unable to find a destination|'
                         r'Could not resolve package dependencies)|does not contain a scheme named', re.I)
SWIFT_DECLARATION = r'^[ \t]*(?:@\w+(?:\([^)\n]*\))?[ \t]+)*(?:(?:public|internal|private|fileprivate|open|final)[ \t]+)*{kind}[ \t]+{name}\b'
SWIFT_TEST_CLASS = re.compile(SWIFT_DECLARATION.format(kind='class', name=r'(\w+)') + r'[^{\n]*:[^{\n]*\bXCTestCase\b', re.M)
SWIFT_SUITE = re.compile(r'^[ \t]*@Suite\b[^\n]*\n?(?:[ \t]*@\w+[^\n]*\n)*' + SWIFT_DECLARATION.format(
    kind='(?:struct|class|actor|enum)', name=r'(\w+)').lstrip('^'), re.M)
SWIFT_TYPE = re.compile(SWIFT_DECLARATION.format(kind='(?:struct|class|actor|enum)', name=r'(\w+)'), re.M)
OBJC_TEST_CLASS = re.compile(r'^@interface[ \t]+(\w+)[ \t]*:[ \t]*XCTestCase\b', re.M)
XCODE_SOURCES = ('.swift', '.m', '.mm')


def _tracked(repo):
    try:
        return git(repo, 'ls-files').splitlines()
    except (OSError, subprocess.SubprocessError):
        return []


def _source(repo, name):
    try:
        path = safe_path(repo, name)
    except ValueError:
        return ''
    if path.is_symlink() or not path.is_file() or path.stat().st_size > SOURCE_LIMIT:
        return ''
    return path.read_text(encoding='utf-8', errors='replace')


def _argv(command):
    try:
        return shlex.split(command)
    except ValueError:
        return []


def xcode_filters(command):
    """The `-only-testing` identifiers of an xcodebuild command: (target, class or None, method or None)."""
    argv = _argv(command)
    if not any(executable_name(part) == 'xcodebuild' for part in argv):
        return []
    found, index = [], 0
    while index < len(argv):
        part = argv[index]
        value = None
        if part.startswith('-only-testing:'):
            value = part.split(':', 1)[1]
        elif part == '-only-testing' and index + 1 < len(argv):
            value = argv[index + 1]
            index += 1
        if value:
            pieces = value.split('/')
            found.append((value, pieces[0], pieces[1] if len(pieces) > 1 and pieces[1] else None,
                          pieces[2] if len(pieces) > 2 and pieces[2] else None))
        index += 1
    return found


def declared_test_types(text):
    """Test classes and suites a Swift or Objective-C file declares: XCTestCase subclasses, Swift Testing
    `@Suite` types, and, in a file that uses `@Test`, its other top-level types."""
    names = [*SWIFT_TEST_CLASS.findall(text), *SWIFT_SUITE.findall(text), *OBJC_TEST_CLASS.findall(text)]
    if not names and re.search(r'^[ \t]*@Test\b', text, re.M):
        names = SWIFT_TYPE.findall(text)
    return list(dict.fromkeys(names))


def _declares(text, name):
    return bool(re.search(SWIFT_DECLARATION.format(kind='(?:class|struct|actor|enum)', name=re.escape(name)), text, re.M)
                or re.search(r'^@interface[ \t]+' + re.escape(name) + r'\b', text, re.M))


def xcode_notes(repo, command, tracked):
    """A note for each `-only-testing` class that no tracked Swift or Objective-C file declares."""
    sources = [name for name in tracked if name.endswith(XCODE_SOURCES)]
    if not sources:
        return []
    notes = []
    texts = {}
    for value, target, name, method in xcode_filters(command):
        if not name:
            continue
        if not any(_declares(texts.setdefault(path, _source(repo, path)), name) for path in sources):
            files = [path for path in sources if Path(path).stem == name]
            classes = list(dict.fromkeys(found for path in files for found in declared_test_types(texts.setdefault(path, _source(repo, path)))))
            note = {'command': command, 'filter': value, 'problem': 'no_test_class',
                    'message': 'No Swift or Objective-C file here declares a test class named ' + name
                               + '; -only-testing takes the test class, not the file name, and xcodebuild '
                               'reports TEST SUCCEEDED with no test run when nothing matches'}
            if files:
                note['file'] = files[0]
                note['classes_in_file'] = classes
            if classes:
                note['suggested_filters'] = ['/'.join(part for part in (target, found, method) if part) for found in classes]
                note['message'] += ('. ' + files[0] + ' declares ' + ', '.join(classes) + '; use -only-testing:'
                                    + note['suggested_filters'][0] + (' (or one of the others)' if len(classes) > 1 else ''))
            notes.append(note)
    return notes


def gradle_notes(command, tracked):
    """A note for each Gradle `--tests` filter that matches no tracked Kotlin or Java test class."""
    runs = gradle_runs(command)
    if not runs:
        return []
    classes = [found for found in (test_class(name) for name in tracked if test_path(name)) if found]
    if not classes:
        return []
    notes = []
    for module, filters in runs:
        for pattern in filters:
            if not any((module is None or module.replace(':', '/') == folder) and filter_matches(pattern, name)
                       for folder, name in classes):
                notes.append({'command': command, 'filter': pattern, 'problem': 'no_test_class',
                              'message': 'The --tests filter ' + pattern + ' matches no Kotlin or Java test class'
                                         + (' in ' + module if module else '') + '; Gradle then stops with '
                                         '"No tests found for given includes"'})
    return notes


def static_notes(repo, commands):
    """Filter problems found by reading the repository only; nothing runs."""
    tracked = _tracked(repo)
    notes = []
    for command in commands:
        notes += xcode_notes(repo, command, tracked) + gradle_notes(command, tracked)
    return notes


def probe_environment(source=None):
    """The environment a probe run gets: no model, cloud or GitHub credentials."""
    environment = model_environment(source)
    for key in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN'):
        environment.pop(key, None)
    return environment


def _run(repo, command, timeout_seconds, outputs):
    argv = _argv(command)
    environment = probe_environment()
    start = 0
    while start < len(argv) and ASSIGNMENT.match(argv[start]):
        name, _, value = argv[start].partition('=')
        environment[name] = value
        start += 1
    path, saved = saved_file(outputs)
    gradle = gradle_reports.is_gradle(command)
    results = gradle_reports.snapshot(repo) if gradle else None
    began = time.monotonic()
    stopped = None
    try:
        executed = run_process(argv[start:], cwd=repo, env=environment, timeout_seconds=timeout_seconds,
                               output_limit_bytes=PROBE_OUTPUT_LIMIT)
    except ExecutionError as error:
        stopped, executed = error.reason, error.partial_result
    seconds = round(time.monotonic() - began, 1)
    text = (executed.stdout + ('\n' if executed.stdout and executed.stderr else '') + executed.stderr) if executed else ''
    if gradle and executed is not None and not stopped:
        text = gradle_reports.with_note(text, gradle_reports.empty_run_note(repo, results))
    with saved:
        saved.write(text.encode('utf-8'))
    code = None if executed is None or stopped else executed.returncode
    return text, code, stopped, seconds, path


def count_line(text):
    """The line that holds the largest test count the output prints, read with the counts Fix and Test use,
    or an empty string when it prints none."""
    counts = test_counts(text)
    return max(counts, key=lambda item: item[0])[1][:200] if counts else ''


def outcome(text, code, stopped, command):
    """(outcome, the runner's count line, message) for one probe run."""
    empty = no_tests_executed(text) if text else ''
    line = count_line(text) if text and not empty else ''
    if stopped == 'start_failed' or (code in NOT_STARTED_CODES and not line) or (code and not line and NOT_STARTED.search(text)):
        return 'did_not_start', line, ('The command did not start: check the program name, its path, the '
                                       'workspace or project and the scheme')
    if code and OFFLINE_CACHE_MISS.search(text):
        warm = offline_warm_up(command)
        return 'offline_cache', line, ('No test ran: a dependency is not in the local cache and the command does '
                                       'not download. Run ' + (warm or 'it without its offline option')
                                       + ' once with network access, then try again')
    if stopped == 'timeout':
        return 'timed_out', line, ('The command did not finish within the stage time limit; a stage would stop '
                                   'the same way. Run the warm-up first, or raise timeout_seconds')
    if stopped:
        return 'stopped', line, 'The run stopped early (' + stopped + '); read the saved output'
    if empty:
        return 'no_tests_selected', empty, ('The command ran no test (it printed "' + empty + '")'
                                            + (' and still exited with 0' if code == 0 else '') + ': its filter '
                                            'selects nothing or the runner finds no test files. Fix it before '
                                            'saving, or Fix and Test stop on a run with no test')
    if not line:
        return 'count_unknown', '', ('doforme could not read from this output whether tests ran; read the saved '
                                     'output to check')
    return 'ran_tests', line, ('Tests ran; the runner printed "' + line + '"'
                               + ('' if code == 0 else '. The command exited with ' + str(code)
                                  + ', which is expected while the bug is not fixed yet'))


def probe(repo, commands, timeout_seconds, outputs):
    """Run each command once, in order, and report what each run showed."""
    Path(outputs).mkdir(mode=0o700, parents=True, exist_ok=True)
    before = set(git(repo, 'status', '--porcelain', '--untracked-files=normal').splitlines())
    results = []
    for command in commands:
        text, code, stopped, seconds, path = _run(repo, command, timeout_seconds, outputs)
        kind, line, message = outcome(text, code, stopped, command)
        results.append({'command': command, 'outcome': kind, 'tests_executed': tests_executed(text) if text else None,
                        'count_line': line, 'exit_code': code,
                        'seconds': seconds, 'message': message, 'saved_output': str(path)})
    after = set(git(repo, 'status', '--porcelain', '--untracked-files=normal').splitlines())
    left = sorted(line[3:] for line in after - before)
    return results, left
