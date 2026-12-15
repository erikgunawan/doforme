"""Shared local Git, path and run-configuration policy; no workflow execution."""
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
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
PROTECTED_NAMES = frozenset((
    '..', '.git', '.github', '.agents', '.claude', '.codex', '.aws', '.ssh', '.azure',
    '.gnupg', '.kube', '.docker', '.npmrc', '.pypirc', '.netrc', '_netrc',
    '.git-credentials', '.pgpass', 'credentials.json', '.credentials', 'kubeconfig'))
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


def protected_part(part):
    name = folded_name(part)
    return (name in PROTECTED_NAMES or name.startswith(PROTECTED_PREFIXES)
            or bool(SSH_PRIVATE_KEY.match(name) and not name.endswith('.pub')))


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


# Shells, programs that run another command from their arguments, inline-code
# evaluators and network/install tools. Matched on the folded executable name, so
# `/bin/BASH`, `bash.exe` or `python3.12` cannot slip past. A denylist cannot
# prove a reviewed repository script harmless; it stops the shell escapes.
BLOCKED_EXECUTABLES = frozenset((
    'sh', 'bash', 'rbash', 'zsh', 'dash', 'ash', 'ksh', 'mksh', 'pdksh', 'csh', 'tcsh', 'fish', 'nu',
    'busybox', 'toybox', 'pwsh', 'powershell', 'cmd', 'osascript', 'tclsh', 'wish', 'expect',
    'env', 'command', 'builtin', 'exec', 'eval', 'source', 'nice', 'nohup', 'timeout', 'stdbuf',
    'xargs', 'parallel', 'find', 'time', 'setsid', 'chroot', 'ionice', 'taskset', 'chrt', 'flock',
    'script', 'watch', 'unbuffer', 'strace', 'ltrace', 'gdb', 'lldb', 'firejail', 'systemd-run',
    'runuser', 'su', 'sudo', 'doas', 'pkexec', 'awk', 'gawk', 'mawk', 'nawk', 'sed', 'gsed',
    'curl', 'wget', 'ssh', 'scp', 'sftp', 'rsync', 'nc', 'ncat', 'netcat', 'socat', 'telnet', 'ftp',
    'git', 'gh', 'pip', 'npm', 'npx', 'pnpx', 'bunx', 'pipx', 'uvx'))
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


def test_command_checked(command):
    if not isinstance(command, str) or not command.strip() or re.search(r'[;&|`$<>\n\r\x00]', command):
        raise ValueError('Unsafe compound test command')
    try:
        argv = shlex.split(command)
    except ValueError:
        raise ValueError('Unsafe compound test command') from None
    index = 0
    while index < len(argv) and ASSIGNMENT.match(argv[index]):
        if BLOCKED_ENVIRONMENT.fullmatch(argv[index].split('=', 1)[0]):
            raise ValueError('Test command environment may not preload code: ' + argv[index].split('=', 1)[0])
        index += 1
    if index == len(argv):
        raise ValueError('Use a reviewed direct local runner, not shell/network/install wrappers')
    program = executable_name(argv[index])
    if program in BLOCKED_EXECUTABLES:
        raise ValueError('Use a reviewed direct local runner, not shell/network/install wrappers')
    if program == 'deno' and any(part in ('eval', 'repl') or REMOTE_CODE.match(part) for part in argv[index + 1:]):
        raise ValueError('Test commands may not evaluate inline or remote code')
    if program in INLINE_CODE:
        found = inline_option('python' if program == 'pypy' else program, argv[index + 1:])
        if found:
            raise ValueError('Test commands may not evaluate inline or remote code: ' + found)
    return argv


def config_checked(repo, config, *, allow_existing_artifacts=False):
    expected = {'issue_ref', 'issue_text', 'requirements', 'edit_paths', 'test_commands', 'artifact_paths', 'timeout_seconds', 'max_turns', 'max_budget_usd'}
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
    for command in config['test_commands']:
        test_command_checked(command)
    for key, default, low, high in [('timeout_seconds', 180, 10, 600), ('max_turns', 45, 1, 100), ('max_budget_usd', 1.0, .01, 10)]:
        config.setdefault(key, default)
        value = config[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError('Invalid bounded option: ' + key)
    if not isinstance(config['max_turns'], int) or not isinstance(config['timeout_seconds'], int):
        raise ValueError('Timeout and turns must be integers')
    return config

