"""Guided local proposals and issue-addressed runs. Preview first; no remote writes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from init_repo import inspection, repository_root
import plugin_version
import pr_branch
from repo_policy import (DEFAULT_TEST_RUNNERS, EARLIER_REVIEW_LIMIT, SAFE_GIT_PREFIX, api_dump_files, base_facts, build_outputs_checked, changed_names, config_checked,
                         git, git_environment, rerun_checked, safe_path, test_command_checked, unrun_test_files,
                         warm_up_commands)
from repo_profile import LIMITS, PROFILE_PATH, REQUIREMENTS_PATH, compose, read_json
from test_probe import probe, static_notes
from run_workflow import (PLUGIN, ORDER, LIMIT_NAMES, accepted_fix_result, compact, pipeline, plan_commands, policy_digest,
                          snapshot, status_checkpoint, checkpoint_results_checked, advance_reason, stopped_fix_checked)
from workflow_state import Checkpoints, atomic_text, digest, write_json


def proposal_json(text):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('Duplicate proposal field: ' + key)
            result[key] = value
        return result
    return json.loads(text, object_pairs_hook=unique)


def checked_text(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 100_000:
        raise ValueError('Expected a regular text source under 100 KB')
    return path.read_text(encoding='utf-8')


def no_symlinks(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Storage path must not contain symlinks')
    return path


def storage(repo, root=None):
    root = no_symlinks(root or Path.home() / '.local/state/doforme')
    for target in (repo, PLUGIN):
        if root.resolve().is_relative_to(target) or target.is_relative_to(root.resolve()):
            raise ValueError('Report storage must be outside project and plugin')
    return root / hashlib.sha256(str(repo).encode()).hexdigest()[:24]


def github_repo(repo):
    remote = git(repo, 'remote', 'get-url', 'origin')
    found = re.fullmatch(r'(?:git@github\.com:|https://github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?', remote)
    if not found:
        raise ValueError('Use a local issue file or configure an unambiguous GitHub origin')
    return found.group(1)


def issue_source(repo, selector):
    if not isinstance(selector, str) or not selector or len(selector) > 300:
        raise ValueError('Select an issue ID, exact local file, #number, or GitHub issue URL')
    if re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*-\d+', selector):
        folder = safe_path(repo, 'docs/bugs')
        matches = sorted(p for p in folder.glob(selector + '*.md')
                         if re.match(re.escape(selector) + r'(?:[-_.]|$)', p.name))
        if len(matches) != 1:
            raise ValueError('Issue ID must match exactly one docs/bugs file; choose its exact path')
        path = safe_path(repo, matches[0].relative_to(repo).as_posix())
    elif re.fullmatch(r'#[1-9][0-9]*', selector) or selector.startswith('https://github.com/'):
        origin = github_repo(repo)
        if selector.startswith('#'):
            number = selector[1:]
        else:
            found = re.fullmatch(r'https://github\.com/([\w.-]+/[\w.-]+)/issues/([1-9][0-9]*)', selector)
            if not found or found.group(1).lower() != origin.lower():
                raise ValueError('GitHub issue must belong to this checkout origin')
            number = found.group(2)
        # Fixed GitHub GET; no shell, issue creation, comments, or notification.
        result = subprocess.run(['gh', 'api', '--hostname', 'github.com',
                                 'repos/' + origin + '/issues/' + number],
                                capture_output=True, text=True, timeout=20, env=os.environ.copy())
        if result.returncode or len(result.stdout) > 200_000:
            raise ValueError('Cannot read GitHub issue; check access or supply a local issue file')
        data = json.loads(result.stdout)
        if 'pull_request' in data or data.get('number') != int(number):
            raise ValueError('The selected item is not the expected GitHub issue')
        text = str(data.get('title', '')) + '\n\n' + str(data.get('body') or '')
        if len(text) > 100_000:
            raise ValueError('Issue exceeds 100 KB')
        url = 'https://github.com/' + origin + '/issues/' + number
        state = data.get('state') if data.get('state') in ('open', 'closed') else 'unknown'
        return {'identity': url, 'text': text, 'local_path': None, 'untrusted': True, 'state': state}
    else:
        path = safe_path(repo, selector)
    return {'identity': path.relative_to(repo).as_posix(), 'text': checked_text(path),
            'local_path': path.relative_to(repo).as_posix(), 'untrusted': True}


def discover(repo):
    report = inspection(repo)
    issues = []
    folder = safe_path(repo, 'docs/bugs')
    for p in sorted(folder.glob('*.md'))[:100]:
        if p.is_file() and not p.is_symlink():
            issues.append(p.relative_to(repo).as_posix())
    sources = []
    for name in ('docs/rules', 'docs/requirements'):
        for p in sorted(safe_path(repo, name).glob('*.md'))[:100]:
            if p.is_file() and not p.is_symlink():
                sources.append(p.relative_to(repo).as_posix())
    candidates = []
    for path, command in [('tests/run-node.js', 'node tests/run-node.js')]:
        if safe_path(repo, path).is_file():
            candidates.append({'command': command, 'review_required': True})
    return {'status': 'inspection_only', 'repository': str(repo), 'onboarding': report,
            'issue_candidates': issues, 'requirement_candidates': sources,
            'test_candidates': candidates, 'next_action': 'Review sources and test code, then preview setup',
            'created_paths': [], 'execution': 'not_run'}


def repo_doctor(repo):
    """Repository checks need no selected ticket or network/model execution."""
    report = discover(repo)
    info = report['onboarding']
    findings = []
    if not info['worktree_clean']:
        findings.append({'check': 'worktree', 'message': 'Review uncommitted files before a clean-tree run'})
    if info['profile_status'] != 'structurally_valid':
        findings.append({'check': 'profile', 'message': 'Use guided init to prepare or review the repository profile'})
    else:
        profile = read_json(safe_path(repo, PROFILE_PATH))
        if not profile.get('requirements'):
            findings.append({'check': 'requirements', 'message': 'Choose actual requirement sources in guided setup'})
        for name in profile.get('requirements', []):
            text = checked_text(safe_path(repo, name))
            if not text.strip() or 'UNCONFIRMED DRAFT' in text:
                findings.append({'check': 'requirements', 'path': name,
                                 'message': 'This source is an empty or unconfirmed draft; confirm applicable AC in guided setup'})
        if not profile.get('test_commands'):
            findings.append({'check': 'test_commands',
                             'message': 'Review the candidate test runner before proposing a command'})
    return {'status': 'repository_checked', 'repository': str(repo),
            'scope': 'repository_only', 'issue_required': False,
            'worktree_clean': info['worktree_clean'], 'profile_status': info['profile_status'],
            'findings': findings, 'test_candidates': report['test_candidates'],
            'requirements_authority': 'not_evaluated', 'execution': 'not_run',
            'created_paths': [], 'plugin': installed_plugin(),
            'next_action': '/doforme:init' if findings else 'Choose an issue to analyze'}


def installed_plugin():
    """Local version facts for doctor; no network and no Git calls."""
    try:
        info = plugin_version.installed(details=False)
    except (OSError, ValueError, KeyError, TypeError):
        return {'version': 'unknown', 'source': 'unknown'}
    return {key: info[key] for key in ('runtime', 'version', 'source') if key in info}


def display_title(text):
    return ' '.join(''.join(c for c in str(text) if c >= ' ' and c != '\x7f').split())[:200]


def one_issue(repo, selector):
    """Read one named issue, open or closed, the same way prepare reads it."""
    source = issue_source(repo, selector)
    lines = source['text'].splitlines()
    title = display_title(lines[0].lstrip('# ')) if lines else display_title(source['identity'])
    if source['local_path'] is None:
        number = source['identity'].rsplit('/', 1)[-1]
        item = {'selector': '#' + number, 'source': 'github', 'label': 'GitHub #' + number + ' — ' + title,
                'url': source['identity'], 'state': source['state'], 'untrusted': True}
    else:
        item = {'selector': source['local_path'], 'source': 'local', 'label': 'Lokal — ' + title,
                'path': source['local_path'], 'untrusted': True}
    return {'status': 'issue_found', 'source': item['source'], 'issues': [item],
            'issue_text': source['text'], 'execution': 'not_run',
            'next_action': 'Use this issue for setup and prepare' +
                           ('; it is closed, which prepare still accepts' if item.get('state') == 'closed' else '')}


def list_issues(repo, source='auto', selector=None):
    """Choose a visible issue source. A failed GitHub read never silently changes it."""
    if selector is not None:
        return one_issue(repo, selector)
    if source not in ('auto', 'github', 'local'):
        raise ValueError('Choose github or local issue discovery')
    origin = None
    if source != 'local':
        try:
            origin = github_repo(repo)
        except (ValueError, subprocess.SubprocessError):
            if source == 'github':
                return {'status': 'github_unavailable', 'source': 'github', 'issues': [],
                        'next_action': 'Supply a GitHub origin or explicitly choose local tickets'}
    if origin:
        try:
            response = subprocess.run(['gh', 'api', '--hostname', 'github.com',
                                       'repos/' + origin + '/issues?state=open&per_page=30'],
                                      capture_output=True, text=True, timeout=20)
            unavailable = response.returncode or len(response.stdout) > 2_000_000
        except (OSError, subprocess.TimeoutExpired):
            unavailable = True
        if unavailable:
            return {'status': 'github_unavailable', 'source': 'github', 'repository': origin, 'issues': [],
                    'next_action': 'Check gh access or explicitly choose local tickets; no local fallback was selected'}
        data = json.loads(response.stdout)
        if not isinstance(data, list):
            raise ValueError('Unexpected GitHub issue list')
        issues = []
        for item in data:
            if not isinstance(item, dict) or 'pull_request' in item:
                continue
            number = item.get('number')
            if type(number) is not int or number < 1:
                raise ValueError('Invalid GitHub issue number')
            title = display_title(item.get('title', ''))
            issues.append({'selector': '#' + str(number), 'source': 'github',
                           'label': 'GitHub #' + str(number) + ' — ' + title,
                           'url': 'https://github.com/' + origin + '/issues/' + str(number),
                           'untrusted': True})
        status = 'issues_found' if issues else 'no_issues_in_page' if data else 'no_open_issues'
        return {'status': status, 'source': 'github',
                'repository': origin, 'issues': issues, 'limit': 30, 'more_items_possible': len(data) == 30,
                'execution': 'not_run',
                'next_action': 'Choose a GitHub issue, supply its URL, or explicitly choose local tickets. '
                               'This list holds open issues only; read a closed issue with '
                               'issues --issue \'#<number>\''}
    issues = []
    for name in discover(repo)['issue_candidates']:
        path = safe_path(repo, name)
        if path.stem.upper() == 'TEMPLATE':
            continue
        lines = checked_text(path).splitlines()
        title = next((line.lstrip('# ').strip() for line in lines if line.startswith('# ')), path.stem)
        issues.append({'selector': name, 'source': 'local', 'label': 'Lokal — ' + display_title(title),
                       'path': name, 'untrusted': True})
    return {'status': 'issues_found' if issues else 'no_local_issues', 'source': 'local',
            'issues': issues, 'execution': 'not_run',
            'next_action': 'Choose a local ticket; local tickets are not automatically linked to GitHub issues'}


def list_sessions(repo, root=None):
    """List saved run identities without requesting an issue or contacting GitHub."""
    base = storage(repo, root)
    sessions = []
    for active_path in sorted(base.glob('*/active.json'))[:100]:
        no_symlinks(active_path)
        active = read_json(active_path)
        if set(active) != {'session'} or not re.fullmatch(r'session-[1-9][0-9]{0,5}', str(active['session'])):
            raise ValueError('Invalid active session pointer')
        folder = active_path.parent / active['session']
        no_symlinks(folder)
        saved = read_json(folder / 'session.json')
        content = dict(saved)
        expected = content.pop('digest', None)
        if digest(content) != expected or saved.get('repository') != str(repo) or saved.get('folder') != str(folder):
            raise ValueError('Saved session identity/content changed')
        identity = saved['config']['issue_ref']
        kind = 'github' if identity.startswith('https://github.com/') else 'local'
        lines = saved['config']['issue_text'].splitlines()
        title = display_title(lines[0].lstrip('# ')) if lines else display_title(identity)
        prefix = 'GitHub #' + identity.rsplit('/', 1)[-1] if kind == 'github' else 'Lokal'
        sessions.append({'selector': identity, 'source': kind, 'folder': str(folder),
                         'label': prefix + ' — ' + title,
                         'freshness': 'not_checked_until_selected'})
    return {'status': 'saved_sessions' if sessions else 'no_saved_sessions', 'sessions': sessions,
            'execution': 'not_run', 'created_paths': [],
            'next_action': 'Choose a saved run' if sessions else 'No saved run yet; offer issue selection for analysis'}


def fingerprints(repo, requirements):
    return {name: hashlib.sha256(checked_text(safe_path(repo, name)).encode()).hexdigest()
            for name in requirements}


def other_build_tools(repo, commands):
    """Build tools inspect found that none of the reviewed commands uses, when the commands use one of them.

    A repository with a Swift package and an Xcode project can run its tests with swift test (on the Mac) or
    with xcodebuild (on an iOS Simulator); the preview names the one left out so the owner sees the choice."""
    used, unused = [], []
    for hint in inspection(repo)['build_tool_suggestions']:
        uses = False
        for command in commands:
            try:
                test_command_checked(command, hint['runners'])
                uses = True
                break
            except ValueError:
                continue
        (used if uses else unused).append(hint)
    if not used:
        return []
    return [{'tool': hint['tool'], 'example': hint['example'],
             'note': 'None of the test commands uses ' + hint['tool'] + ', which this repository also has; ask the '
                     'owner whether it, and not ' + ', '.join(item['tool'] for item in used) + ', should run the tests'}
            for hint in unused]


def build_suggestions(repo, data, profile):
    """Fill in what inspect suggests for the build tool a reviewed test command uses.

    Only values the owner did not give and the profile still holds at the plain default
    are filled in; the setup preview shows each one before anything is written."""
    commands = data.get('test_commands')
    if not isinstance(commands, list) or not all(isinstance(command, str) for command in commands):
        return {}
    hints = []
    for hint in inspection(repo)['build_tool_suggestions']:
        for command in commands:
            try:
                test_command_checked(command, hint['runners'])
            except ValueError:
                continue
            hints.append(hint)
            break
    result = {}
    runners = list(profile.get('test_runners') or DEFAULT_TEST_RUNNERS)
    if 'test_runners' not in data:
        missing = []
        for command in commands:
            try:
                test_command_checked(command, runners)
                continue
            except ValueError:
                pass
            for hint in hints:
                try:
                    test_command_checked(command, hint['runners'])
                except ValueError:
                    continue
                missing.extend(runner for runner in hint['runners'] if runner not in runners + missing)
                break
        if missing:
            result['test_runners'] = runners + missing
    if 'build_output_dirs' not in data and not profile.get('build_output_dirs'):
        folders = list(dict.fromkeys(name for hint in hints for name in hint['build_output_dirs']))
        if folders:
            result['build_output_dirs'] = folders
    for key in ('timeout_seconds', 'max_budget_usd'):
        values = [hint[key] for hint in hints if key in hint]
        if key not in data and values and profile.get(key, LIMITS[key]) == LIMITS[key] and max(values) != LIMITS[key]:
            result[key] = max(values)
    return result


def setup(repo, data, confirm=None):
    if (not isinstance(data, dict) or not {'requirements_text', 'test_commands'} <= set(data)
            or set(data) - {'requirements_text', 'test_commands', 'test_runners', 'build_output_dirs', *LIMITS}):
        raise ValueError('Setup needs requirements_text, reviewed test_commands and optional reviewed '
                         'test_runners, build_output_dirs, timeout_seconds, max_turns and max_budget_usd')
    text = data['requirements_text']
    if not isinstance(text, str) or not text.strip() or len(text) > 100_000:
        raise ValueError('Supply bounded actual requirement excerpts; do not invent confirmation')
    profile_path = safe_path(repo, PROFILE_PATH)
    before = {name: checked_text(safe_path(repo, name)) if safe_path(repo, name).exists() else None
              for name in (PROFILE_PATH, REQUIREMENTS_PATH)}
    profile = read_json(profile_path) if profile_path.exists() else {
        'profile_version': 1, 'requirements': [REQUIREMENTS_PATH], 'artifact_paths': [], **LIMITS}
    profile['test_commands'] = data['test_commands']
    suggested = build_suggestions(repo, data, profile)
    profile.update(suggested)
    if 'test_runners' in data:
        profile['test_runners'] = data['test_runners']
    if 'build_output_dirs' in data:
        profile['build_output_dirs'] = build_outputs_checked(data['build_output_dirs'])
    for key in LIMITS:
        if key in data:
            profile[key] = data[key]
    profile['requirements'] = list(dict.fromkeys([*profile.get('requirements', []), REQUIREMENTS_PATH]))
    # Validate exact commands without requiring the not-yet-created requirement file.
    if set(profile) - {'profile_version', 'requirements', 'test_commands', 'test_runners', 'artifact_paths',
                       'build_output_dirs', *LIMITS}:
        raise ValueError('Existing profile needs manual review; unknown fields preserved on disk')
    build_outputs_checked(profile.get('build_output_dirs', []))
    config_checked(repo, {'issue_ref': 'setup', 'issue_text': 'Structural validation only',
                         **{k: v for k, v in profile.items() if k not in ('profile_version', 'requirements', 'build_output_dirs')},
                         'requirements': []})
    if type(profile.get('profile_version')) is not int or profile.get('profile_version') != 1:
        raise ValueError('Unsupported existing profile version')
    for name in profile['requirements']:
        safe_path(repo, name)
    rerun_checked(profile['test_commands'])
    proposal = {'action': 'setup', 'repository': str(repo), 'revision': git(repo, 'rev-parse', 'HEAD'),
                'before': before, 'profile': profile, 'requirements_text': text,
                'writes': [PROFILE_PATH, REQUIREMENTS_PATH], 'execution': 'not_run',
                'business_acceptance': 'not_evaluated'}
    if suggested:
        proposal['from_build_suggestions'] = suggested
    others = other_build_tools(repo, profile['test_commands'])
    if others:
        proposal['other_build_tools'] = others
    warm = warm_up_commands(profile['test_commands'])
    if warm:
        # Fix and Test cannot download; a run whose dependencies are not cached stops as a setup problem.
        proposal['warm_up_first'] = warm
    proposal['digest'] = digest(proposal)
    if confirm is None:
        return proposal
    if confirm != proposal['digest']:
        raise ValueError('Setup changed since preview; review the new proposal')
    parent = safe_path(repo, '.doforme')
    parent.mkdir(mode=0o700, exist_ok=True)
    # No repository scripts, source mutation, Git writes, or model calls.
    atomic_text(safe_path(repo, REQUIREMENTS_PATH), text.rstrip() + '\n')
    write_json(profile_path, profile)
    return {'status': 'setup_saved', 'written_paths': proposal['writes'],
            'next_action': 'Review and commit setup files before starting a clean-tree run',
            'ready_for_fix': False, 'execution': 'not_run', 'business_acceptance': 'not_evaluated'}


PROBE_COMMAND_LIMIT = 10


def probe_setup(repo, data, confirm=None, root=None):
    """Try each reviewed test command once, before the first stage, and say how many tests it ran.

    Takes the same data as setup (only the test fields count) and writes nothing in the repository.
    The preview runs nothing; it lists the commands, the time limit each gets, the warm-up to run
    first and any filter that names no test class. Only the approved digest runs the commands."""
    if (not isinstance(data, dict) or 'test_commands' not in data
            or set(data) - {'requirements_text', 'test_commands', 'test_runners', 'build_output_dirs', *LIMITS}):
        raise ValueError('probe takes the setup data: reviewed test_commands, with optional test_runners and '
                         'timeout_seconds')
    commands = data['test_commands']
    if (not isinstance(commands, list) or not commands or len(commands) > PROBE_COMMAND_LIMIT
            or not all(isinstance(command, str) for command in commands)):
        raise ValueError('probe needs 1 to ' + str(PROBE_COMMAND_LIMIT) + ' reviewed test commands')
    profile_path = safe_path(repo, PROFILE_PATH)
    profile = read_json(profile_path) if profile_path.exists() else {**LIMITS}
    suggested = build_suggestions(repo, data, profile)
    runners = data.get('test_runners') or suggested.get('test_runners') or profile.get('test_runners') or list(DEFAULT_TEST_RUNNERS)
    timeout = data.get('timeout_seconds', suggested.get('timeout_seconds', profile.get('timeout_seconds', LIMITS['timeout_seconds'])))
    checked = config_checked(repo, {'issue_ref': 'probe', 'issue_text': 'Structural validation only', 'requirements': [],
                                    'test_commands': commands, 'test_runners': runners, 'timeout_seconds': timeout})
    rerun_checked(commands)
    outputs = storage(repo, root) / 'probe'
    proposal = {'action': 'probe', 'repository': str(repo), 'revision': git(repo, 'rev-parse', 'HEAD'),
                'test_commands': commands, 'timeout_seconds': checked['timeout_seconds'],
                'runs': 'each command once, in this order, without a shell, in the repository',
                'saved_output_folder': str(outputs), 'writes': [], 'execution': 'not_run',
                'note': 'This runs repository code: the test commands and what they build. It edits no source and '
                        'is not a stage; build output it leaves in the checkout is listed afterwards'}
    warm = warm_up_commands(commands)
    if warm:
        # The probe runs the commands as reviewed, so an offline command with an empty cache stops as setup.
        proposal['warm_up_first'] = warm
    notes = static_notes(repo, commands)
    if notes:
        proposal['filter_notes'] = notes
    proposal['digest'] = digest(proposal)
    if confirm is None:
        return proposal
    if confirm != proposal['digest']:
        raise ValueError('The probe changed since preview; review the new proposal')
    no_symlinks(outputs)
    results, left = probe(repo, commands, checked['timeout_seconds'], outputs)
    problems = [item for item in results if item['outcome'] != 'ran_tests']
    result = {'status': 'probe_ran', 'results': results, 'all_ran_tests': not problems, 'execution': 'probe_only',
              'business_acceptance': 'not_evaluated',
              'next_action': ('Every command ran tests; continue setup' if not problems else
                              'Tell the owner which command ran no test or did not start, with its message, and '
                              'propose the corrected command before saving setup')}
    if notes:
        result['filter_notes'] = notes
    if left:
        result['worktree_changes'] = left[:20]
        result['worktree_note'] = ('The runs left these paths in the checkout. List build output among '
                                   'build_output_dirs in setup, or remove it before a clean-tree run')
    return result


def locator(repo, issue, root=None):
    source = issue_source(repo, issue)
    key = hashlib.sha256(source['identity'].encode()).hexdigest()[:24]
    return source, storage(repo, root) / key


def prepare(repo, issue, data, confirm=None, root=None, new=False):
    source, base_folder = locator(repo, issue, root)
    no_symlinks(base_folder)
    active_path = base_folder / 'active.json'
    previous = read_json(active_path) if active_path.exists() else None
    if previous and not new:
        raise ValueError('This issue already has saved reports; use show, or explicitly request a new run')
    if new and any(p.exists() for p in base_folder.glob('session-*/run/run.lock')):
        raise ValueError('An issue run is locked; ensure it has stopped before preparing a new run')
    number = 1 + len(list(base_folder.glob('session-*')))
    folder = base_folder / ('session-' + str(number))
    if not isinstance(data, dict) or set(data) - {'edit_paths', 'test_commands', 'artifact_paths', 'requirements',
                                                  'carry_review', *LIMITS}:
        raise ValueError('Unknown preparation field; issue contents cannot grant permission')
    data = dict(data)
    carry = data.pop('carry_review', True)
    if not isinstance(carry, bool):
        raise ValueError('carry_review is true or false')
    base = {'issue_ref': source['identity'], 'issue_text': source['text'], **data}
    profile_path = safe_path(repo, PROFILE_PATH)
    profile = read_json(profile_path) if profile_path.is_file() else None
    config = compose(repo, profile, base) if profile else config_checked(repo, base)
    earlier, earlier_note = earlier_review(repo, base_folder, previous) if previous and carry else (None, None)
    if earlier:
        config = config_checked(repo, {**config, 'earlier_review': earlier})
    # Refused here, before Analyze, rather than when Test finds Gradle replayed the fixer's run.
    rerun_checked(config['test_commands'])
    protected = {PROFILE_PATH, REQUIREMENTS_PATH, source['local_path']}
    for name in config['edit_paths'] + config['artifact_paths']:
        if name in protected or any(part.startswith('.') for part in Path(name).parts):
            raise ValueError('Issue inputs and hidden configuration cannot be edit/artifact scope')
    files = snapshot(repo)
    proposal = {'action': 'prepare', 'repository': str(repo), 'revision': git(repo, 'rev-parse', 'HEAD'),
                'workspace_digest': digest(files), 'policy_digest': policy_digest(), 'config': config,
                'source_hashes': fingerprints(repo, config['requirements']),
                'profile_digest': digest(profile) if profile else None,
                'folder': str(folder), 'previous_active': previous, 'execution': 'not_run'}
    if earlier:
        # Shown so the owner sees what the new session starts from; it grants nothing.
        proposal['earlier_review_from'] = {'session': earlier['session'], 'verdict': earlier['verdict'],
                                           'characters': len(earlier['report'])}
    if earlier_note:
        proposal.setdefault('notes', []).append(earlier_note)
    base = base_facts(repo)
    if base:
        proposal['base'] = base
        if base.get('commits_ahead'):
            # Another issue's unmerged work under this run ends up in its diff and its review.
            proposal.setdefault('notes', []).append('The checkout is on ' + base['branch'] + ', ' + str(base['commits_ahead'])
                                 + ' commit(s) ahead of ' + base['base'] + ' outside .doforme. This run builds on '
                                 'them; for a separate issue the owner can start from ' + base['base'] + ' in a new '
                                 'git worktree with: git worktree add -b <branch> ../<folder> ' + base['base'])
    proposal['digest'] = digest(proposal)
    if confirm is None:
        return proposal
    if confirm != proposal['digest']:
        raise ValueError('Issue, source, profile, or scope changed since preview; review again')
    base_folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    index = Checkpoints(base_folder, resume=base_folder.exists())
    with index.locked():
        current = read_json(active_path) if active_path.exists() else None
        if current != previous:
            raise ValueError('Active run changed; preview preparation again')
        store = Checkpoints(folder)
        write_json(store.root / 'session.json', proposal)
        # Only used to name changed files when a later run finds the checkout changed.
        write_json(store.root / WORKSPACE_FILES, {path: record['sha256'] for path, record in files.items()})
        write_json(active_path, {'session': folder.name})
    return {'status': 'prepared', 'folder': str(folder), 'config': config,
            'next_action': 'Run analyze; reports will be saved automatically'}


WORKSPACE_FILES = 'workspace-files.json'


def earlier_review(repo, base_folder, previous):
    """The finished Review of the issue's previous session, so a new session can start from the
    findings it left open, and a note when it is left out. A session whose checkpoint or reports
    fail their checks gives nothing."""
    name = previous.get('session') if isinstance(previous, dict) else None
    if not isinstance(name, str) or not re.fullmatch(r'session-[1-9][0-9]{0,5}', name):
        return None, None
    try:
        store = Checkpoints(base_folder / name / 'run', resume=True)
        state = store.load()
        checkpoint_results_checked(store, state, state['revision'])
    except (ValueError, OSError, KeyError):
        return None, None
    review = state['results'].get('review', {})
    if review.get('status') != 'complete' or not str(review.get('report', '')).strip():
        return None, None
    # Its findings describe the reviewed commit; on a checkout without that commit they mislead.
    reviewed = subprocess.run([*SAFE_GIT_PREFIX, 'merge-base', '--is-ancestor', state['revision'], 'HEAD'],
                              cwd=repo, env=git_environment(), capture_output=True)
    if reviewed.returncode != 0:
        return None, ('The last Review (' + name + ') was made on a commit this checkout does not contain, so '
                      'it is left out; prepare on that branch to start from its findings')
    report = str(review['report'])
    if len(report) > EARLIER_REVIEW_LIMIT:
        report = report[:EARLIER_REVIEW_LIMIT - 40] + '\n\n[cut to fit; read the saved review.md]'
    return {'session': name, 'verdict': str(review.get('verdict', ''))[:40], 'report': report}, None


def changed_since_preparation(repo, folder):
    """Name what changed, and how to keep another tool's folder out of the check."""
    path = folder / WORKSPACE_FILES
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 5_000_000:
            return ''
        saved = json.loads(path.read_text())
        if not isinstance(saved, dict):
            return ''
        current = {name: record['sha256'] for name, record in snapshot(repo).items()}
    except (OSError, ValueError):
        return ''
    names = changed_names(saved, current)
    if not names:
        return ''
    return ('. Changed: ' + names + '. If another tool writes these files during a run, list its folder in '
            'build_output_dirs in .doforme/repository.json and commit it, or run doforme in a separate git worktree')


def session(repo, issue, root=None, plugin_change_ok=False):
    """The active session for an issue. With plugin_change_ok, a session made by another doforme version is
    returned too, so status can say so and recover can put back the files its stopped stage left."""

    source, base_folder = locator(repo, issue, root)
    no_symlinks(base_folder)
    active = read_json(base_folder / 'active.json')
    if set(active) != {'session'} or not re.fullmatch(r'session-[1-9][0-9]{0,5}', str(active['session'])):
        raise ValueError('Invalid active session pointer')
    folder = base_folder / active['session']
    no_symlinks(folder)
    Checkpoints(folder, resume=True)
    saved = read_json(folder / 'session.json')
    copy = dict(saved)
    expected = copy.pop('digest', None)
    if digest(copy) != expected or saved.get('repository') != str(repo) or saved.get('folder') != str(folder):
        raise ValueError('Session identity/content changed; do not trust the saved reports')
    if source['text'] != saved['config']['issue_text']:
        raise ValueError('Issue contents changed; prepare a fresh run after reviewing the change')
    if saved['source_hashes'] != fingerprints(repo, saved['config']['requirements']):
        raise ValueError('Requirement source changed; prepare a fresh run')
    profile_path = safe_path(repo, PROFILE_PATH)
    current_profile = digest(read_json(profile_path)) if profile_path.is_file() else None
    if saved['profile_digest'] != current_profile:
        raise ValueError('Repository profile changed; prepare a fresh run')
    if saved['policy_digest'] != policy_digest() and not plugin_change_ok:
        raise ValueError('Plugin changed; prepare a fresh run')
    return folder, saved


PLUGIN_CHANGED = ('doforme was updated after this run started, so the run cannot go on. Start a new run with '
                  '--new. ')


def show(repo, issue, root=None):
    _, base_folder = locator(repo, issue, root)
    if not (base_folder / 'active.json').exists():
        return {'status': 'not_prepared', 'next_action': '/doforme:analyze ' + issue,
                'execution': 'not_run', 'created_paths': []}
    folder, saved = session(repo, issue, root, plugin_change_ok=True)
    changed = saved['policy_digest'] != policy_digest()
    run = folder / 'run'
    if not run.exists():
        if changed:
            return {'status': 'plugin_changed', 'folder': str(folder), 'next_action': PLUGIN_CHANGED.strip()}
        return {'status': 'prepared', 'folder': str(folder), 'config': saved['config'], 'next_action': 'Run analyze'}
    result = status_checkpoint(repo, run)
    shown = {'status': 'saved_run', 'folder': str(folder), 'summary': result,
             'reports': {name: str(run / (name + '.md')) for name in ORDER if (run / (name + '.md')).is_file()}}
    if changed:
        shown['plugin_changed'] = True
        shown['next_action'] = PLUGIN_CHANGED + (
            'First offer the recover preview: it puts back the files the stopped stage left half changed, as they '
            'were when it started, and ends this session' if result.get('requires_manual_recovery') else
            'This session keeps its reports')
    return shown


def scope(repo, issue, data, confirm=None, root=None):
    """Bind the reviewed plan's concrete scope before the first source mutation."""
    folder, saved = session(repo, issue, root)
    if (not isinstance(data, dict) or not {'edit_paths', 'test_commands', 'artifact_paths'} <= set(data)
            or set(data) - {'edit_paths', 'test_commands', 'artifact_paths', 'test_only'}):
        raise ValueError('Review exact edit_paths, test_commands, and artifact_paths (and test_only, only when the '
                         'owner accepted a test-only change that may pass from the start)')
    store = Checkpoints(folder / 'run', resume=True)
    state = store.load()
    current = status_checkpoint(repo, store.root)
    after_review = review_asked_for_changes(state)
    after_fix = fix_stopped(state)
    if after_fix:
        # Fix's edits stay in the tree, so only HEAD and the plugin must be unchanged here.
        if state.get('revision') != git(repo, 'rev-parse', 'HEAD') or state.get('policy_digest') != policy_digest():
            raise ValueError('HEAD or the plugin changed since Fix started; prepare a new run')
    elif not current['fresh'] or not after_review and (state['status'] != 'paused' or set(state['results']) != {'analyze', 'plan'}):
        raise ValueError('Review scope after a fresh paused analysis and plan, before any fix, after a Fix that '
                         'stopped, or after a review that asked for changes')
    if any(advance_reason(name, state['results'][name]) for name in ('analyze', 'plan')):
        raise ValueError('Analysis/plan gates have not passed')
    merged = {**saved['config'], **data}
    if 'test_only' not in data:
        merged.pop('test_only', None)  # Asked again on every scope card: never carried over unseen.
    config = config_checked(repo, merged)
    if after_review or after_fix:
        old = saved['config']
        if any(not set(old[key]) <= set(config[key]) for key in ('edit_paths', 'test_commands', 'artifact_paths')):
            raise ValueError('After Fix or Review the scope can only grow: keep every approved path and test command')
        if state.get('review_rounds', 0) >= 3:
            raise ValueError('Scope was saved after Fix or Review three times; prepare a new run')
    if after_fix:
        start, now = state.get('stage_start_workspace') or state['workspace'], snapshot(repo)
        edited = sorted(p for p in set(start) | set(now) if start.get(p) != now.get(p))
        outside = [p for p in edited if p not in set(config['edit_paths']) | set(config['artifact_paths'])]
        if outside:
            raise ValueError('Files outside this scope changed; review them by hand: ' + ', '.join(outside[:5]))
    for name in config['edit_paths'] + config['artifact_paths']:
        if name == saved['config']['issue_ref'] or any(p.startswith('.') for p in Path(name).parts):
            raise ValueError('Issue inputs and hidden configuration cannot be edit scope')
    if not config['edit_paths'] or not config['test_commands']:
        raise ValueError('Exact planned files and reviewed test commands are required')
    rerun_checked(config['test_commands'])
    unrun = unrun_test_files(config['edit_paths'], config['test_commands'], repo)
    if unrun:
        raise ValueError('No test command runs ' + ', '.join(unrun) + '. Add a test command to this scope '
                         'that runs it, for example the same Gradle command with --tests for its package, '
                         'and keep --rerun. Scope takes extra test commands; no new session is needed')
    planned = {}
    for ident, command, _ in plan_commands(state['results']['plan']['report']) or []:
        planned.setdefault(command, []).append(ident)
    absent = [command for command in planned if command not in config['test_commands']]
    if absent:
        raise ValueError('The plan runs ' + '; '.join(', '.join(planned[c]) + ' with ' + c for c in absent[:3])
                         + ', and this scope does not list ' + ('that command' if len(absent) == 1 else 'those commands')
                         + '. Add ' + ('it' if len(absent) == 1 else 'them') + ' to test_commands, so Fix and Test can run '
                         'every planned check, or record an answer that changes the plan before scope')
    proposal = {'action': 'scope', 'config': config, 'repository': str(repo),
                'checkpoint_digest': digest(state), 'workspace_digest': digest(snapshot(repo)),
                'plan_digest': state['artifact_index']['plan']['digest'],
                'session_digest': saved['digest'], 'execution': 'not_run',
                'authorization': 'Fix and independent Test for these exact paths/commands only'}
    if planned:
        proposal['planned_checks'] = planned
    if config.get('test_only'):
        proposal['test_only'] = {'edit_paths': config['edit_paths'], 'red_run': 'not required',
                                 'meaning': 'Fix may change only these test files and may finish when they pass from '
                                            'the start; the reports and PR draft say there is no fail-before proof'}
    warm = warm_up_commands(config['test_commands'])
    if warm:
        proposal['warm_up_first'] = warm
    dumps = api_dump_files(git(repo, 'ls-files').splitlines())
    if dumps and not set(dumps) & set(config['edit_paths']):
        proposal['notes'] = ['This repository keeps public API dumps (' + ', '.join(dumps[:3])
                             + (', ...' if len(dumps) > 3 else '') + '). If the plan adds, removes or changes public '
                             'API, add those files to the edit paths and an apiCheck command with --rerun']
    if after_fix:
        proposal['after_fix'] = {'added_edit_paths': sorted(set(config['edit_paths']) - set(saved['config']['edit_paths'])),
                                 'added_test_commands': [c for c in config['test_commands'] if c not in saved['config']['test_commands']],
                                 'kept_edits': edited, 'reruns': ['fix', 'test', 'review', 'pr'], 'kept': ['analyze', 'plan']}
    if after_review:
        proposal['after_review'] = {'added_edit_paths': sorted(set(config['edit_paths']) - set(saved['config']['edit_paths'])),
                                    'added_test_commands': [c for c in config['test_commands'] if c not in saved['config']['test_commands']],
                                    'reruns': ['fix', 'test', 'review', 'pr'], 'kept': ['analyze', 'plan']}
    proposal['digest'] = digest(proposal)
    if confirm is None:
        return proposal
    if confirm != proposal['digest']:
        raise ValueError('Scope or state changed after preview; review again')
    with store.locked():
        latest = store.load()
        if digest(latest) != proposal['checkpoint_digest']:
            raise ValueError('Checkpoint changed during scope review')
        saved['config'] = config
        saved.pop('digest')
        saved['digest'] = digest(saved)
        latest['config_digest'] = digest(config)
        latest['grants'] = {'allow_fix': True, 'allow_execution': True}
        latest['guided_approval'] = {'proposal_digest': confirm, 'plan_digest': proposal['plan_digest'],
                                    'identity': 'caller_attested_not_authenticated'}
        if after_fix:
            # Fix's edits stay in the tree; its report, if any, becomes an input for the next Fix.
            if 'fix' in latest['results']:
                latest.setdefault('earlier_rounds', []).append({'fix': latest['results']['fix']['report']})
            latest['workspace'] = snapshot(repo)
            for key in ('stage_start_workspace', 'partial_changed_paths', 'stopped_fix'):
                latest.pop(key, None)
            latest['requires_manual_recovery'] = False
        if after_review:
            # The earlier round's edits stay in the tree; its reports become inputs for the next round.
            latest.setdefault('earlier_rounds', []).append(
                {stage: latest['results'][stage]['report'] for stage in ('fix', 'test', 'review')})
        if after_fix or after_review:
            for stage in ('fix', 'test', 'review', 'pr'):
                latest['results'].pop(stage, None)
                latest['artifact_index'].pop(stage, None)
                latest.setdefault('validation_artifacts', {}).pop(stage, None)
            latest['review_rounds'] = latest.get('review_rounds', 0) + 1
            latest.update(status='paused', reason='Scope saved after ' + ('Fix' if after_fix else 'review')
                          + '; Fix runs again', paused_after='plan')
        # A partial I/O failure leaves a mismatch which normal readers reject.
        write_json(store.root / 'input.json', config)
        write_json(folder / 'session.json', saved)
        store.save(latest)
    return {'status': 'scope_saved', 'config': config, 'execution': 'not_run',
            'next_action': CONTINUE + 'endtoend runs Fix, Test, Review and the PR draft; /doforme:fix ' + issue
                           + ' stops after Fix'}


CONTINUE = 'Continue the command the user started, never stepping through single stages unasked: '


def fix_stopped(state):
    """A Fix that stopped before Test, with or without half-changed files: scope may grow so the
    next Fix can also edit a file the first one found it needed."""
    results = state.get('results', {})
    return (state.get('status') in ('failed', 'blocked') and state.get('stopped_stage') == 'fix'
            and {'analyze', 'plan'} <= set(results) <= {'analyze', 'plan', 'fix'}
            and ('fix' not in results or bool(advance_reason('fix', results['fix'])))
            and all(not advance_reason(stage, results[stage]) for stage in ('analyze', 'plan'))
            and bool(state.get('grants', {}).get('allow_fix')))


def review_asked_for_changes(state):
    """A finished round whose review asked for changes: scope starts the next round, the same or wider."""
    results = state.get('results', {})
    return (state.get('status') == 'blocked' and set(results) == {'analyze', 'plan', 'fix', 'test', 'review'}
            and results['review'].get('status') == 'complete' and bool(advance_reason('review', results['review']))
            and all(not advance_reason(stage, results[stage]) for stage in ('analyze', 'plan', 'fix', 'test'))
            and not state.get('requires_manual_recovery'))


def head_bytes(repo, path):
    """A file's bytes in HEAD, or None when HEAD has no such file."""
    result = subprocess.run([*SAFE_GIT_PREFIX, 'show', '--no-textconv', 'HEAD:' + path], cwd=repo, env=git_environment(),
                            capture_output=True)
    return result.stdout if result.returncode == 0 else None


def recover(repo, issue, data, confirm=None, root=None):
    """Put back the files a stopped Fix or Test left half changed, as they were when that stage
    started, so the same session can run the stage again; optionally with higher limits. A Review
    that stopped before its verdict, for example on its cost cap, changed nothing: it only gets
    the higher limits and runs again."""
    folder, saved = session(repo, issue, root, plugin_change_ok=True)
    if not isinstance(data, dict) or set(data) - set(LIMITS):
        raise ValueError('Recovery takes only optional timeout_seconds, max_turns and max_budget_usd')
    # After a doforme update the stage cannot run again in this session, but its half-changed files can still be
    # put back, so the owner does not have to stash them by hand before a new run.
    plugin_changed = saved['policy_digest'] != policy_digest()
    if plugin_changed and data:
        raise ValueError('doforme was updated after this run started: recover only puts the files back and ends '
                         'the session, so it takes no limits')
    store = Checkpoints(folder / 'run', resume=True)
    state = store.load()
    stage = state.get('stopped_stage')
    stopped_review = (stage == 'review' and state.get('status') in ('failed', 'blocked')
                      and state.get('results', {}).get('review', {}).get('status') != 'complete'
                      and not state.get('requires_manual_recovery'))
    # A stage that a setup problem stopped never reached the code, so putting its files back is not counted.
    setup = state.get('setup_problem') is not None and state.get('status') == 'blocked'
    if (not stopped_review and (not state.get('requires_manual_recovery') or state.get('status') not in ('failed', 'blocked')
            or stage not in ('fix', 'test')) or (state.get('recoveries', 0) >= 2 and not setup and not plugin_changed)):
        raise ValueError('Recovery is for a Fix or Test that stopped with half-changed files, or a Review that '
                         'stopped before its verdict, at most twice per session')
    if plugin_changed and stopped_review:
        raise ValueError(PLUGIN_CHANGED + 'The stopped Review left no files to put back')
    if state.get('revision') != git(repo, 'rev-parse', 'HEAD') or (state.get('policy_digest') != policy_digest()
                                                                    and not plugin_changed):
        raise ValueError('HEAD or the plugin changed since the stage started; prepare a new run')
    checkpoint_results_checked(store, state, state['revision'])
    start, current = state.get('stage_start_workspace') or state['workspace'], snapshot(repo)
    allowed = set(saved['config']['edit_paths']) | set(saved['config']['artifact_paths'])
    changes = sorted(p for p in set(start) | set(current) if start.get(p) != current.get(p))
    if stopped_review and changes:
        raise ValueError('Files changed after Review stopped; review them by hand: ' + ', '.join(changes[:5]))
    outside = [p for p in changes if p not in allowed]
    if outside:
        raise ValueError('Files outside the approved scope changed; review them by hand: ' + ', '.join(outside[:5]))
    restore, delete = [], []
    for path in changes:
        if path not in start:
            delete.append(path)
            continue
        raw = head_bytes(repo, path)
        blob = None if raw is None else hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
        if blob != start[path]['git_blob_sha1']:
            raise ValueError('The stage-start content of ' + path + ' is not in HEAD; review it by hand')
        restore.append(path)
    config = saved['config'] if plugin_changed else config_checked(repo, {**saved['config'], **data})
    proposal = {'action': 'recover', 'repository': str(repo), 'stage': stage, 'reason': state.get('reason'),
                'restore_from_head': restore, 'delete_new_files': delete,
                'limits': {key: config[key] for key in LIMITS}, 'checkpoint_digest': digest(state),
                'workspace_digest': digest(current), 'session_digest': saved['digest'], 'execution': 'not_run'}
    if plugin_changed:
        proposal['plugin_changed'] = True
        proposal['ends_session'] = ('doforme was updated after this run started: the files are put back and this '
                                    'session ends; ' + stage.capitalize() + ' does not run again in it')
    proposal['digest'] = digest(proposal)
    if confirm is None:
        return proposal
    if confirm != proposal['digest']:
        raise ValueError('Files, limits or state changed after preview; review again')
    with store.locked():
        latest = store.load()
        if digest(latest) != proposal['checkpoint_digest'] or digest(snapshot(repo)) != proposal['workspace_digest']:
            raise ValueError('Checkpoint or files changed during review')
        for path in restore:
            raw = head_bytes(repo, path)
            target = safe_path(repo, path)
            target.write_bytes(raw)
            target.chmod(start[path]['mode'])
        for path in delete:
            safe_path(repo, path).unlink()
        if snapshot(repo) != start:
            raise ValueError('Files still differ from the stage start; review them by hand')
        if plugin_changed:
            latest.update(reason='Files put back after doforme was updated; this session ended',
                          requires_manual_recovery=False, partial_changed_paths=[])
            latest['workspace'] = start
            latest.pop('stage_start_workspace', None)
            store.save(latest)
            return {'status': 'recovered_session_ended', 'restored': restore, 'deleted': delete, 'execution': 'not_run',
                    'next_action': 'Start a new run: /doforme:endtoend ' + issue + ' --new'}
        latest['workspace'] = start
        latest.pop('stage_start_workspace', None)
        latest.pop('stopped_fix', None)
        latest.pop('setup_problem', None)
        saved['config'] = config
        saved.pop('digest')
        saved['digest'] = digest(saved)
        latest['config_digest'] = digest(config)
        latest['results'].pop(stage, None)
        latest['artifact_index'].pop(stage, None)
        latest.setdefault('validation_artifacts', {}).pop(stage, None)
        if not setup:
            latest['recoveries'] = latest.get('recoveries', 0) + 1
        latest.update(status='paused', reason='Recovered after ' + stage + ' stopped; it runs again',
                      requires_manual_recovery=False, partial_changed_paths=[])
        write_json(store.root / 'input.json', config)
        write_json(folder / 'session.json', saved)
        store.save(latest)
    return {'status': 'recovered', 'restored': restore, 'deleted': delete, 'execution': 'not_run',
            'next_action': CONTINUE + 'endtoend runs ' + stage.capitalize() + ' again and continues; /doforme:'
                           + stage + ' ' + issue + ' runs only that stage'}


def accept(repo, issue, data, confirm=None, root=None):
    """Keep the edits of a Fix that a time, turn or cost limit stopped before its report, when the host
    can see from the worker's own tool calls that it finished: calls in scope, a test red on the old
    code before any source edit, and every authorized command green after the last edit. The host
    writes the Fix report; Test, Review and the PR draft run next in the same session."""
    folder, saved = session(repo, issue, root)
    if data:
        raise ValueError('Accept takes no data')
    store = Checkpoints(folder / 'run', resume=True)
    state = store.load()
    checkpoint_results_checked(store, state, state['revision'])
    config = saved['config']
    limit, edits, evidence = stopped_fix_checked(repo, store, state, config)
    proposal = {'action': 'accept', 'repository': str(repo), 'stage': 'fix', 'limit': LIMIT_NAMES[limit],
                'reason': state.get('reason'), 'kept_edits': edits,
                'validation': [{'command': command,
                                'red_before_fix': any(item['assertion_failure'] for item in evidence if item['command'] == command),
                                'final_exit_code': [item for item in evidence if item['command'] == command][-1]['exit_code']}
                               for command in config['test_commands']],
                'report': 'written by the host; the worker stopped before its own',
                **({'red_run': 'not required: the owner approved a test-only change, so there is no fail-before proof'}
                   if config.get('test_only') else {}),
                'kept': ['analyze', 'plan'], 'runs_next': ['test', 'review', 'pr'],
                'checkpoint_digest': digest(state), 'workspace_digest': digest(snapshot(repo)),
                'session_digest': saved['digest'], 'execution': 'not_run'}
    proposal['digest'] = digest(proposal)
    if confirm is None:
        return proposal
    if confirm != proposal['digest']:
        raise ValueError('Files or state changed after preview; review again')
    with store.locked():
        latest = store.load()
        if digest(latest) != proposal['checkpoint_digest'] or digest(snapshot(repo)) != proposal['workspace_digest']:
            raise ValueError('Checkpoint or files changed during review')
        attempt = latest['stopped_fix']['attempt']
        result = accepted_fix_result(limit, edits, evidence, config, latest['revision'])
        filename, content_digest = store.artifact('fix', attempt, result)
        evidence_name = 'fix-' + str(attempt) + '.validation.json'
        write_json(store.root / 'history' / evidence_name, evidence)
        latest['results']['fix'] = result
        latest['artifact_index']['fix'] = {'filename': filename, 'digest': content_digest}
        latest.setdefault('validation_artifacts', {})['fix'] = {'filename': evidence_name, 'digest': digest(evidence)}
        latest['accepted_fix'] = {'limit': limit, 'proposal_digest': confirm,
                                  'identity': 'caller_attested_not_authenticated'}
        latest['workspace'] = snapshot(repo)
        for key in ('stage_start_workspace', 'stopped_fix'):
            latest.pop(key, None)
        latest.update(status='paused', reason='Fix accepted after its ' + LIMIT_NAMES[limit] + '; Test runs next',
                      paused_after='fix', stopped_stage=None, requires_manual_recovery=False, partial_changed_paths=[])
        write_json(store.root / 'fix.json', result)
        atomic_text(store.root / 'fix.md', result['report'])
        store.save(latest)
    return {'status': 'fix_accepted', 'kept_edits': edits, 'report': str(store.root / 'fix.md'), 'execution': 'not_run',
            'next_action': CONTINUE + 'endtoend runs Test, Review and the PR draft; /doforme:test ' + issue
                           + ' runs only Test'}


def answer(repo, issue, data, confirm=None, root=None):
    """Record the owner's answers to questions Analyze or Plan raised, in the same session. Plan runs
    again with them; a blocked Analyze runs again too. Nothing in the checkout changes."""
    folder, saved = session(repo, issue, root)
    if not isinstance(data, dict) or set(data) != {'owner_answers'} or not isinstance(data['owner_answers'], list) or not data['owner_answers']:
        raise ValueError('Give owner_answers: the owner\'s own answers, one text each')
    store = Checkpoints(folder / 'run', resume=True)
    state = store.load()
    current = status_checkpoint(repo, store.root)
    results = state['results']
    if (not current['fresh'] or state['status'] not in ('paused', 'blocked') or not {'analyze'} <= set(results) <= {'analyze', 'plan'}
            or state.get('grants', {}).get('allow_fix') or state.get('owner_answer_rounds', 0) >= 5):
        raise ValueError('Answers go in after Analyze or Plan and before scope, at most five times; '
                         'for anything else prepare a new run')
    # An analysis that stopped for the owner's answers runs again; a finished one is kept for Plan.
    rerun = ['analyze', 'plan'] if advance_reason('analyze', results['analyze']) else ['plan']
    previous = saved['config'].get('owner_answers', [])
    config = config_checked(repo, {**saved['config'], 'owner_answers': previous + data['owner_answers']})
    proposal = {'action': 'answer', 'repository': str(repo), 'owner_answers': data['owner_answers'],
                'recorded_before': previous, 'checkpoint_digest': digest(state), 'session_digest': saved['digest'],
                'next_stage': rerun[0], 'kept': [] if 'analyze' in rerun else ['analyze'], 'execution': 'not_run',
                'identity': 'caller_attested_not_authenticated'}
    proposal['digest'] = digest(proposal)
    if confirm is None:
        return proposal
    if confirm != proposal['digest']:
        raise ValueError('Answers or state changed after preview; review again')
    with store.locked():
        latest = store.load()
        if digest(latest) != proposal['checkpoint_digest']:
            raise ValueError('Checkpoint changed during review')
        saved['config'] = config
        saved.pop('digest')
        saved['digest'] = digest(saved)
        latest['config_digest'] = digest(config)
        for stage in rerun:
            latest['results'].pop(stage, None)
            latest['artifact_index'].pop(stage, None)
        # Each answer round grants Plan one more attempt; earlier plan reports stay in history.
        latest['owner_answer_rounds'] = latest.get('owner_answer_rounds', 0) + 1
        latest.update(status='paused', reason='Owner answered; ' + rerun[0].capitalize() + ' runs again',
                      paused_after='analyze' if rerun == ['plan'] else None, stopped_stage=None)
        write_json(store.root / 'input.json', config)
        write_json(folder / 'session.json', saved)
        store.save(latest)
    return {'status': 'answers_saved', 'owner_answers': config['owner_answers'], 'execution': 'not_run',
            'next_stage': rerun[0],
            'next_action': CONTINUE + 'endtoend runs ' + ' and '.join(s.capitalize() for s in rerun)
                           + ' again and pauses after Plan; /doforme:' + rerun[0] + ' ' + issue + ' runs only that stage'}


def run(repo, issue, stage, confirm=None, root=None, retry=False, executor=None, runtime='claude'):
    if runtime not in ('claude', 'antigravity'):
        raise ValueError('Unsupported runtime')
    if stage not in (*ORDER, 'endtoend'):
        raise ValueError('Unknown stage')
    _, base_folder = locator(repo, issue, root)
    if not (base_folder / 'active.json').exists():
        return {'status': 'needs_step', 'next_action': '/doforme:analyze ' + issue,
                'execution': 'not_run', 'created_paths': []}
    folder, saved = session(repo, issue, root)
    config, output = saved['config'], folder / 'run'
    state = None
    if output.exists():
        state = Checkpoints(output, resume=True).load()
        if state.get('runtime', {}).get('name', 'claude') != runtime:
            raise ValueError('This session uses another runtime; prepare an explicit new session')
        # This verifies workspace, revision, policy, and report/evidence digests.
        current = status_checkpoint(repo, output)
        if not current.get('fresh'):
            raise ValueError('Run is stale; inspect status before preparing a fresh run')
        results = state['results']
        if stage != 'endtoend':
            if stage in results and results[stage].get('status') == 'complete':
                return show(repo, issue, root)
            for prior in ORDER[:ORDER.index(stage)]:
                if prior not in results or advance_reason(prior, results[prior]):
                    return {'status': 'needs_step', 'next_action': '/doforme:' + prior + ' ' + issue,
                            'message': 'Complete the prerequisite first; no model or test was run'}
        if review_asked_for_changes(state):
            # Retry would only stop at the finished review again; the next round starts from scope.
            if state.get('review_rounds', 0) >= 3:
                return {'status': 'needs_new_run', 'summary': current, 'execution': 'not_run',
                        'next_action': 'Review asked for changes after three rounds; prepare a new run'}
            return {'status': 'needs_review_round', 'summary': current, 'execution': 'not_run',
                    'next_action': 'Review asked for changes and --retry would run nothing. Show its findings and '
                                   'preview scope with the same edit paths, test commands and artifact paths, or '
                                   'with more when a finding needs a file or command outside them. After the '
                                   "user's answer, endtoend runs Fix, Test, Review and the PR draft again in this "
                                   'session with the findings as input'}
        if state['status'] in ('blocked', 'failed', 'running') and not retry:
            return {'status': 'needs_retry_review', 'summary': current,
                    'next_action': 'Read the stop reason; explicit retry is required', 'execution': 'not_run'}
    elif stage not in ('analyze', 'endtoend'):
        return {'status': 'needs_step', 'next_action': '/doforme:analyze ' + issue, 'execution': 'not_run'}
    elif saved['revision'] != git(repo, 'rev-parse', 'HEAD'):
        raise ValueError('Checkout changed since preparation (HEAD moved); review a fresh run')
    elif saved['workspace_digest'] != digest(snapshot(repo)):
        raise ValueError('Checkout changed since preparation; review a fresh run' + changed_since_preparation(repo, folder))
    read_only_first = (stage == 'endtoend' and (not state or 'plan' not in state['results'])
                       and (not config['edit_paths'] or not config['test_commands']))
    needs_mutation = stage in ('fix', 'test', 'endtoend') and not read_only_first
    grants = state['grants'] if state else {'allow_fix': False, 'allow_execution': False}
    proposal = {'action': 'run', 'stage': stage, 'issue': saved['config']['issue_ref'],
                'repository': str(repo), 'revision': git(repo, 'rev-parse', 'HEAD'),
                'workspace_digest': digest(snapshot(repo)), 'session_digest': saved['digest'],
                'checkpoint_digest': digest(state) if state else None,
                'config': config, 'output': str(output), 'retry': retry,
                'allow_fix': grants['allow_fix'] or needs_mutation,
                'allow_execution': grants['allow_execution'] or needs_mutation,
                'model_calls': 'up to six' if stage == 'endtoend' else 'one',
                'stop_after': 'plan' if read_only_first else None if stage == 'endtoend' else stage,
                'publication': 'none', 'business_acceptance': 'not_evaluated'}
    if runtime == 'antigravity':
        from antigravity_runtime import runtime_identity
        proposal['runtime'] = runtime_identity()
        # The guard counts each tool call as one turn. The CLI reports tokens, not dollars, and bills
        # the account's quota, so the dollar cap cannot be measured there.
        proposal['runtime_limits'] = {'timeout_seconds': config['timeout_seconds'],
                                      'max_turns': config['max_turns'], 'max_turns_counts': 'tool_calls',
                                      'max_budget_usd': 'not_enforced'}
    proposal['digest'] = digest(proposal)
    if confirm is None:
        return proposal
    if confirm != proposal['digest']:
        raise ValueError('Run scope/state changed after preview; review the current proposal')
    if needs_mutation and (not config['edit_paths'] or not config['test_commands']):
        return {'status': 'needs_scope', 'execution': 'not_run',
                'next_action': 'Review a fresh preparation with exact file paths and test commands'}
    if state and grants != {'allow_fix': proposal['allow_fix'], 'allow_execution': proposal['allow_execution']}:
        # Consent upgrade is allowed only after a verified, paused, read-only plan.
        store = Checkpoints(output, resume=True)
        with store.locked():
            latest = store.load()
            if digest(latest) != proposal['checkpoint_digest'] or latest['status'] != 'paused' or set(latest['results']) != {'analyze', 'plan'}:
                raise ValueError('Scope approval can only upgrade a paused, completed analysis and plan')
            checkpoint_results_checked(store, latest, latest['revision'])
            if any(advance_reason(name, value) for name, value in latest['results'].items()):
                raise ValueError('Read-only prerequisites do not permit scope approval')
            latest['grants'] = {'allow_fix': proposal['allow_fix'], 'allow_execution': proposal['allow_execution']}
            latest['guided_approval'] = {'proposal_digest': confirm, 'identity': 'caller_attested_not_authenticated'}
            store.save(latest)
    result = pipeline(repo, config, output, allow_fix=proposal['allow_fix'],
                      allow_execution=proposal['allow_execution'], executor=executor,
                      resume=state is not None, retry=retry,
                      stop_after=proposal['stop_after'], runtime=runtime)
    answer = {'status': result['status'], 'summary': compact(result),
              'reports': {name: str(output / (name + '.md')) for name in result['results']},
              'folder': str(folder)}
    if result.get('stopped_fix'):
        try:
            stopped_fix_checked(repo, Checkpoints(output, resume=True), result, config)
        except (ValueError, OSError) as error:
            answer['accept'] = {'possible': False, 'why': str(error)}
        else:
            answer['accept'] = {'possible': True, 'limit': LIMIT_NAMES[result['stopped_fix']['limit']]}
            answer['next_action'] = ('Fix reached its ' + LIMIT_NAMES[result['stopped_fix']['limit']] + ' after its '
                                     'tests passed. Offer the accept preview, which keeps its edits and lets Test, '
                                     'Review and the PR draft run next, beside recover, which puts the files back '
                                     'and runs Fix again')
    if result['status'] == 'blocked' and result.get('setup_problem') == 'offline_cache':
        stage_name = result['stopped_stage'].capitalize()
        answer['setup_problem'] = 'offline_cache'
        answer['next_action'] = ('A test command could not find a dependency in the local cache, so no test ran: '
                                 'this is a setup problem, not a ' + stage_name + ' failure, and the attempt is not '
                                 'counted. Give the owner the warm-up command the reason names, to run once with '
                                 'network access on this machine. After they say it passed, '
                                 + ('offer the recover preview, which puts back the files ' + stage_name
                                    + ' changed and is not counted either, then ' if result.get('requires_manual_recovery')
                                    else '')
                                 + 'run ' + stage_name + ' again with --retry')
    if (result['status'] == 'blocked' and result.get('stopped_stage') == 'plan'
            and '## Host check' in result['results'].get('plan', {}).get('report', '')):
        answer['next_action'] = ('The host stopped the plan before Fix because a planned check has no test command '
                                 'Fix and Test may run; the reason names it. Show that check and ask the owner '
                                 'once: which test command runs it, or whether to drop it or check it another way. '
                                 'Record the reply with answer; Plan runs again in this session'
                                 + (', and a new command goes on the scope card' if not result['grants']['allow_execution'] else ''))
    if result['status'] == 'complete' and result['results'].get('pr', {}).get('status') == 'complete':
        # The owner's commands for a branch with only the reviewed change; nothing is run or pushed here.
        try:
            answer['pr_branch'] = pr_branch.plan(repo, output, result, config, issue)
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            answer['pr_branch'] = {'status': 'not_planned', 'why': str(error)}
    if result['results'].get('review', {}).get('status') == 'complete' and not review_asked_for_changes(result):
        # A passing Review can still leave advisory findings or a suggested command that did not run.
        answer['follow_up'] = ('If review.md lists findings left open or a command that did not run, offer a '
                               'follow-up: once the owner has committed this fix, /doforme:endtoend ' + issue
                               + ' --new starts a new session that takes this Review report as input, so the '
                               'owner does not retype the findings')
    return answer


def branch(repo, issue, name=None, root=None):
    """The clean PR branch commands again, or, with a branch name, a check of the branch the owner built."""
    _, base_folder = locator(repo, issue, root)
    if not (base_folder / 'active.json').exists():
        return {'status': 'needs_step', 'next_action': '/doforme:analyze ' + issue, 'execution': 'not_run'}
    folder, saved = session(repo, issue, root)
    output = folder / 'run'
    store = Checkpoints(output, resume=True)
    state = store.load()
    if state.get('repository') != str(repo):
        raise ValueError('Saved run belongs to another checkout')
    checkpoint_results_checked(store, state, state['revision'])
    if name is None:
        return pr_branch.plan(repo, output, state, saved['config'], issue)
    return pr_branch.check(repo, output, state, saved['config'], name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('inspect', 'doctor', 'issues', 'sessions', 'setup', 'probe', 'prepare', 'show', 'scope', 'answer', 'recover', 'accept', 'run',
                                           'branch', 'version', 'update'))
    parser.add_argument('--repo')
    parser.add_argument('--issue')
    parser.add_argument('--data-json')
    parser.add_argument('--confirm')
    parser.add_argument('--stage', choices=(*ORDER, 'endtoend'))
    parser.add_argument('--storage')
    parser.add_argument('--retry', action='store_true')
    parser.add_argument('--new', action='store_true')
    parser.add_argument('--branch', help='branch: the local branch to check against the reviewed change')
    parser.add_argument('--source', choices=('auto', 'github', 'local'), default='auto')
    parser.add_argument('--offline', action='store_true', help='version/update: skip the GitHub version check')
    args = parser.parse_args()
    try:
        if args.action in ('version', 'update'):
            # Plugin facts only: no repository, issue, proposal or confirmation applies.
            if args.issue or args.data_json or args.stage or args.storage or args.retry or args.new or args.branch:
                raise ValueError('version and update take no issue or proposal')
            if args.confirm and args.action != 'update':
                raise ValueError('version takes no confirmation')
            if args.action == 'version':
                result = plugin_version.report(check_remote=not args.offline)
            elif args.confirm:
                # The user approved this exact plan; the helper rebuilds it and runs only those commands.
                result = plugin_version.apply_update(args.confirm, check_remote=not args.offline)
            else:
                result = plugin_version.update_plan(check_remote=not args.offline)
            print(json.dumps(result, indent=2))
            return 2 if result.get('status') == 'update_failed' else 0
        if args.offline:
            raise ValueError('--offline only applies to version and update')
        if args.branch and args.action != 'branch':
            raise ValueError('--branch only applies to branch')
        if not args.repo:
            raise ValueError('Choose the repository with --repo')
        repo = repository_root(args.repo)
        if args.data_json and len(args.data_json) > 150_000:
            raise ValueError('Proposal JSON exceeds size limit')
        data = proposal_json(args.data_json) if args.data_json else {}
        if args.action == 'inspect':
            result = discover(repo)
        elif args.action == 'doctor':
            result = repo_doctor(repo)
        elif args.action == 'issues':
            result = list_issues(repo, args.source, args.issue)
        elif args.action == 'sessions':
            result = list_sessions(repo, args.storage)
        elif args.action == 'setup':
            result = setup(repo, data, args.confirm)
        elif args.action == 'probe':
            result = probe_setup(repo, data, args.confirm, args.storage)
        else:
            if not args.issue:
                raise ValueError('Choose an issue first; inspect lists local candidates')
            if args.action == 'prepare':
                result = prepare(repo, args.issue, data, args.confirm, args.storage, args.new)
            elif args.action == 'scope':
                result = scope(repo, args.issue, data, args.confirm, args.storage)
            elif args.action == 'answer':
                result = answer(repo, args.issue, data, args.confirm, args.storage)
            elif args.action == 'recover':
                result = recover(repo, args.issue, data, args.confirm, args.storage)
            elif args.action == 'accept':
                result = accept(repo, args.issue, data, args.confirm, args.storage)
            elif args.action == 'show':
                result = show(repo, args.issue, args.storage)
            elif args.action == 'branch':
                result = branch(repo, args.issue, args.branch, args.storage)
            else:
                result = run(repo, args.issue, args.stage, args.confirm, args.storage, args.retry)
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({'status': 'needs_attention', 'message': str(error),
                          'next_action': 'Explain the concrete missing step; do not widen permission or retry silently'}))
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
