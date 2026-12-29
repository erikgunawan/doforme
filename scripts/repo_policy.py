"""Shared local Git, path and run-configuration policy; no workflow execution."""
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import unicodedata

SAFE_GIT_PREFIX = ('git', '-c', 'core.fsmonitor=false', '--no-optional-locks')


def git(repo, *args):
    if args and args[0] == 'diff':
        args = ('diff', '--no-ext-diff', '--no-textconv', *args[1:])
    return subprocess.check_output([*SAFE_GIT_PREFIX, *args], cwd=repo, env=git_environment(), text=True).strip()


def git_environment(source=None):
    environment = dict(os.environ if source is None else source)
    for key in list(environment):
        if key.startswith('GIT_'):
            environment.pop(key, None)
    environment.update(GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='core.fsmonitor',
                       GIT_CONFIG_VALUE_0='false', GIT_OPTIONAL_LOCKS='0',
                       GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    return environment


# Names compared after Unicode NFKC, case folding and removal of characters some
# filesystems ignore, so `.ENV`, `.SSH` or `.Git` cannot open the real secret on a
# case-insensitive filesystem (default macOS and Windows).
SECRET_NAMES = frozenset((
    '.aws', '.ssh', '.azure', '.gnupg', '.kube', '.docker', '.npmrc', '.pypirc', '.netrc', '_netrc',
    '.git-credentials', '.pgpass', 'credentials.json', '.credentials', 'kubeconfig'))
PROTECTED_NAMES = SECRET_NAMES | {'..', '.git', '.github', '.agents', '.claude', '.codex'}
PROTECTED_PREFIXES = ('.env',)
SECRET_SUFFIXES = frozenset(('.pem', '.key', '.p12', '.pfx', '.ppk', '.jks', '.keystore'))
# Private SSH keys and their backups; the matching `.pub` public key stays readable.
SSH_PRIVATE_KEY = re.compile(r'id_(rsa|dsa|ecdsa|ed25519)(_sk)?($|[._-])')
# HFS+ ignores these code points in names (the Git CVE-2014-9390 class).
IGNORABLE = dict.fromkeys([*range(0x200c, 0x2010), *range(0x202a, 0x202f), *range(0x206a, 0x2070), 0xfeff])


def folded_name(part):
    """Name as a case-insensitive, normalising filesystem may resolve it."""
    folded = unicodedata.normalize('NFKC', part).translate(IGNORABLE).casefold()
    # Windows drops trailing dots and spaces: `.env.` and `.ssh ` open `.env`/`.ssh`.
    return folded if folded in ('.', '..') else folded.rstrip(' .')


def secret_part(part):
    """Credential-bearing name, wherever it appears (inside or outside the repository)."""
    name = folded_name(part)
    return (name in SECRET_NAMES or name.startswith(PROTECTED_PREFIXES)
            or bool(SSH_PRIVATE_KEY.match(name) and not name.endswith('.pub'))
            or Path(name).suffix in SECRET_SUFFIXES)


def protected_part(part):
    name = folded_name(part)
    return (name in PROTECTED_NAMES or name.startswith(PROTECTED_PREFIXES)
            or bool(SSH_PRIVATE_KEY.match(name) and not name.endswith('.pub')))


# A build output folder: one name such as `build`, or a repository-relative path
# such as `app/build`. Plain names and dots only; no globs, parents or protected names.
OUTPUT_PART = re.compile(r'[A-Za-z0-9_.-]{1,100}')


def build_outputs_checked(value):
    """Validate reviewed folders a build or test run writes into (Gradle `build/`, SwiftPM `.build/`)."""
    if not isinstance(value, list) or len(value) > 20 or len(set(value)) != len(value):
        raise ValueError('build_output_dirs must list at most 20 distinct folders')
    for entry in value:
        parts = entry.split('/') if isinstance(entry, str) and len(entry) <= 200 else ['']
        if (any(not OUTPUT_PART.fullmatch(part) or part in ('.', '..') or re.search(r'~[0-9]', part)
                or protected_part(part) or secret_part(part) or folded_name(part) == '.doforme'
                for part in parts)):
            raise ValueError('Invalid build output folder: ' + repr(entry) +
                             '; use a folder name such as build or a relative path such as app/build')
    return list(value)


def build_output_match(relative, entries):
    """A name matches that folder at any depth; a path matches only that folder."""
    name = relative.rsplit('/', 1)[-1]
    return any(relative == entry if '/' in entry else name == entry for entry in entries)


def claude_tool_results(path):
    """Claude Code saves tool output too large to show inline under its own
    configuration folder (`.../projects/<project>/<session>/tool-results/`)."""
    config = os.path.realpath(os.environ.get('CLAUDE_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.claude'))
    path = os.path.realpath(str(path))
    try:
        relative = os.path.relpath(path, config)
    except ValueError:  # Different drives on Windows.
        return False
    parts = Path(relative).parts
    return bool(parts) and parts[0] != '..' and 'tool-results' in parts[:-1]


TASK_OUTPUT_NAME = re.compile(r'^[A-Za-z0-9_-]{1,64}\.output$')


def claude_temp_roots():
    """Folders under which Claude Code keeps its temp files: CLAUDE_CODE_TMPDIR, else the system temp folder."""
    roots = []
    for value in (os.environ.get('CLAUDE_CODE_TMPDIR'), tempfile.gettempdir(), '/tmp'):
        if value:
            root = os.path.realpath(value)
            if root not in roots:
                roots.append(root)
    return roots


def claude_task_output(path, session=None):
    """Claude Code writes each shell command's output to
    `<temp>/claude-<uid>/<project>/<session>/tasks/<id>.output`; the note on a long command, or on one
    moved to the background, names that file. With session, only that session's own folder counts."""
    path = os.path.realpath(str(path))
    owner = {'claude'} | ({'claude-' + str(os.getuid())} if hasattr(os, 'getuid') else set())
    for root in claude_temp_roots():
        try:
            relative = os.path.relpath(path, root)
        except ValueError:  # Different drives on Windows.
            continue
        parts = Path(relative).parts
        if (len(parts) == 5 and parts[0] in owner and parts[3] == 'tasks' and TASK_OUTPUT_NAME.match(parts[4])
                and parts[1] not in ('.', '..') and parts[2] not in ('.', '..')
                and (session is None or parts[2] == session)):
            return True
    return False


def claude_saved_output(path, session=None):
    """A long tool result Claude Code saved for its session: tool-results under its configuration folder,
    or a shell command's own output file under its temp folder."""
    return claude_tool_results(path) or claude_task_output(path, session)


SAVED_OUTPUT = re.compile(r'(/[^\s<>"\']+/tool-results/[^\s<>"\'/]+|/[^\s<>"\']+/tasks/[^\s<>"\'/]+\.output)')


def saved_output_paths(text, session=None):
    """Paths of Claude Code's saved tool output named in a tool result."""
    if not isinstance(text, str):
        return []
    return [match for match in SAVED_OUTPUT.findall(text) if claude_saved_output(match, session)]


def git_metadata_read(repo, resolved):
    """Reads of HEAD and refs, also in a linked worktree.

    In a worktree `.git` is a small file (`gitdir: ...`) and HEAD lives in that
    worktree's folder under the main repository's `.git/worktrees/`. Reading the
    pointer, that HEAD or the shared refs reveals branch names only.
    """
    repo, resolved = Path(repo), Path(resolved)
    pointer = repo / '.git'
    if resolved.is_relative_to(repo):
        relative = resolved.relative_to(repo).as_posix()
        if relative == '.git/HEAD' or relative.startswith('.git/refs/'):
            return True
        if relative == '.git':
            return pointer.is_file() and not pointer.is_symlink()
    if not pointer.is_file() or pointer.is_symlink():
        return False
    try:
        own = Path(git(repo, 'rev-parse', '--absolute-git-dir')).resolve()
        common = (repo / git(repo, 'rev-parse', '--git-common-dir')).resolve()
    except (OSError, subprocess.SubprocessError):
        return False
    return resolved == own / 'HEAD' or resolved.is_relative_to(common / 'refs')


TEST_FOLDERS = {'test', 'tests', '__tests__', 'spec', 'specs', 'testfixtures'}
TEST_FILE = re.compile(r'(^test_.+|.+_test|.+Tests?|.+Spec|.+\.(test|spec))\.[A-Za-z0-9]+$')


def test_path(name):
    """Whether a repository path is a test file: a test folder or source set (src/test,
    commonTest, androidTest, Tests/) or a test file name (test_x.py, x_test.go, XTest.kt,
    XTests.swift, x.test.ts, x.spec.js). Fix edits test files first and source after a red run."""
    parts = name.replace('\\', '/').split('/')
    if any(part.lower() in TEST_FOLDERS or (part.endswith('Test') and part[:1].islower()) for part in parts[:-1]):
        return True
    return bool(TEST_FILE.match(parts[-1]))


def changed_names(before, after, limit=5):
    """Name the files that differ between two snapshots, for an error message."""
    names = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    if not names:
        return ''
    shown = ', '.join(names[:limit])
    return shown + (' and ' + str(len(names) - limit) + ' more' if len(names) > limit else '')


def safe_path(repo, name):
    if not isinstance(name, str) or not name or name.startswith('-'):
        raise ValueError('Invalid relative path')
    path = Path(name)
    if path.is_absolute() or any(protected_part(p) for p in path.parts):
        raise ValueError('Protected or escaping path: ' + name)
    # `:` reaches NTFS alternate streams (`.git::$INDEX_ALLOCATION`); `~1` reaches
    # 8.3 short names (`GIT~1` is `.git`) on Windows.
    if (re.search(r'[\x00-\x1f*?\[\]!:]', name) or any(re.search(r'~[0-9]', p) for p in path.parts)
            or Path(folded_name(path.name)).suffix in SECRET_SUFFIXES):
        raise ValueError('Ambiguous or secret path: ' + name)
    for parent in [repo / path, *(repo / path).parents]:
        if parent == repo.parent:
            break
        if parent.is_symlink():
            raise ValueError('Symlink path: ' + name)
    resolved = (repo / path).resolve()
    if not resolved.is_relative_to(repo):
        raise ValueError('Escaping path: ' + name)
    return resolved



def repository_read_refused(repo, resolved):
    """Why a Read, Glob or Grep of this resolved path inside the repository is refused, or None.

    The stage audit and the Claude worker's path guard both ask this, so a call the
    guard lets through is never failed by the audit after the stage. Git metadata
    reads that `git_metadata_read` allows pass; every other protected name (`.git`,
    `.github`, `.claude`, credential names), an ambiguous name or a symlinked part
    is refused as `safe_path` refuses it. The repository root itself passes.
    """
    repo, resolved = Path(repo), Path(resolved)
    if git_metadata_read(repo, resolved):
        return None
    relative = str(resolved.relative_to(repo))
    if relative == '.':
        return None
    try:
        safe_path(repo, relative)
    except ValueError as error:
        return str(error)
    return None


FIX_EDIT_TOOLS = ('Edit', 'Write')


def fix_edit_refused(repo, edit_paths, tool, value, base=None):
    """Why the stage audit refuses this Fix edit call, or None.

    The stage audit and the Claude Fix worker's edit guard both ask this, so an edit
    the guard lets through is never failed by the audit after the stage: only Edit or
    Write, of a path that resolves to one of the approved edit paths inside the
    repository and that `safe_path` accepts. A relative value resolves from base (the
    worker's folder), or from the repository."""
    if tool not in FIX_EDIT_TOOLS:
        return tool + ' is not an edit tool this stage allows; use Edit or Write'
    if not isinstance(value, str) or not value:
        return 'unreadable file_path'
    if value.startswith('~'):
        return 'outside the approved edit paths: ' + value
    repo = Path(repo).resolve()
    resolved = (Path(base or repo) / value).resolve()
    try:
        relative = str(resolved.relative_to(repo))
    except ValueError:
        return 'outside the repository and the approved edit paths: ' + value
    if relative not in edit_paths:
        return 'outside the approved edit paths: ' + relative
    try:
        safe_path(repo, relative)
    except ValueError as error:
        return str(error)
    return None

# Shells, programs that run another command from their arguments, inline-code
# evaluators and network/install tools. Matched on the folded executable name, so
# `/bin/BASH`, `bash.exe` or `python3.12` cannot slip past. A denylist cannot
# prove a reviewed repository script harmless; it stops the shell escapes.
# The most one stage may take. A Fix that compiles a large multi-module build and runs its tests can need
# more than ten minutes; the worker's shell timeout is the same number, so one test command may use all of it.
STAGE_SECONDS_MAX = 1800

BLOCKED_EXECUTABLES = frozenset((
    'sh', 'bash', 'rbash', 'zsh', 'dash', 'ash', 'ksh', 'mksh', 'pdksh', 'csh', 'tcsh', 'fish', 'nu',
    'busybox', 'toybox', 'pwsh', 'powershell', 'cmd', 'osascript', 'tclsh', 'wish', 'expect',
    'env', 'command', 'builtin', 'exec', 'eval', 'source', 'nice', 'nohup', 'timeout', 'stdbuf',
    'xargs', 'parallel', 'find', 'time', 'setsid', 'chroot', 'ionice', 'taskset', 'chrt', 'flock',
    'script', 'watch', 'unbuffer', 'strace', 'ltrace', 'gdb', 'lldb', 'firejail', 'systemd-run',
    'runuser', 'su', 'sudo', 'doas', 'pkexec', 'awk', 'gawk', 'mawk', 'nawk', 'sed', 'gsed',
    'curl', 'wget', 'ssh', 'scp', 'sftp', 'rsync', 'nc', 'ncat', 'netcat', 'socat', 'telnet', 'ftp',
    'git', 'gh', 'pip', 'npm', 'npx', 'pnpx', 'bunx', 'pipx', 'uvx',
    'docker', 'podman', 'nerdctl', 'nix-shell', 'nix', 'ipython', 'jupyter'))
# Inline-code options per interpreter: short letters (also inside a cluster such
# as `-Bc`) and long options, then the short options whose value is the rest of
# the cluster or the next argument (so `-Ilib` or `-W ignore` is not misread).
INLINE_CODE = {
    'python': ({'c'}, (), set('mWX')), 'pypy': ({'c'}, (), set('mWX')),
    'node': ({'e', 'p'}, ('--eval', '--print'), set('rC')),
    'bun': ({'e', 'p'}, ('--eval', '--print'), set('r')),
    'perl': ({'e', 'E'}, (), set('IMmdDxiC')), 'ruby': ({'e'}, (), set('IrCxE')),
    'php': ({'r', 'B', 'R', 'E', 'F'}, (), set('cdzt')), 'lua': ({'e'}, (), set('l')),
    'luajit': ({'e'}, (), set('lj')), 'rscript': ({'e'}, ('--expr',), set()), 'r': ({'e'}, (), set()),
    'julia': ({'e', 'E'}, ('--eval', '--print'), set('JpL')),
    'make': ({'E'}, ('--eval',), set('CfIjlLoW')), 'gmake': ({'E'}, ('--eval',), set('CfIjlLoW')),
}
NODE_LIKE = ('node', 'bun')
LOADER_OPTIONS = ('--require', '--import', '--loader', '--experimental-loader')
# Python modules that evaluate argument text, open an interactive interpreter,
# install packages or serve the network.
BLOCKED_PYTHON_MODULES = frozenset(('timeit', 'pdb', 'code', 'runpy', 'pip', 'ensurepip', 'venv', 'http',
                                    'webbrowser', 'idlelib', 'ipython', 'smtpd', 'asyncio'))
# Variables that load code into the runner before the reviewed command starts.
BLOCKED_ENVIRONMENT = re.compile(r'(LD_|DYLD_).*|BASH_ENV|ENV|NODE_OPTIONS|PYTHONSTARTUP|PYTHONINSPECT|'
                                 r'PERL5OPT|PERL5DB|PERLDB_OPTS|RUBYOPT|SHELLOPTS|BASHOPTS|PS4|PROMPT_COMMAND|IFS', re.I)
ASSIGNMENT = re.compile(r'[A-Za-z_][A-Za-z0-9_]*=')
REMOTE_CODE = re.compile(r'(data|https?|ftp|file|blob|javascript):', re.I)


def executable_name(executable):
    name = Path(folded_name(executable.replace('\\', '/'))).name
    for suffix in ('.exe', '.com', '.cmd', '.bat', '.ps1'):
        name = name.removesuffix(suffix)
    if name in BLOCKED_EXECUTABLES or name in INLINE_CODE:
        return name
    # `python3.12`, `pip3`, `node18`, `bash5.2` share their base program's rules.
    return re.sub(r'[0-9][0-9._-]*$', '', name)


def blocked_value(program, option, value):
    if program == 'python' and option == 'm':
        return value.casefold().split('.')[0] in BLOCKED_PYTHON_MODULES
    return program in NODE_LIKE and bool(REMOTE_CODE.match(value))


def inline_option(program, arguments):
    """Return the first argument that would evaluate code given on the command line."""
    short, long, takes_value = INLINE_CODE[program]
    pending = None
    for argument in arguments:
        if pending is not None:
            option, pending = pending, None
            if blocked_value(program, option, argument):
                return argument
            if program == 'python' and option == 'm':
                return None  # Later arguments belong to the reviewed module.
            continue
        if argument == '--':
            return None
        if argument == '-':
            return argument  # Program text from standard input.
        if argument.startswith('--'):
            option, has_value, value = argument.partition('=')
            if option in long or (has_value and blocked_value(program, option, value)):
                return argument
            if program in NODE_LIKE and option in LOADER_OPTIONS and not has_value:
                pending = option
            continue
        if argument.startswith('-'):
            letters = argument[1:]
            for position, letter in enumerate(letters):
                if letter in short:
                    return argument
                if letter in takes_value:
                    rest = letters[position + 1:]
                    if not rest:
                        pending = letter
                    elif blocked_value(program, letter, rest):
                        return argument
                    elif program == 'python' and letter == 'm':
                        return None
                    break
            continue
        # First operand is the reviewed script; its own options are not ours.
        return argument if blocked_value(program, '', argument) else None
    return None


# Runners a repository may start when its profile names none. A profile's
# `test_runners` replaces this list for that repository; issue input cannot widen it.
DEFAULT_TEST_RUNNERS = ('python3 -m unittest', 'python -m unittest', 'python3 -m pytest', 'python -m pytest',
                        'pytest', 'node --test', 'go test', 'cargo test')
# The only leading assignments a test command may carry. Anything that changes
# which program or module runs (`PATH`, `PYTHONPATH`, `NODE_PATH`, loaders) is not here.
SAFE_ENVIRONMENT = frozenset((
    'CI', 'ENVIRONMENT', 'APP_ENV', 'NODE_ENV', 'RAILS_ENV', 'RACK_ENV', 'TZ', 'LANG', 'LC_ALL',
    'NO_COLOR', 'FORCE_COLOR', 'PYTHONDONTWRITEBYTECODE', 'PYTHONHASHSEED', 'PYTHONUTF8', 'PYTHONIOENCODING'))
# Programs that start another program named in their arguments. A runner entry
# must name that program too (`uv run pytest`, never `uv run`), and the started
# program is checked again.
LAUNCHERS = {'uv': {'run'}, 'poetry': {'run'}, 'pipenv': {'run'}, 'pdm': {'run'}, 'hatch': {'run'},
             'conda': {'run'}, 'pnpm': {'exec'}, 'yarn': {'exec'}, 'bun': {'run'}, 'bundle': {'exec'}}
# Subcommands that download, install or open a shell; refused whatever the allowlist says.
BLOCKED_SUBCOMMANDS = {'uv': {'tool', 'pip', 'add', 'sync'}, 'poetry': {'add', 'install', 'shell'},
                       'pipenv': {'install', 'shell'}, 'pdm': {'add', 'install'}, 'hatch': {'shell'},
                       'conda': {'install', 'create'}, 'pnpm': {'dlx', 'add', 'install'},
                       'yarn': {'dlx', 'add', 'install'}, 'bun': {'x', 'add', 'install'},
                       'bundle': {'install', 'add'}, 'cargo': {'install'}, 'go': {'install', 'get'},
                       'gem': {'install'}, 'deno': {'eval', 'repl', 'install'}}
PYTHON_FLAGS = set('BbEIOPqRsSuv')
PYTHON_VALUE_FLAGS = set('WX')
OUTSIDE_PATH = re.compile(r'([/\\~]|[A-Za-z]:(?!:))')


def outside_reference(argument):
    """True when an argument, its `=` value or a short option's value names a path outside the repository."""
    candidates = [argument, argument.partition('=')[2]]
    if re.match(r'-[A-Za-z]', argument):
        candidates.append(argument[2:])
    for value in candidates:
        if not value:
            continue
        if OUTSIDE_PATH.match(value) or REMOTE_CODE.match(value):
            return True
        if '..' in re.split(r'[/\\]', value):
            return True
    return False


def runner_checked(runner):
    """Validate one allowlist entry and return its words."""
    if not isinstance(runner, str) or not runner.strip() or re.search(r'[;&|`$<>\n\r\x00=]', runner):
        raise ValueError('Invalid test runner entry')
    try:
        words = shlex.split(runner)
    except ValueError:
        raise ValueError('Invalid test runner entry') from None
    denied_words(words, 0)
    if any(outside_reference(word) for word in words):
        raise ValueError('Runner entry may only refer to files inside the repository: ' + runner)
    position = 0
    while position < len(words):
        program = executable_name(words[position])
        if program in LAUNCHERS and position + 1 < len(words) and words[position + 1] in LAUNCHERS[program]:
            if position + 2 >= len(words):
                raise ValueError('Runner entry must name the program after ' + ' '.join(words[position:]))
            position += 2
            continue
        if program in LAUNCHERS and len(words) == position + 1:
            raise ValueError('Runner entry must name a subcommand or program: ' + runner)
        break
    return words


def python_match(words, argv):
    """Match `python -m module ...` allowing reviewed interpreter flags before `-m`."""
    position = 1
    while position < len(argv):
        argument = argv[position]
        if argument == '-m' or argument.startswith('-m') and len(argument) > 2 and argument[1] == 'm':
            module = argv[position + 1] if argument == '-m' and position + 1 < len(argv) else argument[2:]
            following = position + (2 if argument == '-m' else 1)
            if module != words[2]:
                return None
            if argv[following:following + len(words) - 3] != words[3:]:
                return None
            return following + len(words) - 3
        if not argument.startswith('-') or argument.startswith('--'):
            return None
        letters = argument[1:]
        for index, letter in enumerate(letters):
            if letter in PYTHON_VALUE_FLAGS:
                if index + 1 == len(letters):
                    position += 1
                break
            if letter not in PYTHON_FLAGS:
                return None
        position += 1
    return None


def same_program(expected, actual):
    if '/' in expected or '\\' in expected:
        return expected == actual
    return not re.search(r'[/\\]', actual) and executable_name(expected) == executable_name(actual)


def runner_matched(runners, argv):
    """Return the number of words a permitted runner covers, or None."""
    for runner in runners:
        words = shlex.split(runner)
        if not same_program(words[0], argv[0]):
            continue
        if executable_name(words[0]) in ('python', 'pypy') and len(words) >= 3 and words[1] == '-m':
            covered = python_match(words, argv)
            if covered is not None:
                return covered
            continue
        if argv[1:len(words)] == words[1:]:
            return len(words)
    return None


def denied_words(argv, index):
    """Second layer: shells, wrappers, downloads and inline code, at every started program."""
    while index < len(argv):
        program = executable_name(argv[index])
        if program in BLOCKED_EXECUTABLES:
            raise ValueError('Use a reviewed direct local runner, not shell/network/install wrappers')
        following = argv[index + 1] if index + 1 < len(argv) else None
        if following is not None and following in BLOCKED_SUBCOMMANDS.get(program, ()):
            raise ValueError('Test commands may not download, install or open a shell: ' + program + ' ' + following)
        if program == 'deno' and any(REMOTE_CODE.match(part) for part in argv[index + 1:]):
            raise ValueError('Test commands may not evaluate inline or remote code')
        if program in INLINE_CODE:
            found = inline_option('python' if program == 'pypy' else program, argv[index + 1:])
            if found:
                raise ValueError('Test commands may not evaluate inline or remote code: ' + found)
        if program == 'pytest' or (program in ('python', 'pypy') and pytest_module(argv[index + 1:])):
            for position, argument in enumerate(argv[index + 1:], index + 1):
                value = argument[2:] if argument.startswith('-p') and argument != '-p' else (
                    argv[position + 1] if argument == '-p' and position + 1 < len(argv) else None)
                if value is not None and not value.startswith('no:'):
                    raise ValueError('Test commands may not load pytest plugins by name: ' + argument)
        if program in LAUNCHERS and following in LAUNCHERS[program]:
            index += 2
            continue
        return


def pytest_module(arguments):
    for position, argument in enumerate(arguments):
        if argument == '-m':
            return position + 1 < len(arguments) and arguments[position + 1] == 'pytest'
        if argument == '-mpytest':
            return True
    return False


def gradle_without_rerun(command):
    """A Gradle test command that may reuse an earlier result: Test runs it after Fix with the same inputs,
    so Gradle reports the test task UP-TO-DATE unless the command asks it to run again."""
    try:
        argv = shlex.split(command)
    except ValueError:
        return False
    programs = [executable_name(part) for part in argv]
    return (any(name in ('gradle', 'gradlew', 'gradlew.bat') for name in programs)
            and not any(part in ('--rerun', '--rerun-tasks') for part in argv))


API_DUMP = re.compile(r'^(?:(.+)/)?api/(?:[^/]+/)?[^/]+\.api$')


def api_dump_files(tracked):
    """Tracked public API dumps written by Kotlin's binary-compatibility validator (`api/*.api`)."""
    return sorted(path for path in tracked if API_DUMP.match(path))


def api_check_command(dumps, wrapper='./gradlew'):
    """The Gradle API check for the modules whose dumps were found, with --rerun as doforme requires."""
    modules = sorted({API_DUMP.match(path).group(1) or '' for path in dumps})
    tasks = [(':' + module.replace('/', ':') + ':apiCheck') if module else 'apiCheck' for module in modules]
    return ' '.join([wrapper, *tasks, '--rerun', '--offline', '--no-daemon'])


def base_facts(repo):
    """Which branch the checkout is on and how far it is from the remote default branch, counting
    only commits that touch more than .doforme, so a run on another issue's branch shows."""
    facts = {}
    try:
        facts['branch'] = git(repo, 'rev-parse', '--abbrev-ref', 'HEAD')
    except (subprocess.CalledProcessError, OSError):
        return facts
    base = None
    try:
        base = git(repo, 'symbolic-ref', '--short', 'refs/remotes/origin/HEAD')
    except (subprocess.CalledProcessError, OSError):
        for name in ('origin/main', 'origin/master'):
            try:
                git(repo, 'rev-parse', '--verify', '--quiet', name + '^{commit}')
                base = name
                break
            except (subprocess.CalledProcessError, OSError):
                continue
    if not base:
        return facts
    try:
        ahead = git(repo, 'rev-list', '--max-count=50', base + '..HEAD', '--', '.', ':(exclude).doforme').split()
    except (subprocess.CalledProcessError, OSError):
        return facts
    facts.update(base=base, commits_ahead=len(ahead))
    if ahead:
        facts['ahead_subjects'] = [git(repo, 'log', '-1', '--format=%s', commit)[:120] for commit in ahead[:5]]
    return facts


def rerun_checked(commands):
    """Refuse a Gradle test command without --rerun: Test runs it again after Fix with the same inputs,
    and Gradle would replay the earlier outcome instead of running the tests."""
    for command in commands:
        if gradle_without_rerun(command):
            raise ValueError('Gradle test command needs --rerun right after the test task, because Test runs it '
                             'again after Fix and Gradle would otherwise report it UP-TO-DATE without running '
                             'the tests: ' + command)


# Options that keep a build tool from downloading, so a run can only use what is already in its local cache.
OFFLINE_OPTIONS = {'gradle': ('--offline',), 'gradlew': ('--offline',), 'gradlew.bat': ('--offline',),
                   'mvn': ('-o', '--offline'), 'mvnw': ('-o', '--offline'), 'mvnw.cmd': ('-o', '--offline'),
                   'cargo': ('--offline',)}


def offline_warm_up(command):
    """The same test command without its offline option, or None when it has none.

    Run once with network access, it downloads what the offline command needs into the local
    cache; doforme never runs it, because a stage's test commands must not reach the network."""
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    options = next((OFFLINE_OPTIONS[name] for name in map(executable_name, argv) if name in OFFLINE_OPTIONS), ())
    if not any(part in options for part in argv):
        return None
    warm = command
    for option in options:
        warm = re.sub(r'\s+' + re.escape(option) + r'(?!\S)', '', warm)
    return warm


# SwiftPM options a build takes too; every other `swift test` option only picks or reports tests.
SWIFT_BUILD_OPTIONS = ('-c', '--configuration', '--package-path', '--scratch-path', '--build-path')
# xcodebuild options that only a test run takes, with whether a separate value follows them.
XCODE_TEST_ONLY = {'-only-testing': True, '-skip-testing': True, '-test-iterations': True,
                   '-retry-tests-on-failure': False, '-run-tests-until-failure': False,
                   '-parallel-testing-enabled': True, '-parallel-testing-worker-count': True,
                   '-maximum-parallel-testing-workers': True, '-resultBundlePath': True}


def build_warm_up(command):
    """The build-only run of a SwiftPM or Xcode test command, or None for another command.

    `swift test` becomes `swift build --build-tests` with the options a build takes, and
    `xcodebuild ... test` becomes the same command with the action `build-for-testing` and
    without the options only a test run takes. Run once before the first stage, it fetches
    the package dependencies and compiles them, so a stage does not spend its time on that."""
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    start = 0
    while start < len(argv) and ASSIGNMENT.match(argv[start]):
        start += 1
    if start >= len(argv):
        return None
    program, rest = executable_name(argv[start]), argv[start + 1:]
    if program == 'swift' and rest[:1] == ['test']:
        kept, index = [], 1
        while index < len(rest):
            part = rest[index]
            name = part.split('=', 1)[0]
            if name in SWIFT_BUILD_OPTIONS:
                kept.append(part)
                if '=' not in part and index + 1 < len(rest):
                    kept.append(rest[index + 1])
                    index += 1
            index += 1
        return shlex.join([*argv[:start + 1], 'build', '--build-tests', *kept])
    if program != 'xcodebuild':
        return None
    words, found, index = [], False, 0
    while index < len(rest):
        part = rest[index]
        name = part.split(':', 1)[0] if part.startswith(('-only-testing:', '-skip-testing:')) else part
        if name in XCODE_TEST_ONLY:
            index += 2 if XCODE_TEST_ONLY[name] and ':' not in part else 1
            continue
        if part == 'test' and not found and (index == 0 or not rest[index - 1].startswith('-')):
            words.append('build-for-testing')
            found = True
        else:
            words.append(part)
        index += 1
    return shlex.join([*argv[:start + 1], *words]) if found else None


def warm_up_commands(commands):
    """What to run once before the first stage, in order, once each: the online run of each test command
    that keeps its build tool offline, then the build-only run of each SwiftPM or Xcode test command."""
    warm = [*map(offline_warm_up, commands), *map(build_warm_up, commands)]
    return list(dict.fromkeys(command for command in warm if command))


GRADLE_TEST_TASK = re.compile(r'^(:?[\w.-]+(:[\w.-]+)*:)?(test|tests|\w*Test|\w*Tests)$')


def gradle_runs(command):
    """The (module, filters) of each test task in a Gradle command, or None for another runner.
    module is None for a task without a project path, which runs in every project."""
    try:
        argv = shlex.split(command)
    except ValueError:
        return None
    start = next((i for i, part in enumerate(argv) if executable_name(part) in ('gradle', 'gradlew', 'gradlew.bat')), None)
    if start is None:
        return None
    runs, index = [], start + 1
    while index < len(argv):
        part = argv[index]
        if part == '--tests' and index + 1 < len(argv):
            if runs:
                runs[-1][1].append(argv[index + 1])
            index += 2
            continue
        if part.startswith('--tests='):
            if runs:
                runs[-1][1].append(part.split('=', 1)[1])
        elif not part.startswith('-') and GRADLE_TEST_TASK.match(part):
            module = part.rsplit(':', 1)[0].strip(':') if ':' in part else None
            runs.append((module, []))
        index += 1
    return runs


def test_class(path):
    """(module folder, fully qualified class) of a Kotlin or Java test file, or None."""
    parts = path.split('/')
    if not parts[-1].endswith(('.kt', '.java')) or 'src' not in parts:
        return None
    src = parts.index('src')
    language = next((i for i in range(src + 2, len(parts) - 1) if parts[i] in ('kotlin', 'java')), None)
    if language is None:
        return None
    name = '.'.join(parts[language + 1:-1] + [parts[-1].rsplit('.', 1)[0]])
    return '/'.join(parts[:src]), name


def filter_matches(pattern, name):
    """Gradle --tests: * matches anything, a capitalized pattern matches the simple class name,
    and a trailing .method still selects the class."""
    candidates = [name.rsplit('.', 1)[-1]] if pattern[:1].isupper() else [name]
    expression = '.*'.join(re.escape(piece) for piece in pattern.split('*'))
    for candidate in candidates:
        if re.fullmatch(expression, candidate):
            return True
        head = pattern.rsplit('.', 1)[0] if '.' in pattern else None
        if head and '*' not in pattern.rsplit('.', 1)[1] and re.fullmatch('.*'.join(re.escape(p) for p in head.split('*')), candidate):
            return True
    return False


def unrun_test_files(edit_paths, commands, repo=None):
    """Kotlin or Java test files in the edit paths that no Gradle test command runs, because their
    module or every --tests filter leaves them out. Empty when any command is not Gradle. A task
    whose project folder is not found under repo (a renamed project) is taken to run every module."""
    plans = [gradle_runs(command) for command in commands]
    if not plans or any(plan is None for plan in plans):
        return []
    missing = []
    for path in edit_paths:
        found = test_class(path) if test_path(path) else None
        if found is None:
            continue
        module, name = found
        if not any((task_module is None or task_module.replace(':', '/') == module
                    or (repo is not None and not (Path(repo) / task_module.replace(':', '/')).is_dir()))
                   and (not filters or any(filter_matches(f, name) for f in filters))
                   for plan in plans for task_module, filters in plan):
            missing.append(path)
    return missing


def test_command_checked(command, runners=DEFAULT_TEST_RUNNERS):
    if not isinstance(command, str) or not command.strip() or re.search(r'[;&|`$<>\n\r\x00]', command):
        raise ValueError('Unsafe compound test command')
    try:
        argv = shlex.split(command)
    except ValueError:
        raise ValueError('Unsafe compound test command') from None
    index = 0
    while index < len(argv) and ASSIGNMENT.match(argv[index]):
        name, _, value = argv[index].partition('=')
        if name not in SAFE_ENVIRONMENT:
            raise ValueError('Test command environment variable not permitted: ' + name)
        if outside_reference(value):
            raise ValueError('Test command environment may not point outside the repository: ' + name)
        index += 1
    if index == len(argv):
        raise ValueError('Use a reviewed direct local runner, not shell/network/install wrappers')
    denied_words(argv, index)
    for argument in argv[index:]:
        if outside_reference(argument):
            raise ValueError('Test commands may only refer to files inside the repository: ' + argument)
    if runner_matched(runners, argv[index:]) is None:
        raise ValueError('Test runner not in this repository\'s allowlist: ' + argv[index] +
                         '. Add the runner to "test_runners" in .doforme/repository.json after review')
    return argv


EARLIER_REVIEW_LIMIT = 20_000


def config_checked(repo, config, *, allow_existing_artifacts=False):
    expected = {'issue_ref', 'issue_text', 'requirements', 'edit_paths', 'test_commands', 'test_runners',
                'artifact_paths', 'timeout_seconds', 'max_turns', 'max_budget_usd', 'owner_answers',
                'earlier_review', 'test_only'}
    if set(config) - expected or not isinstance(config.get('issue_text'), str) or not config['issue_text'].strip():
        raise ValueError('Config requires issue_text and only documented keys')
    if not isinstance(config.get('issue_ref'), str) or not config['issue_ref'].strip():
        raise ValueError('Config requires issue_ref')
    config = dict(config)
    for key in ('requirements', 'edit_paths', 'test_commands', 'artifact_paths'):
        config.setdefault(key, [])
        if not isinstance(config[key], list) or any(not isinstance(x, str) for x in config[key]) or len(set(config[key])) != len(config[key]):
            raise ValueError('Invalid config list: ' + key)
    for key in ('requirements', 'edit_paths', 'artifact_paths'):
        canonical = []
        for name in config[key]:
            path = safe_path(repo, name)
            canonical.append(path.relative_to(repo).as_posix())
            if key == 'requirements' and not path.is_file():
                raise ValueError('Requirement source unavailable: ' + name)
            if key != 'requirements' and path.exists() and not path.is_file():
                raise ValueError('Scope must contain exact file paths, not directories')
            if key == 'artifact_paths' and path.exists() and not allow_existing_artifacts:
                raise ValueError('Artifact scope must name new temporary files, not existing source/input')
        if len(set(canonical)) != len(canonical):
            raise ValueError('Duplicate canonical scope paths: ' + key)
        config[key] = canonical
    if set(config['requirements']) & set(config['edit_paths'] + config['artifact_paths']):
        raise ValueError('Requirement sources must remain read-only')
    if set(config['edit_paths']) & set(config['artifact_paths']):
        raise ValueError('Edit scope and temporary artifacts must be distinct')
    if 'test_only' in config:
        # The owner's scope approval of a change to test files only, which may pass from the start:
        # Fix then needs no red run, so no edit path may be anything but a test file.
        if not isinstance(config['test_only'], bool):
            raise ValueError('test_only must be true or false')
        if not config['test_only']:
            config.pop('test_only')
        else:
            if not config['edit_paths']:
                raise ValueError('test_only needs the exact test files Fix may edit')
            source = [name for name in config['edit_paths'] if not test_path(name)]
            if source:
                raise ValueError('test_only allows test files only; ' + ', '.join(source[:3])
                                 + ' is not a test file, so this change needs a red run before Fix edits it')
    answers = config.get('owner_answers', [])
    if (not isinstance(answers, list) or len(answers) > 20 or any(not isinstance(x, str) or not x.strip() or len(x) > 4000 for x in answers)):
        raise ValueError('Owner answers must be up to 20 non-empty texts of at most 4000 characters')
    if not answers:
        config.pop('owner_answers', None)
    earlier = config.get('earlier_review')
    if earlier is not None and (not isinstance(earlier, dict) or set(earlier) != {'session', 'verdict', 'report'}
                                or any(not isinstance(earlier[k], str) for k in earlier)
                                or not re.fullmatch(r'session-[1-9][0-9]{0,5}', earlier['session'])
                                or len(earlier['verdict']) > 40 or not earlier['report'].strip()
                                or len(earlier['report']) > EARLIER_REVIEW_LIMIT):
        raise ValueError('earlier_review must be a previous session\'s Review: session, verdict and report')
    runners = config.setdefault('test_runners', list(DEFAULT_TEST_RUNNERS))
    if (not isinstance(runners, list) or not runners or any(not isinstance(x, str) for x in runners)
            or len(set(runners)) != len(runners)):
        raise ValueError('Invalid config list: test_runners')
    for runner in runners:
        runner_checked(runner)
    for command in config['test_commands']:
        test_command_checked(command, runners)
    for key, default, low, high in [('timeout_seconds', 180, 10, STAGE_SECONDS_MAX), ('max_turns', 45, 1, 100), ('max_budget_usd', 1.0, .01, 10)]:
        config.setdefault(key, default)
        value = config[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError('Invalid bounded option: ' + key)
    if not isinstance(config['max_turns'], int) or not isinstance(config['timeout_seconds'], int):
        raise ValueError('Timeout and turns must be integers')
    return config

