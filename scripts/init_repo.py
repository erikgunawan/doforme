"""Inspect repository onboarding; create two draft files only with --write."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

from repo_policy import (DEFAULT_TEST_RUNNERS, SAFE_GIT_PREFIX, api_check_command, api_dump_files, build_warm_up,
                         git_environment, offline_warm_up, safe_path)
from repo_profile import LIMITS, PROFILE_PATH, REQUIREMENTS_PATH, profile_checked, read_json

REQUIREMENTS_DRAFT = '''# Requirement sources and acceptance criteria — UNCONFIRMED DRAFT

This generated document is a template, not a business requirement or approval.
Do not claim verified_for_scope until an owner supplies the actual evidence.

## Source registry

| Source ID | Origin / exact locator | Version / updated time | Supplied content | Owner applicability confirmation |
| --- | --- | --- | --- | --- |
| S1 | unknown | unknown | not supplied | unconfirmed |

## Requirements and acceptance criteria

| Requirement ID | Explicit statement / scope / exceptions | Source reference | AC condition and observable outcome | Confirmation reference |
| --- | --- | --- | --- | --- |
| R1 | unknown | S1 (unverified) | unknown | unconfirmed |

## Conflicts and missing information

- Real business source content and scope confirmation are missing.
- Acceptance criteria require explicit owner confirmation.
- A document/Jira/Figma link alone is not readable verified content.
- Visual Figma requirements need appropriate evidence; no visual pass is implied.

Business acceptance: not_evaluated. Resolution: not_established.
'''
MARKERS = {
    'python': ('pyproject.toml', 'requirements.txt', 'pytest.ini', 'setup.cfg', 'tox.ini'),
    'node': ('package.json',), 'go': ('go.mod',), 'rust': ('Cargo.toml',),
    'jvm': ('pom.xml', 'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts'),
    'swift': ('Package.swift',), 'dart': ('pubspec.yaml',),
}
# Suggestions only: a runner or folder named here still needs the owner's review in setup.
# Build tools that write inside the repository need those folders in build_output_dirs,
# otherwise Fix and Test stop on an unexpected change.
BUILD_HINTS = {
    'gradle': {'runners': ['./gradlew'], 'build_output_dirs': ['build', '.gradle', '.kotlin'],
               'example': './gradlew test --rerun --offline --no-daemon'},
    'maven': {'runners': ['./mvnw'], 'build_output_dirs': ['target'], 'example': './mvnw -o test'},
    'swift': {'runners': ['swift test'], 'build_output_dirs': ['.build', '.swiftpm'], 'example': 'swift test'},
    'xcode': {'runners': ['xcodebuild test'], 'build_output_dirs': ['DerivedData', 'build'],
              'example': 'xcodebuild test -scheme <Scheme> -destination "platform=iOS Simulator,name=<device>" '
                         '-derivedDataPath DerivedData'},
    'rust': {'runners': ['cargo test'], 'build_output_dirs': ['target'], 'example': 'cargo test'},
    'go': {'runners': ['go test'], 'build_output_dirs': [], 'example': 'go test ./...'},
    'flutter': {'runners': ['flutter test'], 'build_output_dirs': ['.dart_tool', 'build'],
                'example': 'flutter test'},
    'dart': {'runners': ['dart test'], 'build_output_dirs': ['.dart_tool'], 'example': 'dart test'},
    # Test runs write caches into the checkout, and a virtual environment there holds symlinks.
    'python': {'runners': ['python3 -m pytest'], 'build_output_dirs': ['__pycache__', '.pytest_cache'],
               'example': 'python3 -m pytest tests -q'},
    # node_modules holds symlinks and many files; a test that imports built output needs the build too.
    'node': {'runners': ['node --test'], 'build_output_dirs': ['node_modules', 'coverage'],
             'example': 'node --test'},
}
NODE_TOOLS = ('vitest', 'jest', 'mocha', 'ava', 'tap', 'uvu')
NODE_NOTE = ('npm test, npm run and npx are refused: run the test tool itself, for example ./node_modules/.bin/vitest '
             'run, node --test, pnpm exec or yarn exec. Install dependencies before the run. When tests import built '
             'output, add the build command as a test command and its output folder to build_output_dirs')

OFFLINE_NOTE = ('The example keeps the build tool offline, so a stage never downloads. Run each warm_up command '
                'once with network access before the first run, and again after dependencies change: an offline run '
                'whose dependencies are not in the local cache stops as a setup problem, not a test failure')

COMPILED = ('gradle', 'maven', 'swift', 'xcode', 'rust', 'go', 'flutter', 'dart')
# A Gradle build with several included projects compiles and tests more than one module in a Fix,
# which can pass 600 s; it gets a longer suggestion, still below repo_policy.STAGE_SECONDS_MAX.
GRADLE_MULTI_MODULE_SECONDS = 1200
GRADLE_INCLUDE = re.compile(r'^\s*include(?!\w)\s*(?:\(([^)]*)\)|([^\n]*))', re.M)
GRADLE_MULTI_MODULE_NOTE = ('This Gradle build includes several projects, so the suggested stage time is %d seconds: '
                            'a Fix may compile and test more than one module. The worker\'s shell timeout is the same, '
                            'so name the module task in each test command (for example :core:test) to keep runs short'
                            % GRADLE_MULTI_MODULE_SECONDS)


# A Swift package with remote dependencies fetches and compiles them too, and an Xcode test run
# builds the app and its tests and boots a simulator; both get the longer suggestion.
SWIFT_DEPENDENCY_SECONDS = 1200
XCODE_SECONDS = 1200
SWIFT_REMOTE_DEPENDENCY = re.compile(r'\.package\s*\(\s*(?:name\s*:\s*"[^"]*"\s*,\s*)?(?:url|id)\s*:')
SWIFT_NOTE = ('Name a test target or case with --filter (for example swift test --filter ParserTests) to keep each '
              'run short: Fix runs the tests before and after its change')
SWIFT_DEPENDENCY_NOTE = ('This package declares remote dependencies, so the suggested stage time is %d seconds: a stage '
                         'may fetch and compile them. The worker\'s shell timeout is the same'
                         % SWIFT_DEPENDENCY_SECONDS)
SWIFT_RESOLVED_NOTE = ('Package.resolved is not committed: swift test writes it, which counts as a change. Run swift '
                       'package resolve and commit Package.resolved before the first run')
XCODE_NOTE = ('An Xcode test run builds the app and its tests and boots a simulator, so the suggested stage time is '
              '%d seconds. The worker\'s shell timeout is the same, so name a test with -only-testing:<Target>/<Class> '
              'to keep each run short. Replace <device> with a simulator from xcrun simctl list devices available'
              % XCODE_SECONDS)
BUILD_FIRST_NOTE = ('Run each warm_up command once before the first run, and again after dependencies change: it '
                    'fetches and compiles the dependencies and the tests, so a stage spends its time on the change')
XCODE_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._+-]{0,79}')


def swift_remote_dependencies(repo):
    """Whether Package.swift declares a dependency fetched by URL or registry id."""
    path = repo / 'Package.swift'
    if not path.is_file() or path.is_symlink():
        return False
    try:
        text = path.read_text(errors='replace')[:200_000]
    except OSError:
        return False
    text = re.sub(r'//[^\n]*|/\*.*?\*/', '', text, flags=re.S)
    return bool(SWIFT_REMOTE_DEPENDENCY.search(text))


def xcode_layout(repo):
    """The -workspace or -project option and the shared schemes of the repository's Xcode build.

    One top-level workspace (CocoaPods writes one beside the project) is used before the project;
    with several and no single choice, no container is named. Schemes are the shared ones the
    repository commits; schemes only one person's Xcode keeps are not in the checkout."""
    entries = [path for path in sorted(repo.iterdir())[:500]
               if path.suffix in ('.xcodeproj', '.xcworkspace') and path.is_dir() and not path.is_symlink()
               and XCODE_NAME.fullmatch(path.name)]
    workspaces = [path for path in entries if path.suffix == '.xcworkspace']
    projects = [path for path in entries if path.suffix == '.xcodeproj']
    if len(workspaces) == 1:
        container, places = ['-workspace', workspaces[0].name], [workspaces[0], *projects]
    elif not workspaces and len(projects) == 1:
        container, places = ['-project', projects[0].name], projects
    else:
        container, places = [], entries
    schemes = []
    for place in places:
        folder = place / 'xcshareddata' / 'xcschemes'
        if not folder.is_dir() or folder.is_symlink():
            continue
        for scheme in sorted(folder.iterdir())[:100]:
            name = scheme.name.removesuffix('.xcscheme')
            if (scheme.suffix == '.xcscheme' and scheme.is_file() and not scheme.is_symlink()
                    and XCODE_NAME.fullmatch(name) and name not in schemes):
                schemes.append(name)
    return container, [path.name for path in entries], schemes


def xcode_example(container, schemes):
    scheme = schemes[0] if len(schemes) == 1 else '<Scheme>'
    return shlex.join(['xcodebuild', 'test', *container, '-scheme', scheme, '-destination',
                       'platform=iOS Simulator,name=<device>', '-derivedDataPath', 'DerivedData'])


def gradle_projects(repo):
    """How many projects the Gradle settings file includes; 0 when it cannot be read."""
    for name in ('settings.gradle.kts', 'settings.gradle'):
        path = repo / name
        if path.is_file() and not path.is_symlink():
            try:
                text = path.read_text(errors='replace')[:200_000]
            except OSError:
                return 0
            text = re.sub(r'//[^\n]*|/\*.*?\*/', '', text, flags=re.S)
            projects = set()
            for match in GRADLE_INCLUDE.finditer(text):
                projects.update(re.findall(r'["\']([^"\'\s]+)["\']', match.group(1) or match.group(2) or ''))
            return len(projects)
    return 0


def build_hints(repo, markers, tracked=()):
    """Suggest runners and output folders; drop a folder name that holds tracked files."""
    names = {item['path'] for item in markers}
    tracked_dirs = {part for path in tracked for part in path.split('/')[:-1]}
    found = []
    if names & {'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts'}:
        found.append('gradle')
    if 'pom.xml' in names:
        found.append('maven')
    if 'Package.swift' in names:
        found.append('swift')
    if any(path.suffix in ('.xcodeproj', '.xcworkspace') and path.is_dir() and not path.is_symlink()
           for path in sorted(repo.iterdir())[:500]):
        found.append('xcode')
    if 'Cargo.toml' in names:
        found.append('rust')
    if 'go.mod' in names:
        found.append('go')
    if 'pubspec.yaml' in names:
        try:
            pubspec = (repo / 'pubspec.yaml').read_text(errors='replace')[:200_000]
        except OSError:
            pubspec = ''
        found.append('flutter' if re.search(r'^\s+sdk:\s*flutter\s*$', pubspec, re.M) else 'dart')
    if names & set(MARKERS['python']):
        found.append('python')
    if 'package.json' in names:
        found.append('node')
    hints = []
    for kind in found:
        hint = {'tool': kind, **BUILD_HINTS[kind]}
        if kind in COMPILED:
            # Every compile and test run costs tokens; Fix ran out of a $1 cap on a Kotlin fix.
            hint['max_budget_usd'] = 3.0
            # A first compile plus a test run can pass the 180 s default; 600 s fits one module.
            hint['timeout_seconds'] = 600
        if kind == 'swift':
            hint['notes'] = [SWIFT_NOTE]
            if swift_remote_dependencies(repo):
                hint['timeout_seconds'] = SWIFT_DEPENDENCY_SECONDS
                hint['notes'].append(SWIFT_DEPENDENCY_NOTE)
                if 'Package.resolved' not in tracked:
                    hint['notes'].append(SWIFT_RESOLVED_NOTE)
        if kind == 'xcode':
            container, found_entries, schemes = xcode_layout(repo)
            hint['timeout_seconds'] = XCODE_SECONDS
            hint['example'] = xcode_example(container, schemes)
            hint['notes'] = [XCODE_NOTE]
            if not container:
                hint['containers'] = found_entries[:20]
                hint['notes'].append('Several Xcode projects or workspaces were found: add -workspace or -project '
                                     'with the one that holds the tests')
            if len(schemes) != 1:
                hint['schemes'] = schemes[:20]
                hint['notes'].append('Replace <Scheme> with the scheme that runs the tests' if schemes else
                                     'No shared scheme is committed: mark the test scheme Shared in Xcode and commit '
                                     'it, or list the schemes with xcodebuild -list on the Mac')
        if kind == 'gradle' and gradle_projects(repo) >= 2:
            hint['timeout_seconds'] = GRADLE_MULTI_MODULE_SECONDS
            hint['notes'] = [GRADLE_MULTI_MODULE_NOTE]
        if kind == 'gradle' and not (repo / 'gradlew').is_file():
            hint['runners'] = ['gradle']
            hint['example'] = 'gradle test --rerun --offline --no-daemon'
        if kind == 'maven' and not (repo / 'mvnw').is_file():
            hint['runners'] = ['mvn']
            hint['example'] = 'mvn -o test'
        if kind == 'python':
            hint = {**hint, 'build_output_dirs': list(hint['build_output_dirs'])}
            for folder in ('.venv', 'venv', '.tox'):
                if (repo / folder).is_dir() and not (repo / folder).is_symlink():
                    hint['build_output_dirs'].append(folder)
            if (repo / '.venv/bin/python').exists():
                hint['runners'] = ['.venv/bin/python -m pytest']
                hint['example'] = '.venv/bin/python -m pytest tests -q'
        if kind == 'node':
            hint['notes'] = [NODE_NOTE]
            try:
                manifest = read_json(repo / 'package.json')
                declared = {**(manifest.get('dependencies') or {}), **(manifest.get('devDependencies') or {})}
            except (ValueError, OSError, AttributeError, TypeError):
                declared = {}
            tools = [tool for tool in NODE_TOOLS if tool in declared]
            if tools:
                hint['runners'] = ['./node_modules/.bin/' + tools[0]]
                hint['example'] = './node_modules/.bin/' + tools[0] + (' run' if tools[0] == 'vitest' else '')
        if kind == 'gradle':
            dumps = api_dump_files(tracked)
            if dumps:
                # Public API added or changed must update these files, or apiCheck fails in CI.
                hint['api_dumps'] = dumps[:20]
                hint['api_check'] = api_check_command(dumps, hint['runners'][0])
        examples = [hint['example'], *([hint['api_check']] if 'api_check' in hint else [])]
        offline = [warm for warm in map(offline_warm_up, examples) if warm]
        built = [warm for warm in map(build_warm_up, examples) if warm]
        if offline or built:
            hint['warm_up'] = list(dict.fromkeys([*offline, *built]))
            hint['notes'] = [*hint.get('notes', []), *([OFFLINE_NOTE] if offline else []),
                             *([BUILD_FIRST_NOTE] if built else [])]
        kept = [name for name in hint['build_output_dirs'] if name not in tracked_dirs]
        if len(kept) != len(hint['build_output_dirs']):
            hint['tracked_dirs_left_out'] = [name for name in hint['build_output_dirs'] if name in tracked_dirs]
            hint['build_output_dirs'] = kept
        hints.append(hint)
    return hints


def repository_root(repo):
    raw = Path(repo).absolute()
    if any(path.is_symlink() for path in (raw, *raw.parents)):
        raise ValueError('Repository path must not contain symlinks')
    repo = raw.resolve()
    if not repo.is_dir():
        raise ValueError('Repository directory is unavailable')
    result = subprocess.run([*SAFE_GIT_PREFIX, 'rev-parse', '--show-toplevel'], cwd=repo,
                            env=git_environment(), capture_output=True, text=True)
    if result.returncode or Path(result.stdout.strip()).resolve() != repo:
        raise ValueError('Run init at the selected Git repository root; no Git init or parent expansion is performed')
    return repo


def build_tool_choice(hints):
    """When more than one build tool can run the tests, the owner picks one: they can run on different platforms,
    and the first suggestion is no better a guess than the others."""
    tools = [hint['tool'] for hint in hints]
    if len(tools) < 2:
        return None
    message = ('This repository has more than one build tool that can run its tests (' + ', '.join(tools) + '). '
               'Ask the owner which one runs the tests for this issue before proposing a test command')
    if 'swift' in tools and 'xcode' in tools:
        message += ('; swift test runs the Swift package tests on the Mac (macOS) or on Linux, xcodebuild test runs '
                    'the Xcode scheme on the destination it names, such as an iOS Simulator')
    return {'tools': tools, 'examples': {hint['tool']: hint['example'] for hint in hints}, 'message': message}


def inspection(repo):
    repo = repository_root(repo)
    def query(*args):
        return subprocess.check_output([*SAFE_GIT_PREFIX, *args], cwd=repo, env=git_environment(), text=True).strip()
    markers = []
    scripts = []
    notes = []
    for kind, paths in MARKERS.items():
        for name in paths:
            path = safe_path(repo, name)
            if not path.is_file():
                continue
            markers.append({'kind': kind, 'path': name, 'basis': 'file presence only'})
            if name == 'package.json':
                try:
                    manifest = read_json(path)
                    declared = manifest.get('scripts', {})
                    if not isinstance(declared, dict) or len(declared) > 200:
                        raise ValueError('Invalid/bounded package script metadata')
                    scripts = [name for name in sorted(declared) if re.fullmatch(r'[A-Za-z0-9_.:-]{1,80}', name)]
                except ValueError:
                    notes.append('package.json could not be inspected; review it manually')
    profile_file = safe_path(repo, PROFILE_PATH)
    requirement_file = safe_path(repo, REQUIREMENTS_PATH)
    profile_status = 'not_created'
    if profile_file.exists():
        try:
            profile_checked(repo, read_json(profile_file))
            profile_status = 'structurally_valid'
        except ValueError:
            profile_status = 'needs_manual_review'
    head = subprocess.run([*SAFE_GIT_PREFIX, 'rev-parse', 'HEAD'], cwd=repo, env=git_environment(), capture_output=True, text=True)
    hints = build_hints(repo, markers, query('ls-files', '-z').split('\0'))
    choice = build_tool_choice(hints)
    return {**({'build_tool_choice': choice} if choice else {}), 'contract_version': 1, 'repository': str(repo), 'revision': head.stdout.strip() if head.returncode == 0 else 'unknown',
            'worktree_clean': not bool(query('status', '--porcelain')),
            'tooling_markers': markers, 'declared_package_scripts': scripts,
            'build_tool_suggestions': hints,
            'tooling_detection_is_authorization': False, 'profile_status': profile_status,
            'profile_path': PROFILE_PATH, 'requirements_template_exists': requirement_file.is_file(),
            'planned_paths': [PROFILE_PATH, REQUIREMENTS_PATH], 'created_paths': [],
            'execution': 'not_run', 'ready_for_fix': False,
            'business_acceptance': 'not_evaluated', 'remote_actions': 'none', 'notes': notes,
            'next_steps': ['Supply real source excerpts and owner-confirmed ACs',
                           'Review direct test commands; detection does not approve package scripts',
                           'Provide a separate issue input with exact issue-specific edit paths',
                           'Review/commit setup files before starting a clean-tree workflow']}


def initialize(repo, write=False):
    report = inspection(repo)
    repo = Path(report['repository'])
    paths = [safe_path(repo, name) for name in report['planned_paths']]
    report['status'] = 'inspection_only'
    if not write:
        return report
    present = [path.exists() for path in paths]
    if all(present):
        if not all(path.is_file() for path in paths):
            raise ValueError('Existing onboarding paths are not regular files; left unchanged')
        report['status'] = 'already_initialized'
        return report  # Never overwrite, even if existing profile requires review.
    if any(present):
        raise ValueError('Existing onboarding files left unchanged; partial setup requires manual review')
    profile = {'profile_version': 1, 'requirements': [REQUIREMENTS_PATH],
               'test_commands': [], 'test_runners': list(DEFAULT_TEST_RUNNERS), 'artifact_paths': [], **LIMITS}
    contents = [json.dumps(profile, indent=2) + '\n', REQUIREMENTS_DRAFT]
    paths[0].parent.mkdir(mode=0o700, exist_ok=True)
    # Exclusive creation protects existing user files; disclose partial creation on a race/failure.
    for path, content in zip(paths, contents):
        try:
            safe_path(repo, path.relative_to(repo).as_posix())
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            report['created_paths'].append(path.relative_to(repo).as_posix())
            with os.fdopen(descriptor, 'w') as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as error:
            raise ValueError('Setup stopped; created paths retained for manual review: ' +
                             json.dumps(report['created_paths'])) from error
    created = report['created_paths']
    report = inspection(repo)
    report.update(status='draft_created', created_paths=created)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(initialize(args.repo, args.write), indent=2))
        return 0
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
