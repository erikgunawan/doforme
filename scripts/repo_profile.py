"""Compose reusable repository defaults with explicit per-issue input."""
import json
from pathlib import Path
import subprocess

from repo_policy import SAFE_GIT_PREFIX, build_outputs_checked, config_checked, git_environment, safe_path

PROFILE_PATH = '.doforme/repository.json'
REQUIREMENTS_PATH = '.doforme/requirements.md'
LIMITS = {'timeout_seconds': 180, 'max_turns': 45, 'max_budget_usd': 1.0}
PROFILE_KEYS = {'profile_version', 'requirements', 'test_commands', 'test_runners', 'artifact_paths',
                'build_output_dirs', *LIMITS}
# Folders that build tools and test runners write inside a checkout. Used only to explain
# a stopped snapshot; only the committed profile's build_output_dirs are ever skipped.
KNOWN_BUILD_DIRS = ('build', '.gradle', '.kotlin', 'target', '.build', '.swiftpm', 'DerivedData', '.dart_tool',
                    '__pycache__', '.pytest_cache', '.venv', 'venv', '.tox', 'node_modules', 'coverage')
ISSUE_KEYS = {'issue_ref', 'issue_text', 'requirements', 'edit_paths', 'test_commands', 'artifact_paths', *LIMITS}


def read_json(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
        raise ValueError('JSON input must be a regular, non-symlink file under 1 MB')
    return json_object(path.read_text())


def json_object(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate JSON field: ' + key)
            result[key] = value
        return result
    result = json.loads(text, object_pairs_hook=unique)
    if not isinstance(result, dict):
        raise ValueError('JSON input must be an object')
    return result


def profile_checked(repo, data, *, allow_existing_artifacts=False):
    if not isinstance(data, dict) or set(data) - PROFILE_KEYS:
        raise ValueError('Unknown profile field; issue data, edit scope and authorization do not belong in a repository profile')
    if type(data.get('profile_version')) is not int or data.get('profile_version') != 1:
        raise ValueError('Unsupported repository profile version')
    build_outputs_checked(data.get('build_output_dirs', []))
    defaults = {key: value for key, value in data.items() if key not in ('profile_version', 'build_output_dirs')}
    validated = config_checked(repo, {'issue_ref': 'profile-validation-only', 'issue_text': 'Validate structure only', **defaults},
                               allow_existing_artifacts=allow_existing_artifacts)
    return {key: validated[key] for key in ('requirements', 'test_commands', 'test_runners', 'artifact_paths', *LIMITS)}


def compose(repo, profile, issue, *, allow_existing_artifacts=False):
    if not isinstance(issue, dict) or set(issue) - ISSUE_KEYS:
        raise ValueError('Unknown issue field or authorization flag in input')
    defaults = profile_checked(repo, profile, allow_existing_artifacts=allow_existing_artifacts)
    # Validate the issue independently so limits cannot be bypassed with coercion.
    # Its test commands answer to the repository's runner allowlist, which it cannot change.
    requested = config_checked(repo, {**issue, 'test_runners': defaults['test_runners']},
                               allow_existing_artifacts=allow_existing_artifacts)
    effective = {**defaults, 'issue_ref': requested['issue_ref'], 'issue_text': requested['issue_text'],
                 'edit_paths': requested['edit_paths']}
    for key in ('test_commands', 'artifact_paths'):
        if key in issue:
            effective[key] = requested[key]
    effective['requirements'] = list(dict.fromkeys([*defaults['requirements'], *requested['requirements']]))
    for key in LIMITS:
        if key in issue:
            if requested[key] > defaults[key]:
                raise ValueError('Issue cannot increase repository limit: ' + key)
            effective[key] = requested[key]
    return config_checked(repo, effective, allow_existing_artifacts=allow_existing_artifacts)


def load(repo, issue_path, profile_path=None, *, allow_existing_artifacts=False):
    issue = read_json(issue_path)
    if profile_path is None:
        if 'test_runners' in issue:
            raise ValueError('test_runners belong in the repository profile (.doforme/repository.json)')
        return issue  # Legacy complete run-config input remains supported.
    repo = Path(repo).resolve()
    relative = Path(profile_path)
    if relative.is_absolute():
        try:
            relative = relative.relative_to(repo)
        except ValueError:
            raise ValueError('Repository profile must be inside the selected repository') from None
    profile = read_json(safe_path(repo, str(relative)))
    effective = compose(repo, profile, issue, allow_existing_artifacts=allow_existing_artifacts)
    protected = {relative.as_posix()}
    issue_file = Path(issue_path).resolve()
    if issue_file.is_relative_to(repo):
        protected.add(issue_file.relative_to(repo).as_posix())
    if protected & set(effective['edit_paths'] + effective['artifact_paths']):
        raise ValueError('Active profile and issue input must remain read-only')
    return effective


def committed_build_outputs(repo):
    """Build output folders named by the profile committed at HEAD, never by the working tree."""
    result = subprocess.run([*SAFE_GIT_PREFIX, 'show', 'HEAD:' + PROFILE_PATH], cwd=repo, env=git_environment(),
                            capture_output=True, text=True)
    if result.returncode or len(result.stdout) > 1_000_000:
        return []
    try:
        data = json_object(result.stdout)
    except ValueError:
        return []  # An unreadable profile skips nothing; profile checks report it elsewhere.
    return build_outputs_checked(data.get('build_output_dirs', []))


def build_dir_hint(repo, relative, committed):
    """Explain a path in a build folder that the committed profile does not skip; empty when none."""
    parts = Path(relative).parts
    saved = []
    try:
        saved = build_outputs_checked(read_json(Path(repo) / PROFILE_PATH).get('build_output_dirs', []))
    except (ValueError, OSError, AttributeError):
        pass
    for index, part in enumerate(parts[:-1] if len(parts) > 1 else parts):
        folder = '/'.join(parts[:index + 1])
        if folder in committed or part in committed:
            continue
        if folder in saved or part in saved:
            return ('; ' + folder + ' is in build_output_dirs in ' + PROFILE_PATH +
                    ' but that file is not committed yet: commit it, because only the committed profile is read')
        if part in KNOWN_BUILD_DIRS:
            return ('; ' + folder + ' looks like build output: add "' + part + '" to build_output_dirs in ' +
                    PROFILE_PATH + ' and commit that file, because only the committed profile is read')
    return ''
