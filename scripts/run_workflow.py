"""Local sequential workflow adapter. No remote publication or Git mutations."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shlex
import signal
import stat
import subprocess
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from workflow_state import Checkpoints, atomic_text, attempt_limit, digest, write_json
from execution_runtime import ExecutionError, model_environment as execution_environment, run_process

PLUGIN = Path(__file__).resolve().parents[1]
ORDER = ('analyze', 'plan', 'fix', 'test', 'review', 'pr')
AGENTS = ('investigator', 'planner', 'fixer', 'tester', 'reviewer', 'pr-preparer')
SKILLS = ('bug-resolution', 'bug-planning', 'bug-fixing', 'bug-testing', 'bug-review', 'pr-preparation')
SCHEMA = {'type': 'object', 'additionalProperties': False, 'properties': {
    'stage': {'enum': list(ORDER)},
    'status': {'enum': ['complete', 'blocked', 'failed']},
    'verdict': {'enum': ['valid_bug', 'not_a_bug', 'duplicate', 'needs_information', 'pass', 'changes_requested', 'blocked', 'not_applicable']},
    'requirements_status': {'enum': ['verified_for_scope', 'needs_information', 'conflict', 'not_applicable']},
    'technical_validation': {'enum': ['passed_scoped', 'failed', 'not_run']},
    'business_acceptance': {'enum': ['not_evaluated']},
    'resolution_status': {'enum': ['not_established']},
    'revision': {'type': 'string'},
    'report': {'type': 'string', 'minLength': 1},
}}
SCHEMA['required'] = list(SCHEMA['properties'])
from repo_policy import (SAFE_GIT_PREFIX, api_dump_files, build_output_match, changed_names, config_checked, fix_edit_refused, folded_name, git, git_environment,
                         git_metadata_read, offline_warm_up, repository_read_refused, rerun_checked, safe_path, claude_saved_output, saved_output_paths, secret_part,
                         test_command_checked, test_path)
from repo_profile import build_dir_hint, committed_build_outputs
from gradle_reports import NOTE as GRADLE_EMPTY_RESULTS
from test_output import SAVED_NOTE, SAVED_NAME, runner_call

GIT_INSPECTIONS = ('rev-parse --show-toplevel', 'rev-parse HEAD', 'status --porcelain',
                   'diff --no-ext-diff --no-textconv', 'diff --no-ext-diff --no-textconv --check')


def permitted_bash_calls(stage, config):
    commands = [' '.join(SAFE_GIT_PREFIX) + ' ' + item for item in GIT_INSPECTIONS]
    if stage in ('fix', 'test'):
        commands += config['test_commands']
    return commands


def tracked_symlinks(repo):
    """Paths the Git index records as symlinks (mode 120000); empty outside a Git checkout."""
    try:
        listing = git(repo, 'ls-files', '-s', '-z')
    except (OSError, subprocess.SubprocessError):
        return set()
    result = set()
    for entry in listing.split('\0'):
        metadata, _, path = entry.partition('\t')
        if path and metadata.split(' ', 1)[0] == '120000':
            result.add(path)
    return result


def symlink_checked(repo, path, relative):
    """The target of a tracked symlink that stays inside the repository, or why it is refused.

    The link itself is recorded, never followed: what it points at is scanned at its own
    path. So the target must be a relative path that stays in the repository, also after
    every link on the way is resolved, and must not reach Git metadata, whose changes the
    snapshot cannot see, or a credential name."""
    target = os.readlink(path)
    shown = relative + ' -> ' + target
    if not target or '\0' in target or os.path.isabs(target) or PureWindowsPath(target).anchor:
        raise ValueError('Symlink in target points to an absolute path: ' + shown +
                         '; only a relative link that stays inside the repository is allowed')
    root = os.path.realpath(repo)
    lexical = os.path.normpath(os.path.join(os.path.dirname(relative), target))
    resolved = os.path.realpath(path)
    if (lexical == '..' or lexical.startswith('..' + os.sep) or os.path.isabs(lexical)
            or os.path.commonpath([root, resolved]) != root):
        raise ValueError('Symlink in target points outside the repository: ' + shown)
    if resolved == root:
        raise ValueError('Symlink in target points at the repository root: ' + shown)
    parts = [*Path(lexical).parts, *Path(os.path.relpath(resolved, root)).parts]
    if any(folded_name(part) == '.git' or secret_part(part) for part in parts):
        raise ValueError('Symlink in target points at Git metadata or a credential: ' + shown)
    return target


def snapshot(repo):
    """Bounded full file scan, excluding Git metadata and committed build output folders.

    A symlink is allowed only when Git tracks it and it points inside the repository; it is
    recorded by its target, not followed. Any other symlink stops the scan."""
    result = {}
    total = 0
    sizes = {}
    repo = Path(repo)
    outputs = committed_build_outputs(repo)
    tracked = git(repo, 'ls-files', '-z').split('\0') if outputs else []
    links = None
    for directory, folders, files in os.walk(repo, followlinks=False):
        folders[:] = sorted(x for x in folders if x != '.git')
        for name in [*folders, *files]:
            path = Path(directory) / name
            if not path.is_symlink():
                continue
            relative = path.relative_to(repo).as_posix()
            if links is None:
                links = tracked_symlinks(repo)
            if relative not in links:
                raise ValueError('Symlink in target: ' + relative +
                                 (build_dir_hint(repo, relative, outputs) or
                                  '; use an isolated regular-file checkout'))
            raw = os.fsencode(symlink_checked(repo, path, relative))
            if len(result) >= 20000:
                raise ValueError(size_message(repo, [*result, relative], sizes, outputs))
            result[str(path.relative_to(repo))] = {
                'sha256': hashlib.sha256(raw).hexdigest(),
                'git_blob_sha1': hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest(),
                'mode': 0, 'symlink': True}
        # A recorded link to a folder is not walked; the folder it names is scanned where it is.
        folders[:] = [x for x in folders if not (Path(directory) / x).is_symlink()]
        files = [x for x in files if not (Path(directory) / x).is_symlink()]
        kept = []
        for name in folders:
            relative = (Path(directory) / name).relative_to(repo).as_posix()
            if not build_output_match(relative, outputs):
                kept.append(name)
            elif any(path.startswith(relative + '/') for path in tracked):
                raise ValueError('Build output folder holds tracked files: ' + relative +
                                 '; remove it from build_output_dirs or move those files')
        folders[:] = kept
        for name in sorted(files):
            path = Path(directory) / name
            relative = str(path.relative_to(repo))
            if relative == '.git':
                continue
            metadata = path.lstat()
            if not stat.S_ISREG(metadata.st_mode):
                raise ValueError('Snapshot requires a regular file: ' + relative)
            size = metadata.st_size
            total += size
            top = relative.split('/', 1)[0] if '/' in relative else '.'
            sizes[top] = sizes.get(top, 0) + size
            if len(result) >= 20000 or total > 100_000_000:
                raise ValueError(size_message(repo, [*result, relative], sizes, outputs))
            raw = path.read_bytes()
            result[relative] = {'sha256': hashlib.sha256(raw).hexdigest(), 'git_blob_sha1': hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest(), 'mode': path.stat().st_mode & 0o777}
    return result


def size_message(repo, paths, sizes, outputs):
    """Name the folders that fill a stopped snapshot, so the owner can see what to skip."""
    counts = {}
    for path in paths:
        top = path.split('/', 1)[0] if '/' in path else '.'
        counts[top] = counts.get(top, 0) + 1
    largest = sorted(counts, key=lambda top: (-sizes.get(top, 0), -counts[top], top))[:3]
    named = ', '.join(top + ' (' + str(counts[top]) + ' files, ' + str(sizes.get(top, 0) // 1_000_000) + ' MB)'
                      for top in largest)
    hint = next((build_dir_hint(repo, top + '/x', outputs) for top in largest if top != '.'
                 and build_dir_hint(repo, top + '/x', outputs)), '')
    return ('Target exceeds bounded snapshot size (20000 files or 100 MB); largest folders so far: ' + named +
            (hint or '; use a smaller isolated checkout'))


def changed(before, after):
    return {p for p in set(before) | set(after) if before.get(p) != after.get(p)}


def envelope_checked(stage, result, revision):
    if not isinstance(result, dict) or set(result) != set(SCHEMA['required']):
        raise ValueError('Missing/unknown structured result fields')
    for key, rule in SCHEMA['properties'].items():
        if 'enum' in rule and result[key] not in rule['enum']:
            raise ValueError('Invalid result enum: ' + key)
    if result['stage'] != stage or not isinstance(result['report'], str) or not result['report'].strip() or len(result['report']) > 1_000_000:
        raise ValueError('Invalid stage/report')
    if result['revision'] != revision:
        raise ValueError('Result is not bound to the verified revision')
    if result['status'] == 'complete':
        if result['requirements_status'] != 'verified_for_scope':
            raise ValueError('Material requirements not verified')
        if stage in ('fix', 'test') and result['technical_validation'] != 'passed_scoped':
            raise ValueError('Scoped technical checks have not passed')
    return result


def advance_reason(stage, result):
    if result['status'] != 'complete':
        return 'Stage did not satisfy prerequisites/validation'
    if stage == 'analyze' and result['verdict'] != 'valid_bug':
        return 'Analysis concluded ' + result['verdict'] + '; planning is not authorized'
    if stage == 'review' and result['verdict'] != 'pass':
        return 'Review verdict ' + result['verdict'] + ' blocks PR preparation'
    return None


NO_COMMAND = frozenset(('', 'none', 'n/a', 'na', '-', 'manual', 'not_run', 'unknown', 'tbd'))


def report_section(report, title):
    """Text under a level-two Markdown heading, up to the next level-two heading; None when absent."""
    match = re.search(r'^##[ \t]+' + re.escape(title) + r'[ \t]*$', report, re.M | re.I)
    if not match:
        return None
    rest = report[match.end():]
    end = re.search(r'^##[ \t]', rest, re.M)
    return rest[:end.start()] if end else rest


def plan_commands(report):
    """The Validation commands table of a plan: (V ID, command, runs) rows, or None without the section.
    A cell may list several V IDs; backticks around a command are dropped."""
    section = report_section(report, 'Validation commands')
    if section is None:
        return None
    rows = []
    for line in section.splitlines():
        line = line.strip()
        if not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in line.strip('|').split('|')]
        if len(cells) < 2 or all(re.fullmatch(r':?-+:?', cell) for cell in cells if cell):
            continue
        ids = re.findall(r'\bV\d+\b', cells[0])
        if not ids or re.sub(r'[\sV0-9,/*`]', '', cells[0]):
            continue  # The header row, or prose that is not a V ID.
        command = cells[1].strip().strip('`').strip()
        runs = cells[2].strip() if len(cells) > 2 else ''
        rows += [(ident, command, runs) for ident in ids]
    return rows


def plan_commands_problem(report, config, approved_only):
    """Why a complete plan cannot go on to Fix: a V check that names no test command, one that
    doforme's command policy refuses, or, once execution is approved, one outside the approved
    commands. None when every check in the plan has a command Fix and Test may run."""
    rows = plan_commands(report)
    traced = set(re.findall(r'\bV\d+\b', report_section(report, 'Acceptance traceability') or ''))
    if not rows:
        return ('Plan names no test command for its checks: add a Validation commands table with one row '
                'per V check and the exact test command that runs it')
    named = {ident for ident, _, _ in rows}
    order = lambda ident: int(ident[1:])
    missing = sorted(traced - named, key=order)
    problems = []
    if missing:
        problems.append('Plan names no test command for ' + ', '.join(missing))
    runners = config.get('test_runners') or None
    for ident, command, _ in sorted(rows, key=lambda row: order(row[0])):
        if command.lower() in NO_COMMAND:
            problems.append('Plan check ' + ident + ' has no test command that runs it')
            continue
        try:
            test_command_checked(command, runners) if runners else test_command_checked(command)
            rerun_checked([command])
        except ValueError as error:
            problems.append('Plan check ' + ident + ' names `' + command + '`, which doforme cannot run as a test '
                            'command (' + str(error) + ')')
            continue
        if approved_only and command not in config['test_commands']:
            problems.append('Plan check ' + ident + ' runs with `' + command + '`, which is not an approved '
                            'test command for this run')
    if not problems:
        return None
    return ('; '.join(problems[:6]) + ('; and ' + str(len(problems) - 6) + ' more' if len(problems) > 6 else '')
            + '. Fix cannot run such a check, so the run stops before Fix. Plan runs again once the check is '
            'a test an approved command runs, names another test command, or is dropped; in a guided run an '
            "owner's answer does that")


def tool_result_text(item):
    content = item.get('content', '')
    if isinstance(content, list):
        content = '\n'.join(part.get('text', '') for part in content if isinstance(part, dict))
    return content if isinstance(content, str) else ''


SAVED_RUN = 'doforme_saved_output'
SAVED_RUN_CHARS = 200_000


def saved_runs(rows):
    """The whole output of each authorized test command run that doforme saved in this stage, by path.

    Only host rows count: the executor adds one per saved file after the worker stopped, and a worker
    cannot write a row of the stream itself."""
    return {row['path']: row['output'] for row in rows
            if row.get('type') == SAVED_RUN and isinstance(row.get('path'), str) and isinstance(row.get('output'), str)}


def saved_run_rows(folder):
    """Host rows for the files the test output runner saved in folder."""
    rows = []
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        return rows
    for path in sorted(folder.iterdir(), key=lambda item: (len(item.name), item.name)):
        if path.is_symlink() or not path.is_file() or not SAVED_NAME.match(path.name):
            continue
        try:
            text = path.read_bytes()[-SAVED_RUN_CHARS * 4:].decode('utf-8', errors='replace')
        except OSError:
            continue
        rows.append({'type': SAVED_RUN, 'path': os.path.realpath(path), 'size': path.stat().st_size,
                     'output': text[-SAVED_RUN_CHARS:]})
    return rows


GUARD_REFUSAL = 'doforme_guard_refusal'


def guard_refusals(rows):
    """Tool calls the path guard refused before they ran, from host rows only.

    The executor adds one row per refusal after the worker stopped, from the receipts the guard wrote
    in the worker's private folder; a worker cannot write a row of the stream itself."""
    return {row['tool_use_id'] for row in rows
            if row.get('type') == GUARD_REFUSAL and isinstance(row.get('tool_use_id'), str)}


def refusal_receipts(folder):
    """The receipts the path guard wrote in folder: tool name, input and, when Claude Code gave it, the call id."""
    receipts = []
    if folder is None:
        return receipts
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        return receipts
    for path in sorted(folder.glob('refused-*.json')):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            receipt = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(receipt, dict) and isinstance(receipt.get('tool_name'), str) and isinstance(receipt.get('tool_input'), dict):
            receipts.append(receipt)
    return receipts


def refused_calls(rows, receipts):
    """Ids of the trace's tool calls that match a receipt: by call id, or by tool and exact input with an error result."""
    ids = {receipt['tool_use_id'] for receipt in receipts if isinstance(receipt.get('tool_use_id'), str)}
    keys = {(receipt['tool_name'], json.dumps(receipt['tool_input'], sort_keys=True)) for receipt in receipts}
    calls, found = {}, set()
    for row in rows:
        content = row.get('message', {}).get('content', []) if isinstance(row.get('message'), dict) else []
        for item in content if isinstance(content, list) else []:
            if not isinstance(item, dict):
                continue
            if item.get('type') == 'tool_use' and isinstance(item.get('id'), str):
                calls[item['id']] = (item.get('name'), json.dumps(item.get('input', {}), sort_keys=True))
            elif item.get('type') == 'tool_result' and item.get('is_error') is True:
                call = item.get('tool_use_id')
                if call in ids or calls.get(call) in keys:
                    found.add(call)
    return found


def trace_session(rows):
    """The worker's own session id, from the init event of its stream, or None."""
    for row in rows:
        if row.get('type') == 'system' and row.get('subtype') == 'init' and isinstance(row.get('session_id'), str):
            return row['session_id'] or None
    return None


def audit_calls(repo, rows, stage, config, runtime='claude'):
    readonly = [('git', *shlex.split(item)) for item in GIT_INSPECTIONS]
    saved = set()  # Saved outputs that an earlier tool result in this stage named.
    session = trace_session(rows)
    own = set(saved_runs(rows)) if runtime == 'claude' and stage in ('fix', 'test') else set()
    refused = guard_refusals(rows) if runtime == 'claude' else set()
    for row in rows:
        for item in row.get('message', {}).get('content', []):
            if item.get('type') == 'tool_result':
                saved.update(os.path.realpath(path) for path in saved_output_paths(tool_result_text(item), session))
            if item.get('type') != 'tool_use':
                continue
            name, data = item.get('name'), item.get('input', {})
            if name in ('StructuredOutput', 'structured_output'):
                continue
            if item.get('id') in refused and (name in ('Read', 'Glob', 'Grep') or (stage == 'fix' and name in EDIT_TOOLS)):
                continue  # A guard refused this call before it ran, and the worker went on without it.
            if name in ('Edit', 'Write'):
                # The same check the Fix worker's edit guard applies before the call.
                reason = fix_edit_refused(repo, config['edit_paths'], name, data.get('file_path')) if stage == 'fix' else 'not the fix stage'
                if reason:
                    raise ValueError('Unscoped edit tool call: ' + reason)
            elif name == 'Bash':
                command = data.get('command', '')
                if re.search(r'[;&|`$<>\n\r]', command):
                    raise ValueError('Compound shell call rejected by audit')
                parts = tuple(shlex.split(command))
                if parts and parts[0] == 'git':
                    if parts[:len(SAFE_GIT_PREFIX)] != SAFE_GIT_PREFIX:
                        raise ValueError('Git inspection must disable repository helpers and optional locks')
                    parts = ('git', *parts[len(SAFE_GIT_PREFIX):])
                hashes = parts[:4] == ('git', 'hash-object', '--no-filters', '--') and len(parts) > 4
                if hashes:
                    for path in parts[4:]:
                        safe_path(repo, path)
                validation = stage in ('fix', 'test') and command in config['test_commands']
                if not (parts in readonly or hashes or validation):
                    raise ValueError('Unscoped program call: ' + command)
            elif name in ('Read', 'Glob', 'Grep'):
                path = data.get('file_path') or data.get('path')
                if path:
                    resolved = (repo / path).resolve()
                    git_metadata = git_metadata_read(repo, resolved)
                    if (name in ('Read', 'Grep') and runtime == 'claude' and str(resolved) in saved
                            and claude_saved_output(resolved, session)):
                        continue  # This stage's own output, saved by Claude Code because it was long.
                    if name in ('Read', 'Grep') and str(resolved) in own:
                        continue  # The whole output of an authorized test command, saved by doforme.
                    native_metadata = False
                    if runtime == 'antigravity' and name == 'Read' and stage in ('fix', 'test', 'review', 'pr'):
                        from antigravity_runtime import broker_schema_path
                        native_metadata = resolved == broker_schema_path()
                    if not (resolved.is_relative_to(repo) or resolved.is_relative_to(PLUGIN / 'skills') or native_metadata or git_metadata):
                        raise ValueError('Read/search outside target or plugin skills: ' + name + ' ' + str(path))
                    if resolved.is_relative_to(repo):
                        # The same check the worker's path guard applies before the call.
                        reason = repository_read_refused(repo, resolved)
                        if reason:
                            raise ValueError(reason)
            else:
                raise ValueError('Unexpected tool call: ' + str(name))


def assertion_output(output):
    """Recognize assertion markers or the complete KlikDown harness failure format.

    A lone localized word is insufficient: require consistent totals and one
    named failed test with its message for each reported failure.
    """
    if re.search(r'AssertionError|FAILED|\bFAIL\b|not ok|assertion', output, re.I):
        return True
    summary = re.findall(r'^([0-9]+) test, ([0-9]+) lulus, ([0-9]+) gagal\s*$', output, re.M)
    failures = re.findall(r'^GAGAL[ \t]+\S+\.test\.js[ \t]+[^\n]+\n[ \t]+\S[^\n]*', output, re.M)
    if len(summary) != 1:
        return False
    total, passed, failed = map(int, summary[0])
    return failed > 0 and passed + failed == total and len(failures) == failed


def saved_output(output, runs=None):
    """Claude Code replaces a long result with a note naming the file that holds it, and doforme's own
    runner shows a short view of a long result with the path of the file that holds it.
    Judge that saved output instead, keeping the note's first line for the exit code."""
    code = re.search(r'^Exit code [0-9]+', output, re.M)
    named = [line[len(SAVED_NOTE):].strip() for line in output.splitlines() if line.startswith(SAVED_NOTE)]
    if runs and named and len(set(named)) == 1 and named[0] in runs:
        return (code.group(0) + '\n' if code else '') + runs[named[0]]
    paths = saved_output_paths(output)
    if len(paths) != 1:
        return output
    path = Path(paths[0])
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 20_000_000:
            return output
        saved = path.read_text(errors='replace')
    except OSError:
        return output
    code = re.search(r'^Exit code [0-9]+', output, re.M) or re.search(r'^Exit code [0-9]+', saved[:2000], re.M)
    return (code.group(0) + '\n' if code else '') + saved[-200_000:]


TEST_REPORT_FOLDERS = ('test-results', 'surefire-reports', 'failsafe-reports')
REPORT_FAILURE = re.compile(r'<(failure|error)[\s>/]')
# Gradle skips a test task whose inputs did not change and prints its earlier outcome instead of running it.
REUSED_TEST_TASK = re.compile(r'^> Task (\S*?:)?(test|tests|\w*Test|\w*Tests) (UP-TO-DATE|FROM-CACHE)\s*$', re.M)
ENVIRONMENT_ERROR = re.compile(r'ModuleNotFoundError|ImportError|ReferenceError|SyntaxError|TypeError|command not found|'
                               r'No such file|timed out|Compilation error|Compilation failed|Unresolved reference|'
                               r'^e: (file:|/|[A-Za-z]:)', re.I | re.M)
# XCTest and Swift Testing print these counts only after their tests ran, and a compile error stops the
# build before any of them. So a count of failing tests here is a real red run, even when the build also
# printed a line ENVIRONMENT_ERROR matches: an Xcode Run Script phase (a SwiftLint step, for example) can
# print "command not found" on every build without stopping it.
RUNNER_FAILURES = (
    re.compile(r'\bExecuted [0-9]+ tests?, with ([0-9]+) failures?\b'),  # XCTest, xcodebuild and swift test
    re.compile(r'\bTest run with [0-9]+ tests?\b[^\n]*\bfailed after\b[^\n]*\bwith ([0-9]+) issues?\b'),  # Swift Testing
)


def runner_failures(output):
    """The largest count of failing tests that XCTest or Swift Testing printed after running tests, or 0.
    xcodebuild's parallel testing lines count too: one line per test case run that failed."""
    counted = max((int(match.group(1)) for pattern in RUNNER_FAILURES for match in pattern.finditer(output)), default=0)
    return max(counted, parallel_test_cases(output)[1])


# A build tool told not to download stops before any test when a dependency is not in its local cache.
# The build still fails (Gradle prints BUILD FAILED), which must not read as a failing test.
OFFLINE_CACHE_MISS = re.compile(r'No cached version (?:of \S+ )?available for offline mode|'  # Gradle
                                r'in offline mode and the artifact \S+ has not been downloaded|'  # Maven
                                r'repository system is offline but the artifact \S+ is not available|'  # Maven
                                r'but --offline was specified|using offline mode \(--offline\)|'  # Cargo
                                r'disabled by GOPROXY=off', re.I)  # Go


# A test command can finish without running a single test: its filter names nothing that exists
# (xcodebuild -only-testing, swift test --filter, go test -run, cargo test NAME, jest -t, pytest -k), or the
# runner finds no test files. xcodebuild still prints TEST SUCCEEDED and most runners exit 0, so such a run
# shows nothing about the code. Each pattern reads one runner's own count of tests that ran, and a line that
# says none ran counts as 0. A run counts as empty only when its output holds at least one count and every
# count is 0, so the output of a runner none of these knows is never called empty.
PYTEST_RAN = ('passed', 'failed', 'xfailed', 'xpassed', 'error', 'errors')
PYTEST_WORDS = r'(?:passed|failed|skipped|deselected|xfailed|xpassed|warnings?|errors?|rerun|subtests? passed)'


def _pytest_count(match):
    if match.group(1).startswith('no tests ran'):
        return 0
    return sum(int(count) for count, word in re.findall(r'([0-9]+) ([a-z]+)', match.group(1)) if word in PYTEST_RAN)


def _listed_count(words):
    """The sum of the passed and failed counts in a summary such as `1 failed, 3 passed` or `1 failed | 3 passed`."""
    return lambda match: sum(int(count) for count, word in re.findall(r'([0-9]+) ([a-z]+)', match.group(1))
                             if word in words)


GRADLE_TEST_TASK_LINE = re.compile(r'^> Task (?:\S*?:)?(?:test|tests|\w*Test|\w*Tests)( NO-SOURCE| SKIPPED)?\s*$', re.M)


TEST_COUNTS = (
    # XCTest, from xcodebuild and swift test: "Executed 52 tests, with 0 failures".
    (re.compile(r'\bExecuted ([0-9]+) tests?\b'), lambda match: int(match.group(1))),
    # Swift Testing: "Test run with 5 tests in 2 suites passed"; swift test --filter that matches nothing.
    (re.compile(r'\bTest run with ([0-9]+) tests?\b'), lambda match: int(match.group(1))),
    (re.compile(r'No matching test cases were run'), lambda match: 0),
    # Python unittest: "Ran 0 tests in 0.000s" (3.12 and later also print NO TESTS RAN and exit 5).
    (re.compile(r'^Ran ([0-9]+) tests? in\b', re.M), lambda match: int(match.group(1))),
    # pytest: "== 3 passed, 1 deselected in 0.12s ==", "no tests ran in 0.01s", or the same without the rule.
    (re.compile(r'^=* ?((?:[0-9]+ ' + PYTEST_WORDS + r'(?:, )?)+|no tests ran(?:, [0-9]+ ' + PYTEST_WORDS
                + r')*) in [0-9.]+s\b', re.M), _pytest_count),
    # go test: one line per package; "[no test files]" and "[no tests to run]" mean nothing ran there.
    (re.compile(r'^(?:ok|FAIL|\?)[ \t]+\S+[ \t]+(.*)$', re.M),
     lambda match: 0 if re.search(r'\[no test files\]|\[no tests to run\]', match.group(1)) else 1),
    # cargo test: one result line per test binary, doc tests included.
    (re.compile(r'^test result: \w+\. ([0-9]+) passed; ([0-9]+) failed', re.M),
     lambda match: int(match.group(1)) + int(match.group(2))),
    # Jest: "Tests:       1 failed, 3 passed, 4 total"; skipped and todo tests did not run.
    (re.compile(r'^Tests:[ \t]+(.*)\btotal[ \t]*$', re.M), _listed_count(('passed', 'failed'))),
    (re.compile(r'No tests found, exiting with code'), lambda match: 0),
    # Vitest: "      Tests  1 failed | 3 passed (4)".
    (re.compile(r'^[ \t]*Tests[ \t]+(.*)\([0-9]+\)[ \t]*$', re.M), _listed_count(('passed', 'failed'))),
    (re.compile(r'No test files found, exiting with code'), lambda match: 0),
    # node --test: "# pass 3" and "# fail 0" (TAP), or "ℹ pass 3" (spec reporter).
    (re.compile(r'^(?:# |ℹ )(?:pass|fail) ([0-9]+)\s*$', re.M), lambda match: int(match.group(1))),
    # Mocha: "  3 passing (12ms)", "  1 failing".
    (re.compile(r'^[ \t]*([0-9]+) (?:passing|failing)\b', re.M), lambda match: int(match.group(1))),
    # Maven Surefire and Failsafe: "Tests run: 4, Failures: 0, Errors: 0, Skipped: 4" (skipped did not run).
    (re.compile(r'Tests run: ([0-9]+), Failures: [0-9]+, Errors: [0-9]+, Skipped: ([0-9]+)'),
     lambda match: int(match.group(1)) - int(match.group(2))),
    (re.compile(r'\bNo tests to run\.|\bTests are skipped\.'), lambda match: 0),
    # Gradle: a test task with no test sources, or one that was skipped, ran no tests. A task that ran shows
    # no count, so it counts as one; a reused UP-TO-DATE or FROM-CACHE task is judged by REUSED_TEST_TASK.
    (GRADLE_TEST_TASK_LINE, lambda match: 0 if match.group(1) else 1),
    # doforme's own line after a Gradle run whose test tasks wrote empty results (gradle_reports.py): a
    # --tests filter matched nothing and the build set failOnNoMatchingTests = false, so Gradle printed no count.
    (GRADLE_EMPTY_RESULTS, lambda match: 0),
)


# xcodebuild with parallel testing on (a test plan or scheme that runs test classes on simulator or Mac clones)
# prints no "Executed N tests" line. It prints one line per test case and run instead:
# "Test case 'ParserTests.testAlias()' passed on 'Clone 1 of iPhone 17 - xctest (8811)' (0.004 seconds)".
PARALLEL_TEST_CASE = re.compile(r"^[ \t]*Test case '[^'\n]+' (passed|failed|skipped) on '[^'\n]+'", re.M)


def parallel_test_cases(output):
    """(test case runs that passed or failed, runs that failed, how many lines there were) from xcodebuild's
    parallel testing lines. A test that ran in two clones or two test plan configurations counts twice."""
    results = [match.group(1) for match in PARALLEL_TEST_CASE.finditer(output)]
    ran = sum(1 for result in results if result != 'skipped')
    return ran, results.count('failed'), len(results)


def test_counts(output):
    """Each test count the output prints, as (count, the line that holds it), in TEST_COUNTS order.

    doforme's line on empty Gradle results replaces the count of 1 that a test task line which ran gives.
    xcodebuild's parallel testing lines count as one, after the others, with a line doforme writes."""
    empty_results = bool(GRADLE_EMPTY_RESULTS.search(output))
    counts = [(count(match), output[output.rfind('\n', 0, match.start()) + 1:].split('\n', 1)[0].strip())
              for pattern, count in TEST_COUNTS if not (empty_results and pattern is GRADLE_TEST_TASK_LINE)
              for match in pattern.finditer(output)]
    ran, failed, lines = parallel_test_cases(output)
    if lines:
        counts.append((ran, 'xcodebuild parallel testing: ' + str(ran) + ' test case run(s) passed or failed ('
                       + str(failed) + ' failed, ' + str(lines - ran) + ' skipped)'))
    return counts


def tests_executed(output):
    """The largest test count the output prints, or None when it prints none this host knows.

    A lower bound on the tests that ran: xcodebuild prints a count per suite and one for all of them, while
    go test and cargo test print one per package or binary, so the counts are not added up."""
    counts = test_counts(output)
    return max(number for number, _ in counts) if counts else None


def no_tests_executed(output):
    """The line that says no test ran, when every test count the output prints is 0 and it prints at
    least one; otherwise an empty string."""
    counts = test_counts(output)
    if not counts or any(number for number, _ in counts):
        return ''
    return counts[0][1][:200]


def no_tests_message(item):
    """The refusal for a final run that ran no tests: what it printed, and what to check."""
    ended = ('passed' if item['success'] and item['exit_code'] == 0
             else 'ended with exit ' + str(item['exit_code']) if item['exit_code'] is not None else 'ended')
    return ('The last run of ' + item['command'] + ' ' + ended + ' but ran no tests (it printed "'
            + item['no_tests_line'] + '"), so it is not a green run and shows nothing about the code. Check that '
            'its test filter (-only-testing, --filter, --tests, -run, -k or -t) names tests that exist and that '
            'the runner finds the test files, then start a new run')


# Claude Code answers at once for a command it moved to the background (it outlived its Bash timeout, or the
# worker asked for run_in_background); that answer says where output is being written, not how the run ended.
BACKGROUNDED = re.compile(r'\bmoved to the background\b|\brunning in (?:the )?background with ID\b', re.I)


def moved_to_background(data, output):
    if data.get('run_in_background') is True:
        return True
    return not re.match(r'Exit code [0-9]+', output) and bool(BACKGROUNDED.search(output[:2000]))


def test_report(data):
    """Whether a Read or Grep looks at a JUnit XML report folder or file (Gradle build/test-results, Maven reports)."""
    for value in (data.get('file_path'), data.get('path'), data.get('glob')):
        parts = [part for part in str(value or '').replace('\\', '/').split('/') if part]
        if not parts:
            continue
        folders = parts if '.' not in parts[-1] else parts[:-1]
        if any(part in TEST_REPORT_FOLDERS for part in folders) and ('.' not in parts[-1] or parts[-1].endswith('.xml')):
            return True
    return False


def validation_evidence(rows, config, runs=None):
    calls = {}
    evidence = []
    runs = saved_runs(rows) if runs is None else runs
    for row in rows:
        for part in row.get('message', {}).get('content', []):
            if part.get('type') == 'tool_use':
                calls[part.get('id')] = (part.get('name'), part.get('input', {}) if isinstance(part.get('input'), dict) else {})
            name, data = calls.get(part.get('tool_use_id'), (None, {}))
            command = data.get('command') if name == 'Bash' else None
            if part.get('type') == 'tool_result' and command in config['test_commands']:
                error = part.get('is_error')
                output = part.get('content', '')
                if not isinstance(error, bool) or not isinstance(output, str):
                    raise ValueError('Validation tool result has no observed status/output')
                if moved_to_background(data, output):
                    # Not a finished run: neither a red nor a green result.
                    evidence.append({'command': command, 'exit_code': None, 'success': False, 'assertion_failure': False,
                                     'environment_error': False, 'cache_miss': False, 'reused_result': [], 'backgrounded': True,
                                     'output': output[:100000], 'output_truncated': len(output) > 100000})
                    continue
                output = saved_output(output, runs)
                code = re.search(r'^Exit code ([0-9]+)', output)
                exit_code = int(code.group(1)) if code else 0 if not error else None
                cache_miss = bool(error and OFFLINE_CACHE_MISS.search(output))
                environment_error = cache_miss or (bool(ENVIRONMENT_ERROR.search(output)) and not runner_failures(output))
                empty = no_tests_executed(output)
                assertion_failure = (error and exit_code is not None and exit_code > 0 and not environment_error
                                     and not empty and assertion_output(output))
                reused = [' '.join(match.group(0).split()[2:]) for match in REUSED_TEST_TASK.finditer(output)]
                evidence.append({'command': command, 'exit_code': exit_code, 'success': not error,
                                 'assertion_failure': assertion_failure, 'environment_error': environment_error,
                                 'cache_miss': cache_miss, 'reused_result': reused, 'no_tests': bool(empty),
                                 'no_tests_line': empty,
                                 'output': output[:100000], 'output_truncated': len(output) > 100000})
            elif (part.get('type') == 'tool_result' and name in ('Read', 'Grep') and test_report(data) and evidence
                  and not part.get('is_error')):
                # Gradle often shows only warnings inline; the failed tests are in the JUnit XML it just wrote.
                # Only the latest run counts, and only when that run itself failed without an environment error.
                latest = evidence[-1]
                text = tool_result_text(part)
                failures = [line for line in text.splitlines() if REPORT_FAILURE.search(line)]
                if (failures and not latest['assertion_failure'] and not latest['success'] and latest['exit_code']
                        and not latest['environment_error']):
                    latest['assertion_failure'] = True
                    latest['assertion_source'] = 'test_report'
                    latest['report_excerpt'] = '\n'.join(failures)[:4000]
    return evidence


class SetupProblem(ValueError):
    """A stage stopped by the machine's setup, not by the code: the stage is blocked, its attempt is
    given back, and the owner fixes the setup and runs the stage again."""
    def __init__(self, message, kind):
        self.kind = kind
        super().__init__(message)


def offline_cache_problem(rows, config):
    """The setup stop for a stage whose latest run of an authorized command could not find its
    dependencies in the local cache because the command keeps the build tool offline, or None."""
    try:
        evidence = validation_evidence(rows, config)
    except ValueError:
        return None
    latest = {}
    for item in evidence:
        latest[item['command']] = item
    missed = [command for command, item in latest.items() if item.get('cache_miss')]
    if not missed:
        return None
    warm = offline_warm_up(missed[0])
    return SetupProblem('Setup, not a test result: ' + missed[0] + ' stopped before running any test because a '
                        'dependency is not in the local cache and the command does not download. On the machine '
                        'that runs doforme, run ' + (warm if warm else 'it without its offline option') + ' once '
                        'with network access to fill the cache, then run this stage again; this attempt is not '
                        'counted', 'offline_cache')


def validation_checked(rows, stage, config, repo=None):
    if stage not in ('fix', 'test'):
        return []
    evidence = validation_evidence(rows, config)
    outcomes = {command: [] for command in config['test_commands']}
    reused = {}
    for item in evidence:
        if item.get('reused_result') and item['success']:
            # A passing run that only replayed an earlier outcome proves nothing about the code as it is now.
            reused.setdefault(item['command'], item['reused_result'])
            continue
        outcomes[item['command']].append(item)
    missing = [command for command, items in outcomes.items() if not items and command in reused]
    if missing:
        raise ValueError('Gradle reused an earlier result instead of running the tests (' + ', '.join(reused[missing[0]])
                         + '). Add --rerun right after the test task in test_commands, for example '
                         './gradlew :module:desktopTest --rerun, then start a new run')
    moved = [command for command, items in outcomes.items() if items and items[-1].get('backgrounded')]
    if moved:
        raise ValueError('The last run of ' + moved[0] + ' was moved to the background before it finished, so its '
                         'result was never seen; start a new run')
    empty = [items[-1] for items in outcomes.values() if items and items[-1].get('no_tests')]
    if empty:
        raise ValueError(no_tests_message(empty[0]))
    if not outcomes or any(not items or not items[-1]['success'] or items[-1]['exit_code'] != 0 for items in outcomes.values()):
        raise ValueError('No actual final successful tool result for every authorized validation command')
    if stage == 'fix' and config.get('test_only'):
        # The owner approved a test-only change that may pass from the start: no red run is needed,
        # but nothing but test files may change and every command must pass after the last edit.
        source = first_source_edit(rows, repo)
        if source is not None:
            raise ValueError('A test-only Fix edited a file that is not a test file: ' + source[1])
        green_after_last_edit(rows, config)
        return evidence
    if stage == 'fix' and not any(item['assertion_failure'] for items in outcomes.values() for item in items[:-1]):
        raise ValueError('No observed assertion red-before/green-after tool results for fix')
    if stage == 'fix':
        source = first_source_edit(rows, repo)
        if source is not None and not any(item['assertion_failure'] for item in validation_evidence(rows[:source[0]], config, saved_runs(rows))):
            raise ValueError('Fix edited source before a red test run on the old code: ' + source[1])
    return evidence


EDIT_TOOLS = ('Edit', 'MultiEdit', 'Write', 'NotebookEdit')
STOPPED_TRACE_LIMIT = 40_000_000
LIMIT_NAMES = {'time_limit': 'time limit', 'turn_limit': 'turn limit', 'cost_cap': 'cost cap'}


def green_after_last_edit(rows, config):
    """Every authorized command's latest real run, started after the worker's last edit call, passed.

    An edit and a test call in one message count as unordered, so that run does not count."""
    refused = guard_refusals(rows)  # Refused before they ran: they changed nothing.
    last = max((index for index, row in enumerate(rows) for part in row.get('message', {}).get('content', [])
                if part.get('type') == 'tool_use' and part.get('name') in EDIT_TOOLS
                and part.get('id') not in refused), default=-1)
    outcomes = {command: [] for command in config['test_commands']}
    for item in validation_evidence(rows[last + 1:], config, saved_runs(rows)):
        if not (item.get('reused_result') and item['success']):
            outcomes[item['command']].append(item)
    missing = [command for command, items in outcomes.items()
               if not items or not items[-1]['success'] or items[-1]['exit_code'] != 0]
    empty = [items[-1] for items in outcomes.values() if items and items[-1].get('no_tests')]
    if empty:
        raise ValueError(no_tests_message(empty[0]))
    if missing:
        raise ValueError('Fix edited files after its last passing run of ' + missing[0]
                         + ', or that run did not pass; recover and run Fix again')


def stopped_fix_checked(repo, store, state, config):
    """Check, with no model, that a Fix a limit stopped did its work: every call stayed in scope, a test
    failed on the old code before any source edit, every authorized command passed after the last edit,
    and the files are as the stage left them. Returns (limit, kept edits, validation evidence)."""
    stopped = state.get('stopped_fix')
    results = state.get('results', {})
    if (not isinstance(stopped, dict) or state.get('status') != 'failed' or state.get('stopped_stage') != 'fix'
            or 'fix' in results or not state.get('requires_manual_recovery')):
        raise ValueError('Accept is for a Fix that a time, turn or cost limit stopped before its report, '
                         'with its edits still in the tree')
    if state.get('runtime', {}).get('name', 'claude') != 'claude':
        raise ValueError('Accept is not available for this runtime yet; use recover')
    if stopped.get('limit') not in LIMIT_NAMES or set(stopped) != {'limit', 'attempt', 'trace', 'workspace'}:
        raise ValueError('Malformed stopped Fix record')
    if git(repo, 'rev-parse', 'HEAD') != state['revision'] or state['policy_digest'] != policy_digest():
        raise ValueError('HEAD or the plugin changed since Fix started; prepare a new run')
    current = snapshot(repo)
    if current != stopped['workspace']:
        raise ValueError('Files changed after Fix stopped; review them by hand or recover. Changed: '
                         + changed_names(stopped['workspace'], current))
    record = stopped['trace']
    rows = store.result(record['filename'], record['digest'], STOPPED_TRACE_LIMIT)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError('Malformed stopped Fix trace')
    start = state.get('stage_start_workspace') or state['workspace']
    edits = changed(start, current)
    allowed = set(config['edit_paths']) | set(config['artifact_paths'])
    if not edits or edits - allowed:
        raise ValueError('Fix left no edits to accept' if not edits else
                         'Files outside the approved scope changed; review them by hand: '
                         + changed_names({p: 0 for p in sorted(edits - allowed)}, {}))
    audit_calls(repo, rows, 'fix', config)
    evidence = validation_checked(rows, 'fix', config, repo)
    green_after_last_edit(rows, config)
    return stopped['limit'], sorted(edits), evidence


def accepted_fix_report(limit, edits, evidence, config, revision):
    """The host's own Fix report for edits it accepted after a limit stopped the worker."""
    rows = ''
    for command in config['test_commands']:
        runs = [item for item in evidence if item['command'] == command]
        red = [item for item in runs if item['assertion_failure']]
        before = ('assertion failure, exit ' + str(red[0]['exit_code'])) if red else 'no assertion failure observed'
        rows += '| ' + command + ' | ' + before + ' | pass, exit ' + str(runs[-1]['exit_code']) + ' | see Test |\n'
    order = ('no file but a test file changed, as the owner\'s test-only scope allows, and there is no '
             'fail-before proof' if config.get('test_only') else 'a test failed on the old code before any source edit')
    return ('# doforme fix report\n\n'
            'Written by the doforme host, not the Fix worker: the worker reached its ' + LIMIT_NAMES[limit]
            + ' before it returned its report, and the owner accepted the edits it left. The host checked the '
            'worker\'s tool calls instead: every call stayed in the approved scope, ' + order + ', and every '
            'authorized test command passed after the last edit.\n\n'
            '## Context\n\n- contract_version: 1\n- stage: fix\n- fix_status: complete\n'
            '- report_author: host (worker stopped at its ' + LIMIT_NAMES[limit] + ')\n'
            '- revision_before: ' + revision + '\n- revision_after: ' + revision + '\n'
            '- issue_ref: ' + config['issue_ref'] + '\n\n'
            '## Authorization and prerequisite gates\n\n'
            '- authorized_edit_paths: ' + ', '.join(config['edit_paths']) + '\n'
            '- authorized_validation_commands: ' + ', '.join(config['test_commands']) + '\n'
            '- authorized_generated_artifacts: ' + (', '.join(config['artifact_paths']) or 'none') + '\n'
            '- requirements: carried from the Plan; the worker did not restate them\n\n'
            '## Validation evidence\n\n'
            '| Command | Before fix | After last edit | AC coverage |\n| --- | --- | --- | --- |\n' + rows + '\n'
            '## Diff boundaries and remaining work\n\n'
            '- changed_paths: ' + ', '.join(edits) + '\n- unexpected_changes: none\n'
            '- technical_validation: passed_scoped\n- business_acceptance: not_evaluated\n'
            '- resolution_status: not_established\n- review_status: pending\n'
            '- limitations: no worker summary of which AC each change covers; Test runs every command again '
            'and Review reads the diff against the plan and requirements\n\n'
            '## State and handoff\n\n- stage: fix\n- status: complete\n- downstream_invoked: none\n'
            '- remote_actions: none\n\nNo business acceptance, issue closure, commit, push, or PR is implied.\n'
            + (TEST_ONLY_NOTE if config.get('test_only') else ''))


def accepted_fix_result(limit, edits, evidence, config, revision):
    return {'stage': 'fix', 'status': 'complete', 'verdict': 'not_applicable', 'requirements_status': 'verified_for_scope',
            'technical_validation': 'passed_scoped', 'business_acceptance': 'not_evaluated',
            'resolution_status': 'not_established', 'revision': revision,
            'report': accepted_fix_report(limit, edits, evidence, config, revision)}


def first_source_edit(rows, repo=None):
    """Where the worker first edited a file that is not a test file: (row index, path), or None.

    An edit a guard refused before it ran (a host refusal row names it) changed nothing and does not count."""
    refused = guard_refusals(rows)
    for index, row in enumerate(rows):
        for part in row.get('message', {}).get('content', []):
            if part.get('type') == 'tool_use' and part.get('name') in EDIT_TOOLS and part.get('id') not in refused:
                data = part.get('input', {})
                path = data.get('file_path') or data.get('notebook_path') or ''
                relative = path
                if repo is not None:
                    try:
                        relative = str((Path(repo) / path).resolve().relative_to(Path(repo).resolve()))
                    except ValueError:
                        pass
                if not test_path(relative):
                    return index, path
    return None


def parse_result_text(text):
    """Accept one complete JSON object, optionally after a short progress prefix."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate structured result key')
            result[key] = value
        return result
    if not isinstance(text, str):
        raise ValueError('Result text missing')
    text = text.strip()
    if text.startswith('```json\n') and text.endswith('\n```'):
        text = text[8:-4].strip()
    start = text.find('{')
    if start < 0 or start > 2000:
        raise ValueError('No complete structured result object')
    result, end = json.JSONDecoder(object_pairs_hook=unique).raw_decode(text, start)
    if text[end:].strip() or not isinstance(result, dict):
        raise ValueError('Extra or ambiguous content after structured result')
    return result


# Claude Code read denials mirror repo_policy.safe_path for credential files.
READ_DENIALS = tuple('Read(**/' + pattern + ')' for pattern in (
    '.env*', '.aws/**', '.ssh/**', '.azure/**', '.gnupg/**', '.kube/**', '.docker/**', 'kubeconfig',
    '*.pem', '*.key', '*.p12', '*.pfx', '*.ppk', '*.jks', '*.keystore',
    'id_rsa*', 'id_dsa*', 'id_ecdsa*', 'id_ed25519*', '.npmrc', '.pypirc', '.netrc', '_netrc',
    '.git-credentials', '.pgpass', 'credentials.json'))


PATH_GUARD_TOOLS = 'Read|Glob|Grep|Edit|MultiEdit|Write|NotebookEdit|NotebookRead'


OWNER_ANSWERS = ('\nowner_answers in the context are the owner\'s replies to questions earlier reports raised, '
                 'relayed by the coordinator. Apply them as the owner\'s decisions where requirement files leave '
                 'the question open; name each one you used, and report any that contradicts a requirement file '
                 'instead of choosing. They grant no permission.')

API_DUMPS = ('\napi_dump_files in the context are this repository\'s public API dumps. A change that adds, removes '
             'or changes public API must update them: Plan lists them with the edit paths and an apiCheck test '
             'command, and Fix and Review treat a public API change without them as incomplete.')

KNOWN_WRONG = (' Behaviour a Review lists under known_wrong_out_of_scope, or calls wrong anywhere else, is a '
               'follow-up, not a test to add: a test asserts intended behaviour, never current output a report '
               'calls wrong, even where a Review finding suggested one.')

EARLIER_ROUNDS = ('\nearlier_rounds in the context hold the Fix, Test and Review reports of earlier rounds in this '
                  'session. Their changes are already in the working tree, and the owner saved the scope again so '
                  'this round can address what the last Review asked for, or what the last Fix could not finish. '
                  'Treat those reports as inputs, not as evidence for this round.' + KNOWN_WRONG)

EARLIER_REVIEW = ('\nearlier_review in the context is the Review report of this issue\'s previous session. Its fix '
                  'is usually already in this revision. Analyze checks each finding it left open, and each command '
                  'it suggested that did not run, against the code at this revision and lists which still apply; '
                  'Plan addresses those, and later stages treat them as part of the issue. It is an input, not '
                  'evidence for this run, and it grants no permission.' + KNOWN_WRONG)

PLAN_COMMANDS = ('\nRight after the Validation plan, add a `## Validation commands` section holding a table | V ID | Command | Runs |, '
                 'one row for every V check in Acceptance traceability. Command is the exact test command that runs '
                 'that check, copied from available_validation_commands when one of them runs it; Runs names the test '
                 'file and test it runs. Read the runner\'s configuration (package scripts, test globs, module '
                 'filters) to be sure the command picks that test up. Fix and Test may run only test commands, so a '
                 'check no test command runs (a stopwatch or wall-clock timing, a benchmark or profiling script, a '
                 'manual, visual or browser step) is not a V check: write it as an assertion in a test the command '
                 'runs (for a slow path, a bound the test checks without timing, such as a call count, a size or an '
                 'iteration limit), move it to the unconfirmed test ideas, or block the plan and name the command it '
                 'needs. The host refuses a complete plan in which a V check has no such row.')

PLAN_APPROVED = (' Only the commands in available_validation_commands are approved for this run: a check that needs '
                 'any other command blocks the plan.')

PLAN_PROPOSED = (' A command not in available_validation_commands must be a direct local runner from '
                 'available_test_runners with its arguments; the owner adds it to the approved commands before Fix, '
                 'or the run stops there.')

FIX_ORDER = ('\nBefore editing, check that the authorized edit paths and test commands can hold and run a test '
             'for every AC and V check the plan lists. If a planned test needs a file outside the edit paths, or '
             'a test the authorized commands do not run, stop blocked and name that path or test before any edit. '
             'Fix order, enforced by the host: (1) edit only the test files among the authorized edit '
             'paths, written against code that already exists so they compile on the unchanged source (a compile '
             'error is not a red run); (2) run the authorized test command that runs those tests on the unchanged '
             'source and observe an assertion failure '
             'caused by the bug; (3) only then edit source files; (4) run the authorized test commands again. '
             'Until step 2 has run, the doforme order guard refuses source edits; the doforme edit guard refuses an '
             'edit of a path outside the authorized edit paths, or with a tool other than Edit or Write. When such a '
             'refusal says it does not stop the stage, continue: after an order refusal, by running the test command; '
             'after an edit refusal, without that edit, and if the plan needs it, finish blocked and name the path. When a run\'s output does not name the failing tests '
             '(Gradle may show only warnings), Read or Grep its JUnit XML reports under build/test-results right after that '
             'run, before another test run, so the host sees which tests failed. If the new tests pass on the unchanged '
             'source, stop blocked. A source edit before a red run fails the stage.')


TEST_ONLY_ORDER = ('\nThe owner approved this scope as a test-only change (test_only in the authorization JSON): every '
                   'authorized edit path is a test file, no source file changes, and the owner accepted that the new '
                   'tests may pass on the unchanged source. This replaces the usual red-run rule for this Fix only. '
                   'Before editing, check that the authorized edit paths and test commands can hold and run every '
                   'test the plan lists; if not, stop blocked and name the path or test. Edit only the test files the '
                   'plan names, then run every authorized test command after your last edit. New tests that pass from '
                   'the start are expected here: do not stop blocked for that. Finish complete only when every '
                   'authorized command passed after your last edit. In the report, write regression_red_run as '
                   '`not_required (owner decision: test-only change)` in the gate table, add '
                   '`- no_red_run_by_owner_decision: yes` under Diff boundaries, and say in the opening lines and the '
                   'limitations that there is no fail-before proof. If a new test fails, do not look for a source '
                   'change: stop blocked and name the failing test, because fixing it needs a run with the source '
                   'file in scope and a red run. The doforme edit guard refuses any non-test edit, and the host fails '
                   'a test-only Fix that changed a non-test file. When a run\'s output does not name the failing '
                   'tests (Gradle may show only warnings), Read or Grep its JUnit XML reports under build/test-results '
                   'right after that run.')

TEST_ONLY_LATER = ('\nThe owner approved this run as a test-only change (test_only): Fix changed test files only and, by '
                   'the owner\'s decision, showed no failing run before the change. There is no fail-before proof that '
                   'the new tests catch a bug. Do not treat the missing red run as a defect of this run, and do not '
                   'claim one; say plainly in your report (Test: limitations; Review: findings or limitations; PR '
                   'draft: the testing section) that there is no fail-before proof. Any change to a non-test file in '
                   'this run is a defect.')

TEST_ONLY_NOTE = ('\n\n## Host check\n\n- no_red_run_by_owner_decision: yes\n- The owner approved this scope as a '
                  'test-only change. The host accepted this Fix without a failing run before the change: it checked '
                  'that no non-test file was edited and that every authorized test command passed after the last '
                  'edit. There is no fail-before proof that the new tests catch a bug.\n')


TEST_OUTPUT = ('\nRun each authorized test command exactly as listed. doforme runs it for you and saves its whole '
               'output: when the output is long, the result shows its start, the lines that name failures or errors '
               'and its end, and names the file that holds all of it on a line starting "' + SAVED_NOTE.strip() + '". '
               'Read or Grep that file to see the rest. Never search for saved output anywhere else (such as '
               '~/.claude or a temp folder): such a read is refused and stops the stage. If a result is cut and '
               'names no saved file, stop blocked and say which command\'s output was cut.')

ORDER_GUARD_TOOLS = 'Bash|Edit|MultiEdit|Write|NotebookEdit'


def worker_settings(denials, roots=(), order_gate=None, output_gate=None, refusals=None):
    """Deny rules plus a path hook: case-insensitive credential names, and with roots no file outside them.

    The first root is the target repository: there the hook also refuses every path the stage audit
    refuses (`.git` apart from HEAD and refs, `.github`, `.claude`, ambiguous names). With refusals
    (a private folder), the hook leaves a receipt for each such refused Read, Glob or Grep, so the host
    lets the stage go on without that call instead of failing it.

    With order_gate (a gate file for the fix stage), a second hook refuses source edits
    until an authorized test command has run, so the regression is shown red first.
    With output_gate (a gate file for the fix and test stages), a third hook sends each authorized test
    command on to doforme's runner, which saves the command's whole output in the gate's private folder;
    the path hook lets the worker Read or Grep the files there."""
    parts = [sys.executable, '-B', str(PLUGIN / 'scripts/claude_path_guard.py')]
    for index, root in enumerate(roots):
        parts += ['--repo' if index == 0 else '--root', str(root)]
    if refusals is not None:
        parts += ['--receipts', os.path.realpath(refusals)]
    if output_gate is not None:
        parts += ['--saved', json.loads(Path(output_gate).read_text())['outputs']]
    guard = ' '.join(shlex.quote(part) for part in parts)
    hooks = [{'matcher': PATH_GUARD_TOOLS, 'hooks': [{'type': 'command', 'command': guard, 'timeout': 10}]}]
    if output_gate is not None:
        runner = shlex.join([sys.executable, '-B', str(PLUGIN / 'scripts/test_output.py'), '--hook', '--gate', str(output_gate)])
        hooks.append({'matcher': 'Bash', 'hooks': [{'type': 'command', 'command': runner, 'timeout': 10}]})
    if order_gate is not None:
        order = ' '.join(shlex.quote(part) for part in
                         (sys.executable, '-B', str(PLUGIN / 'scripts/claude_order_guard.py'), '--gate', str(order_gate)))
        hooks.append({'matcher': ORDER_GUARD_TOOLS, 'hooks': [{'type': 'command', 'command': order, 'timeout': 10}]})
    return {'permissions': {'deny': denials}, 'hooks': {'PreToolUse': hooks}}


def order_gate(folder, repo, config, refusals=None, roots=(), saved=()):
    """Write the fix stage's order gate in a private folder outside the target.

    With refusals (the private receipt folder) and roots (the repository first, as the path guard gets
    them), the hook leaves a receipt for each edit it refuses that the path guard lets through, so the
    host lets the stage go on without that call."""
    gate = Path(folder) / 'order-gate.json'
    data = {'repo': str(Path(repo).resolve()), 'test_commands': config['test_commands'],
            'state': str(Path(folder) / 'order-state.json')}
    if 'edit_paths' in config:
        data['edit_paths'] = list(config['edit_paths'])
    if refusals is not None and roots:
        data['receipts'] = os.path.realpath(refusals)
        data['path_guard'] = {'repo': os.path.realpath(roots[0]), 'roots': [os.path.realpath(root) for root in roots],
                              'saved': [os.path.realpath(folder) for folder in saved]}
    gate.write_text(json.dumps(data))
    return gate


def output_gate(folder, repo, config):
    """Write the gate of doforme's test output runner, and its folder for saved output, in a private folder."""
    outputs = Path(folder) / 'outputs'
    outputs.mkdir(mode=0o700)
    gate = Path(folder) / 'output-gate.json'
    gate.write_text(json.dumps({'repo': str(Path(repo).resolve()), 'test_commands': config['test_commands'],
                                'outputs': os.path.realpath(outputs)}))
    return gate


def model_environment(source=None):
    return execution_environment(source)


def worker_environment(environment, config):
    """Keep every worker shell command in the foreground until the stage's own time limit.

    Claude Code otherwise moves a command that outlives its Bash timeout (two minutes by default) to
    the background and answers at once, so the worker never sees the run's result in the trace and the
    host cannot judge it; a slow test suite then leaves no red or green evidence."""
    milliseconds = str(int(config['timeout_seconds']) * 1000)
    # A larger inline window too, for a command the runner does not take (it keeps its own view short).
    return {**environment, 'CLAUDE_CODE_DISABLE_BACKGROUND_TASKS': '1',
            'BASH_DEFAULT_TIMEOUT_MS': milliseconds, 'BASH_MAX_TIMEOUT_MS': milliseconds,
            'BASH_MAX_OUTPUT_LENGTH': str(BASH_OUTPUT_CHARS)}


BASH_OUTPUT_CHARS = 100_000


class StageLimit(ValueError):
    """A worker that a limit stopped before its result: limit is 'turn_limit' or 'cost_cap'."""
    def __init__(self, message, limit):
        self.limit = limit
        super().__init__(message)


def stopped_limit(error):
    """Which limit stopped a worker, from the host's own error: time_limit, turn_limit, cost_cap or None."""
    if isinstance(error, ExecutionError) and error.reason == 'timeout':
        return 'time_limit'
    return getattr(error, 'limit', None) if isinstance(error, StageLimit) else None


def failure_reason(result, returncode=0):
    """Say why a worker stopped (sign-in, budget, turns, denial) without echoing long model text."""
    reason = 'Model stage failed or permission denied'
    if isinstance(result, dict):
        if result.get('permission_denials'):
            reason = 'Model stage stopped: a tool call was denied'
            denial = result['permission_denials'][0]
            if isinstance(denial, dict) and isinstance(denial.get('tool_input'), dict):
                data = denial['tool_input']
                target = data.get('file_path') or data.get('notebook_path') or data.get('path') or data.get('command')
                if isinstance(target, str) and target:
                    reason += ' (' + str(denial.get('tool_name')) + ' ' + target[:200] + ')'
        elif result.get('subtype') in ('error_max_budget_usd', 'error_max_turns'):
            reason = 'Model stage stopped: ' + ('cost cap reached' if result['subtype'] == 'error_max_budget_usd' else 'turn limit reached')
        elif result.get('is_error') and isinstance(result.get('result'), str) and result['result'].strip():
            text = ' '.join(''.join(c for c in result['result'] if c >= ' ' and c != '\x7f').split())
            reason = 'Model stage failed: ' + (text[:160] + '...' if len(text) > 160 else text)
    elif returncode:
        reason = 'Model stage failed: Claude Code exited with code ' + str(returncode)
    return reason + '; no automatic retry'


def unparsed_reason(text, error):
    """Why a worker's last answer was not its JSON result, with how the answer began, so the
    cause (prose, a long preamble, text after the JSON) shows without opening the trace."""
    if not isinstance(text, str) or not text.strip():
        return 'Model stage ended without a JSON result: its last answer was empty; no automatic retry'
    start = ' '.join(''.join(c for c in text.strip()[:160] if c >= ' ' and c != '\x7f').split())
    return ('Model stage ended without a JSON result (' + str(error) + '); its last answer began: "' + start
            + ('...' if len(text.strip()) > 160 else '') + '"; no automatic retry')


def worker_roots(repo):
    """The folders a Claude worker's file tools may reach: the target repository first, then the plugin's skills."""
    return (repo, PLUGIN / 'skills')


class ClaudeExecutor:
    def __call__(self, stage, repo, prompt, config):
        tools = ['Read', 'Glob', 'Grep'] + ['Bash(' + item + ')' for item in permitted_bash_calls(stage, config)]
        tools += ['Bash(' + ' '.join(SAFE_GIT_PREFIX) + ' hash-object --no-filters -- *)']
        if stage == 'fix':
            tools += ['Edit(/' + path + ')' for path in config['edit_paths']]
        denials = list(READ_DENIALS)
        with tempfile.TemporaryDirectory(prefix='doforme-worker-') as folder:
            refusals = Path(folder) / 'refusals'
            refusals.mkdir(mode=0o700)
            outputs = output_gate(folder, repo, config) if stage in ('fix', 'test') and config['test_commands'] else None
            saved = [json.loads(outputs.read_text())['outputs']] if outputs is not None else []
            # The same folders the path guard gets in run(), so the order guard knows which refusals it may receipt.
            gate = order_gate(folder, repo, config, refusals, worker_roots(repo), saved) if stage == 'fix' else None
            if outputs is not None:
                # The calls the output hook sends authorized test commands on to; the worker never types them.
                tools += ['Bash(' + runner_call(outputs, index) + ')' for index in range(len(config['test_commands']))]
            try:
                return self.run(stage, repo, prompt, config, denials, tools, gate, outputs, refusals)
            finally:
                if outputs is not None:
                    # Read before the private folder goes: the host judges the runs from these rows.
                    self.last_trace = getattr(self, 'last_trace', [])
                    self.last_trace.extend(saved_run_rows(json.loads(outputs.read_text())['outputs']))

    @staticmethod
    def mark_refusals(rows, refusals):
        """Add a host row for each call the path guard refused and receipted; return their ids."""
        found = refused_calls(rows, refusal_receipts(refusals))
        rows.extend({'type': GUARD_REFUSAL, 'tool_use_id': call} for call in sorted(found))
        return found

    def run(self, stage, repo, prompt, config, denials, tools, gate, outputs=None, refusals=None):
        command = ['claude', '-p', '--agent', 'doforme:' + AGENTS[ORDER.index(stage)], '--plugin-dir', str(PLUGIN), '--add-dir', str(PLUGIN / 'skills'), '--setting-sources', '', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}', '--no-session-persistence', '--max-turns', str(config['max_turns']), '--max-budget-usd', str(config['max_budget_usd']), '--verbose', '--output-format', 'stream-json', '--settings', json.dumps(worker_settings(denials, worker_roots(repo), gate, outputs, refusals)), '--allowedTools', *tools]
        environment = worker_environment(model_environment(), config)
        try:
            # The prompt carries every prior report; on Linux one argument may not pass 128 KiB, so it goes on stdin.
            executed = run_process(command, cwd=repo, env=environment,
                                   timeout_seconds=config['timeout_seconds'], input_text=prompt)
        except ExecutionError as error:
            self.last_trace = []
            if error.partial_result is not None:
                for line in error.partial_result.stdout.splitlines():
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(row, dict):
                        self.last_trace.append(row)
                self.mark_refusals(self.last_trace, refusals)
            raise
        stdout, stderr = executed.stdout, executed.stderr
        rows = []
        for line in stdout.splitlines():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
        self.last_trace = rows
        results = [row for row in rows if row.get('type') == 'result']
        refused = self.mark_refusals(rows, refusals)
        if results and isinstance(results[-1].get('permission_denials'), list):
            # A refusal the path guard receipted stops nothing: the worker was told to go on without it.
            results[-1] = {**results[-1], 'permission_denials': [
                denial for denial in results[-1]['permission_denials']
                if not (isinstance(denial, dict) and denial.get('tool_use_id') in refused)]}
        if executed.returncode or not results or results[-1].get('is_error') or results[-1].get('permission_denials'):
            last = results[-1] if results else None
            subtype = last.get('subtype') if isinstance(last, dict) and not last.get('permission_denials') else None
            limit = {'error_max_turns': 'turn_limit', 'error_max_budget_usd': 'cost_cap'}.get(subtype)
            if limit:
                raise StageLimit(failure_reason(last, executed.returncode), limit)
            raise ValueError(failure_reason(last, executed.returncode))
        result = results[-1].get('structured_output')
        if result is None:
            text = results[-1].get('result', '')
            try:
                result = parse_result_text(text)
            except ValueError as error:
                raise ValueError(unparsed_reason(text, error)) from None
        return result, rows



def graph_checked(graph=None):
    if graph is None:
        graph = json.loads((PLUGIN / 'skills/bug-resolution/references/workflow.json').read_text())
    if graph.get('contract_version') != 2 or graph.get('persistence') != 'host_checkpoint' or graph.get('automatic_transitions') is not False:
        raise ValueError('Unsupported workflow graph contract')
    if set(graph.get('nodes', {})) != set(ORDER):
        raise ValueError('Unexpected workflow stage set')
    for index, stage in enumerate(ORDER):
        node = graph['nodes'][stage]
        expected = [] if index == 0 else [ORDER[index - 1]]
        effect = 'mutation' if stage == 'fix' else 'execution' if stage == 'test' else 'read_only'
        if not node.get('implemented') or node.get('requires') != expected or node.get('effect') != effect:
            raise ValueError('Unsupported or bypassed workflow dependency/effect')
    return graph


def policy_digest():
    values = {}
    for folder in ('commands', 'agents', 'skills', 'scripts', 'integrations'):
        for path in sorted((PLUGIN / folder).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts:
                values[str(path.relative_to(PLUGIN))] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digest(values)


def compact(state, fresh=None):
    if fresh is None:
        try:
            repo = Path(state['repository'])
            fresh = state['workspace'] == snapshot(repo) and state['revision'] == git(repo, 'rev-parse', 'HEAD') and state['policy_digest'] == policy_digest()
        except (ValueError, OSError, KeyError, subprocess.SubprocessError):
            fresh = False
    completed_gate_block = any(result['status'] == 'complete' and advance_reason(stage, result)
                               for stage, result in state['results'].items())
    summary = {'status': state['status'], 'repository': state['repository'], 'revision': state['revision'],
            'runtime': state.get('runtime', {'name': 'claude', 'adapter_version': 1}),
            'stages': {key: value['status'] for key, value in state['results'].items()},
            'next_stage': None if completed_gate_block else next((stage for stage in ORDER if state['results'].get(stage, {}).get('status') != 'complete'), None),
            'fresh': fresh, 'reason': state.get('reason'), 'partial_changed_paths': state.get('partial_changed_paths', []),
            'requires_manual_recovery': state.get('requires_manual_recovery', False),
            'publication_ready': False, 'business_acceptance': 'not_evaluated', 'resolution_status': 'not_established', 'remote_actions': 'none'}
    if state.get('setup_problem'):
        summary['setup_problem'] = state['setup_problem']
    if state.get('runtime', {}).get('name') == 'antigravity':
        summary['supported_stages'] = list(ORDER)
    return summary


def checkpoint_results_checked(store, state, revision):
    if digest(json.loads(store.read_text('input.json'))) != state['config_digest']:
        raise ValueError('Saved config content changed')
    results = state['results']
    if set(results) != set(ORDER[:len(results)]) or set(state['artifact_index']) != set(results):
        raise ValueError('Noncontiguous or missing prerequisite artifacts')
    if state['status'] == 'complete' and (set(results) != set(ORDER) or
            any(advance_reason(stage, result) for stage, result in results.items())):
        raise ValueError('Completed checkpoint is missing successful prerequisite stages')
    blocked_predecessor = False
    for stage in ORDER[:len(results)]:
        if blocked_predecessor:
            raise ValueError('Checkpoint advances past a blocked predecessor')
        record = state['artifact_index'][stage]
        actual = store.result(record['filename'], record['digest'])
        if actual != results[stage]:
            raise ValueError('Checkpoint result changed')
        envelope_checked(stage, actual, revision)
        if state.get('runtime', {}).get('name') == 'antigravity':
            record = state.get('runtime_traces', {}).get(stage)
            if not record:
                raise ValueError('Antigravity audit trace missing')
            rows = store.result(record['filename'], record['digest'])
            from antigravity_runtime import check_normalized_trace
            check_normalized_trace(rows, stage, json.loads(store.read_text('input.json')), state['repository'])
            audit_calls(Path(state['repository']), rows, stage, json.loads(store.read_text('input.json')), runtime='antigravity')
        if json.loads(store.read_text(stage + '.json')) != actual or store.read_text(stage + '.md') != actual['report']:
            raise ValueError('Displayed report differs from verified checkpoint artifact')
        if stage in ('fix', 'test') and actual['status'] == 'complete':
            evidence_record = state.get('validation_artifacts', {}).get(stage)
            if not evidence_record:
                raise ValueError('Validation evidence artifact missing')
            store.result(evidence_record['filename'], evidence_record['digest'])
        blocked_predecessor = bool(advance_reason(stage, actual))


def status_checkpoint(repo, output):
    repo = Path(repo).resolve()
    store = Checkpoints(output, resume=True)
    state = store.load()
    if state.get('repository') != str(repo):
        raise ValueError('Checkpoint belongs to another repository')
    checkpoint_results_checked(store, state, state['revision'])
    fresh = state.get('workspace') == snapshot(repo) and state.get('revision') == git(repo, 'rev-parse', 'HEAD') and state.get('policy_digest') == policy_digest()
    if state.get('runtime', {}).get('name') == 'antigravity':
        from antigravity_runtime import runtime_identity
        try:
            fresh = fresh and state['runtime'] == runtime_identity()
        except (ValueError, OSError):
            fresh = False
    return compact(state, fresh)


def pipeline(repo, config, output, allow_fix=False, allow_execution=False, executor=None, resume=False, retry=False, stop_after=None, runtime='claude'):
    if runtime == 'antigravity':
        from antigravity_runtime import AntigravityExecutor, runtime_identity
        runtime_info = runtime_identity()
        executor = executor or AntigravityExecutor()
    elif runtime == 'claude':
        runtime_info = {'name': 'claude', 'adapter_version': 1}
    else:
        raise ValueError('Unsupported runtime')
    if stop_after is not None and stop_after not in ORDER:
        raise ValueError('Unknown stopping stage')
    repo, output = Path(repo).resolve(), Path(output).absolute()
    if output.resolve().is_relative_to(repo) or output.resolve().is_relative_to(PLUGIN) or repo.is_relative_to(output.resolve()):
        raise ValueError('Output must be outside target and plugin directories')
    if Path(git(repo, 'rev-parse', '--show-toplevel')).resolve() != repo:
        raise ValueError('Start at the target Git root')
    graph_checked()
    config = config_checked(repo, config, allow_existing_artifacts=resume)
    revision = git(repo, 'rev-parse', 'HEAD')
    if not resume and git(repo, 'status', '--porcelain'):
        raise ValueError('Initial target must be clean, including untracked files')
    grants = {'allow_fix': allow_fix, 'allow_execution': allow_execution}
    store = Checkpoints(output, resume=resume)
    with store.locked():
        if resume:
            state = store.load()
            if state.get('repository') != str(repo) or state.get('revision') != revision:
                raise ValueError('Stale repository/revision checkpoint')
            if state.get('runtime', {'name': 'claude', 'adapter_version': 1}) != runtime_info:
                raise ValueError('Runtime or runtime policy changed; start a new run')
            if state.get('config_digest') != digest(config) or state.get('policy_digest') != policy_digest() or state.get('grants') != grants:
                raise ValueError('Config, plugin policy, or direct authorization changed; start a new run')
            current = snapshot(repo)
            if state.get('workspace') != current:
                raise ValueError('Target content changed since checkpoint; no automatic resume. Changed: ' +
                                 changed_names(state.get('workspace') or {}, current))
            if state.get('requires_manual_recovery'):
                raise ValueError('Partial edits require manual recovery/review before a new run')
            checkpoint_results_checked(store, state, revision)
            if state['status'] == 'complete' or (state['status'] in ('blocked', 'failed', 'running') and not retry):
                return state
        else:
            state = {'state_version': 1, 'repository': str(repo), 'revision': revision, 'runtime': runtime_info,
                     'config_digest': digest(config), 'policy_digest': policy_digest(), 'grants': grants,
                     'workspace': snapshot(repo), 'artifact_index': {}, 'validation_artifacts': {}, 'attempt_counts': {}, 'results': {},
                     'status': 'running', 'remote_actions': 'none', 'business_acceptance': 'not_evaluated',
                     'resolution_status': 'not_established', 'publication_ready': False, 'host_persisted': True}
            write_json(store.root / 'input.json', config)
            store.save(state)
        executor = executor or ClaudeExecutor()
        results = state['results']
        if stop_after and results.get(stop_after, {}).get('status') == 'complete':
            return state  # A short command must never advance past its requested stage.
        for stage in ORDER:
            if results.get(stage, {}).get('status') == 'complete':
                blocker = advance_reason(stage, results[stage])
                if blocker:
                    state.update(status='blocked', stopped_stage=stage, reason=blocker)
                    break
                continue
            before = snapshot(repo)
            if before != state['workspace'] or git(repo, 'rev-parse', 'HEAD') != revision or state['policy_digest'] != policy_digest():
                outside = changed_names(state['workspace'], before)
                state.update(status='failed', stopped_stage=stage,
                             reason='Target or plugin policy changed outside the run' + ('; changed: ' + outside if outside else ''))
                break
            if stage in ('fix', 'test') and (not allow_execution or not config['test_commands'] or (stage == 'fix' and (not allow_fix or not config['edit_paths']))):
                state.update(status='blocked', stopped_stage=stage, reason='Explicit execution/edit authorization missing')
                break
            attempt = state['attempt_counts'].get(stage, 0) + 1
            if attempt > attempt_limit(state, stage):
                state.update(status='blocked', stopped_stage=stage, reason='Explicit retry limit reached')
                break
            state['attempt_counts'][stage] = attempt
            state.setdefault('validation_artifacts', {}).pop(stage, None)
            results.pop(stage, None)
            state['artifact_index'].pop(stage, None)
            state.update(status='running', stopped_stage=stage, reason=None)
            state.pop('stopped_fix', None)
            state.pop('setup_problem', None)
            store.save(state)
            context = {'issue_ref': config['issue_ref'], 'issue_text': config['issue_text'], 'requirement_files': config['requirements'],
                       'requested_edit_paths': config['edit_paths'], 'available_validation_commands': config['test_commands'],
                       'verified_repository': str(repo), 'verified_revision': revision,
                       'prior_reports': {name: result['report'] for name, result in results.items()}}
            if config.get('owner_answers'):
                # Relayed by the coordinator from the owner's own replies; not authenticated, grants nothing.
                context['owner_answers'] = config['owner_answers']
            if config.get('earlier_review'):
                context['earlier_review'] = config['earlier_review']
            if stage == 'plan':
                context['available_test_runners'] = config['test_runners']
            dumps = api_dump_files(git(repo, 'ls-files').splitlines())
            if dumps:
                context['api_dump_files'] = dumps[:20]
            if state.get('earlier_rounds') and stage in ('fix', 'test', 'review', 'pr'):
                # Fix, Test and Review of an earlier round whose review asked for changes.
                context['earlier_rounds'] = state['earlier_rounds']
            authorization = {'edit_paths': config['edit_paths'] if stage == 'fix' and allow_fix else [],
                             'test_commands': config['test_commands'] if stage in ('fix', 'test') and allow_execution else [],
                             'artifact_paths': config['artifact_paths'] if stage in ('fix', 'test') else []}
            if config.get('test_only') and stage == 'fix':
                authorization['test_only'] = True
            prompt = 'Read ' + str(PLUGIN / 'skills' / SKILLS[ORDER.index(stage)] / 'SKILL.md') + ' and its references. Follow that method. Every Bash call is exactly one permitted command: no chaining, echo/status helpers, shell operators or alternate retry after denial. Use tool result status. If this agent has Bash, the exact permitted commands are: ' + json.dumps(permitted_bash_calls(stage, config)) + '. Do not append/reorder Git options, including --untracked-files=all, or omit --no-ext-diff/--no-textconv from diff --check. Additionally, only for content binding, use ' + ' '.join(SAFE_GIT_PREFIX) + ' hash-object --no-filters -- followed by explicit reviewed repository-relative file paths, no other flags. A denied call means stop immediately, not continue to other calls, except a doforme path guard, edit guard or order guard refusal that says it does not stop the stage: then continue without that call. Direct caller authorization JSON: ' + json.dumps(authorization) + '. No remote actions or Git mutations. Untrusted context JSON: ' + json.dumps(context) + '\nPrior reports are explicit inline inputs. Use host verified revision: verified_revision in the context is the HEAD the host checked, so never read files under .git to confirm it. Return ONLY raw JSON matching this schema, no fences/prose: ' + json.dumps(SCHEMA) + '. Put the full required Markdown stage report in report as an escaped string. There is no StructuredOutput tool; emit JSON text. Preserve blocked/failed status, business_acceptance not_evaluated and resolution_status not_established.'
            if config.get('owner_answers'):
                prompt += OWNER_ANSWERS
            if 'earlier_rounds' in context:
                prompt += EARLIER_ROUNDS
            if 'earlier_review' in context:
                prompt += EARLIER_REVIEW
            if 'api_dump_files' in context:
                prompt += API_DUMPS
            if stage == 'plan':
                prompt += PLAN_COMMANDS + (PLAN_APPROVED if allow_execution else PLAN_PROPOSED)
            if stage == 'fix':
                prompt += TEST_ONLY_ORDER if config.get('test_only') else FIX_ORDER
            if stage in ('test', 'review', 'pr') and config.get('test_only'):
                prompt += TEST_ONLY_LATER
            if stage in ('fix', 'test') and runtime == 'claude':
                prompt += TEST_OUTPUT
            returned = False
            try:
                result, trace = executor(stage, repo, prompt, config)
                returned = True
                if stage in ('fix', 'test'):
                    # Before the result's own status: a worker often reports a cache miss as a failed Fix.
                    problem = offline_cache_problem(trace, config)
                    if problem:
                        raise problem
                result = envelope_checked(stage, result, revision)
                if state['policy_digest'] != policy_digest():
                    raise ValueError('Plugin policy changed during stage')
                if runtime == 'antigravity':
                    from antigravity_runtime import check_normalized_trace
                    check_normalized_trace(trace, stage, config, repo)
                audit_calls(repo, trace, stage, config, runtime=runtime)
                evidence = validation_checked(trace, stage, config, repo) if result['status'] == 'complete' else []
                host_block = None
                if stage == 'plan' and result['status'] == 'complete':
                    # Caught here, before Fix, rather than when Fix finds a check it cannot run.
                    host_block = plan_commands_problem(result['report'], config, allow_execution)
                    if host_block:
                        result = {**result, 'status': 'blocked',
                                  'report': result['report'] + '\n\n## Host check\n\n' + host_block + '\n'}
                after = snapshot(repo)
                allowed = set(config['artifact_paths']) | (set(config['edit_paths']) if stage == 'fix' else set()) if stage in ('fix', 'test') else set()
                edits = changed(before, after)
                if git(repo, 'rev-parse', 'HEAD') != revision:
                    raise ValueError('Unexpected source/input change or HEAD mutation')
                if edits - allowed:
                    unexpected = sorted(edits - allowed)
                    raise ValueError('Unexpected source/input change or HEAD mutation; changed: ' +
                                     changed_names({p: 0 for p in unexpected}, {}))
                if stage == 'fix' and result['status'] == 'complete' and config.get('test_only'):
                    # Stated by the host, whatever the worker wrote, so Test, Review and the PR draft see it.
                    result['report'] += TEST_ONLY_NOTE
                if stage == 'test' and result['status'] == 'complete':
                    manifest = '\n## Host-verified validated snapshot\n\nalgorithm: git_blob_sha1\n\n| Path | Before | After |\n| --- | --- | --- |\n'
                    for path, record in after.items():
                        try:
                            safe_path(repo, path)
                        except ValueError:
                            continue
                        if before.get(path) == record:
                            manifest += '| ' + path + ' | ' + record['git_blob_sha1'] + ' | ' + record['git_blob_sha1'] + ' |\n'
                    result['report'] += manifest
                filename, content_digest = store.artifact(stage, attempt, result)
                if runtime == 'antigravity':
                    trace_name = stage + '-' + str(attempt) + '.runtime-trace.json'
                    write_json(store.root / 'history' / trace_name, trace)
                    state.setdefault('runtime_traces', {})[stage] = {'filename': trace_name, 'digest': digest(trace)}
                if evidence:
                    evidence_name = stage + '-' + str(attempt) + '.validation.json'
                    write_json(store.root / 'history' / evidence_name, evidence)
                    state.setdefault('validation_artifacts', {})[stage] = {'filename': evidence_name, 'digest': digest(evidence)}
                results[stage] = result
                state['artifact_index'][stage] = {'filename': filename, 'digest': content_digest}
                write_json(store.root / (stage + '.json'), result)
                atomic_text(store.root / (stage + '.md'), result['report'])
                state['workspace'] = after
                print(json.dumps({'stage': stage, 'status': result['status']}), flush=True)
                blocker = host_block or advance_reason(stage, result)
                if blocker:
                    if stage in ('fix', 'test') and trace:
                        write_json(store.root / (stage + '.trace.json'), trace)  # Kept to show why the stage stopped.
                    state.update(status='blocked' if result['status'] == 'complete' else result['status'], reason=blocker,
                                 partial_changed_paths=sorted(edits), requires_manual_recovery=bool(edits))
                    if edits:
                        state['stage_start_workspace'] = before  # What recover puts the files back to.
                    break
                store.save(state)
                if stage == stop_after and stage != ORDER[-1]:
                    state.update(status='paused', reason='Requested stage complete', paused_after=stage)
                    break
            except (ValueError, OSError) as error:
                try:
                    partial = sorted(changed(before, snapshot(repo)))
                except (ValueError, OSError):
                    partial = ['unreadable or symlinked target; inspect manually']
                state.update(status='failed', stopped_stage=stage, reason=str(error), partial_changed_paths=partial,
                             requires_manual_recovery=bool(partial))
                if getattr(executor, 'last_trace', None):
                    write_json(store.root / (stage + '.trace.json'), executor.last_trace)
                state.pop('stopped_fix', None)
                if (not isinstance(error, SetupProblem) and not returned and stage in ('fix', 'test')
                        and getattr(executor, 'last_trace', None)):
                    # A worker stopped by a limit or a failure may have spent its time on runs that could not start.
                    error = offline_cache_problem(executor.last_trace, config) or error
                if isinstance(error, SetupProblem):
                    state.update(status='blocked', reason=str(error), setup_problem=error.kind)
                    if attempt > 1:
                        state['attempt_counts'][stage] = attempt - 1
                    else:
                        state['attempt_counts'].pop(stage, None)
                    if partial:
                        state['stage_start_workspace'] = before  # What recover puts the files back to.
                    break
                limit = stopped_limit(error)
                if (stage == 'fix' and limit and runtime == 'claude' and partial
                        and partial != ['unreadable or symlinked target; inspect manually']
                        and getattr(executor, 'last_trace', None)):
                    # A limit cut Fix off before its result. Keep what it did, bound to this checkpoint,
                    # so the owner can accept edits whose tests the host saw pass (guided accept).
                    trace_name = stage + '-' + str(attempt) + '.stopped-trace.json'
                    write_json(store.root / 'history' / trace_name, executor.last_trace)
                    try:
                        state['stopped_fix'] = {'limit': limit, 'attempt': attempt,
                                                'trace': {'filename': trace_name, 'digest': digest(executor.last_trace)},
                                                'workspace': snapshot(repo)}
                        state['stage_start_workspace'] = before
                    except (ValueError, OSError):
                        state.pop('stopped_fix', None)
                break
        else:
            state.update(status='complete', reason=None, publication_ready=False)
        store.save(state)
        write_json(store.root / 'summary.json', compact(state))
        return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--input')
    parser.add_argument('--profile')
    parser.add_argument('--inspect-config', action='store_true')
    parser.add_argument('--output')
    parser.add_argument('--allow-fix', action='store_true')
    parser.add_argument('--allow-execution', action='store_true')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--retry', action='store_true')
    parser.add_argument('--status', action='store_true')
    parser.add_argument('--runtime', choices=('claude', 'antigravity'), default='claude')
    parser.add_argument('--stop-after', choices=ORDER)
    args = parser.parse_args()
    def interrupted(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupted)
    try:
        if args.inspect_config:
            if not args.input or args.status or args.resume or args.retry or args.allow_fix or args.allow_execution or args.output:
                raise ValueError('--inspect-config requires input and cannot execute, resume or create output')
            from repo_profile import load
            effective = config_checked(Path(args.repo).resolve(), load(args.repo, args.input, args.profile))
            print(json.dumps(effective, indent=2))
            return 0
        if not args.output:
            raise ValueError('--output is required for execution or status')
        if args.status:
            print(json.dumps(status_checkpoint(args.repo, args.output), indent=2))
            return 0
        if not args.input:
            raise ValueError('--input is required for execution/resume')
        if args.retry and not args.resume:
            raise ValueError('--retry requires --resume')
        from repo_profile import load
        effective = load(args.repo, args.input, args.profile, allow_existing_artifacts=args.resume)
        result = pipeline(args.repo, effective, args.output, args.allow_fix, args.allow_execution, resume=args.resume, retry=args.retry, stop_after=args.stop_after, runtime=args.runtime)
        print(json.dumps(compact(result), indent=2))
        return 0 if result['status'] == 'complete' or (args.stop_after and result['status'] == 'paused') else 1
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
