"""A clean PR branch for the reviewed change, as commands the owner runs.

The reviewed change is the files in the approved edit paths whose reviewed content
differs from the tested revision. Everything else the run needed, such as the
committed `.doforme` profile and the setup commit, stays out: the branch starts
from the upstream default branch and gets only that change.

This module reads Git and writes three files to the run folder: `pr.patch`,
`pr-body.md` and `pr-branch.json`. It never changes the repository, its index or
refs, and never creates a branch or commit, pushes, forks or opens a pull request.
Those are the owner's commands, which it returns.
"""
import re
import shlex
import subprocess
from pathlib import Path

from repo_policy import SAFE_GIT_PREFIX, git, git_environment
from run_workflow import snapshot
from workflow_state import atomic_text, digest, write_json

PATCH_NAME = 'pr.patch'
BODY_NAME = 'pr-body.md'
PLAN_NAME = 'pr-branch.json'
ZERO = '0' * 40
DIFF = ('diff', '--no-ext-diff', '--no-textconv', '--no-color', '--binary', '--full-index', '--no-renames',
        '--src-prefix=a/', '--dst-prefix=b/')
GITHUB = re.compile(r'^(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)'
                    r'([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$')
# Same rule as the publication adapter: a draft must not close an issue by itself.
CLOSING = re.compile(r'\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+'
                     r'(?:#\d+|[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#\d+|https://github\.com/[^\s]+/issues/\d+)', re.I)


def run_git(repo, *args, codes=(0,)):
    result = subprocess.run([*SAFE_GIT_PREFIX, *args], cwd=repo, env=git_environment(), capture_output=True)
    if result.returncode not in codes:
        raise ValueError('git ' + args[0] + ' failed: ' + result.stderr.decode(errors='replace').strip()[:200])
    return result.stdout


def tree(repo, revision, paths=None):
    """{path: (blob, mode)} of regular files and symlinks at a commit."""
    raw = run_git(repo, 'ls-tree', '-r', '-z', '--full-tree', revision, *(['--', *paths] if paths else []))
    result = {}
    for entry in raw.decode().split('\0'):
        if not entry:
            continue
        metadata, path = entry.split('\t', 1)
        mode, kind, sha = metadata.split()
        if kind == 'blob':
            result[path] = (sha, mode)
    return result


def reviewed_files(state):
    """{path: (blob, mode)} of the content Review saw, from the host's own snapshot."""
    return {path: (info['git_blob_sha1'], '120000' if info.get('symlink') else '100755' if info['mode'] & 0o111 else '100644')
            for path, info in state['workspace'].items()}


def reviewed_change(repo, state, config):
    """Approved edit paths whose reviewed content differs from the tested revision; None marks a deleted file."""
    before = tree(repo, state['revision'])
    after = reviewed_files(state)
    change = {}
    for path in config['edit_paths']:
        if before.get(path) != after.get(path):
            change[path] = after.get(path)
    if any(path == '.doforme' or path.startswith('.doforme/') or path.startswith('.git') for path in change):
        raise ValueError('A reviewed change touches .doforme or Git metadata, which a PR branch never carries')
    return before, change


def github_name(url):
    match = GITHUB.match(url.strip())
    return (match.group(1) + '/' + match.group(2)) if match else None


def base_branch(repo):
    """The default branch of the repository the PR goes to, as this checkout last fetched it.

    A remote named upstream wins (the checkout is then usually a fork's clone), otherwise origin."""
    remotes = run_git(repo, 'remote').decode().split()
    remote = 'upstream' if 'upstream' in remotes else 'origin' if 'origin' in remotes else None
    if not remote:
        raise ValueError('The checkout has no origin or upstream remote, so there is no default branch to start from')
    url = run_git(repo, 'remote', 'get-url', remote).decode().strip()
    ref = None
    head = subprocess.run([*SAFE_GIT_PREFIX, 'symbolic-ref', '--short', 'refs/remotes/' + remote + '/HEAD'],
                          cwd=repo, env=git_environment(), capture_output=True, text=True)
    if head.returncode == 0 and head.stdout.strip().startswith(remote + '/'):
        ref = head.stdout.strip()
    else:
        for name in ('main', 'master'):
            probe = subprocess.run([*SAFE_GIT_PREFIX, 'rev-parse', '--verify', '--quiet',
                                    'refs/remotes/' + remote + '/' + name], cwd=repo, env=git_environment(),
                                   capture_output=True)
            if probe.returncode == 0:
                ref = remote + '/' + name
                break
    if not ref:
        raise ValueError('No default branch of ' + remote + ' is fetched yet. The owner can run: git fetch ' + remote
                         + ' && git remote set-head ' + remote + ' --auto, then ask for the PR branch again')
    sha = run_git(repo, 'rev-parse', '--verify', ref + '^{commit}').decode().strip()
    return {'remote': remote, 'ref': ref, 'branch': ref.split('/', 1)[1], 'sha': sha, 'url': url,
            'repository': github_name(url)}


def draft_text(report):
    """Title and body from the PR report's Draft proposal: the `- title:` line and the fenced `- body:` block."""
    heading = re.search(r'^##[ \t]+Draft proposal[ \t]*$', report, re.M | re.I)
    if not heading:
        raise ValueError('The PR report has no Draft proposal section')
    lines = report[heading.end():].split('\n')
    title, body, index = None, None, 0
    while index < len(lines):
        line = lines[index]
        if re.match(r'^##[ \t]', line):
            break
        found = re.match(r'^\s*[-*]\s*title:\s*(.*)$', line, re.I)
        if found and title is None:
            title = found.group(1).strip().strip('`').strip()
        if re.match(r'^\s*[-*]\s*body:', line, re.I):
            index += 1
            while index < len(lines) and not lines[index].strip():
                index += 1
            fence = re.match(r'^\s*(`{3,}|~{3,})[\w-]*\s*$', lines[index]) if index < len(lines) else None
            if not fence:
                raise ValueError('The PR body is not in a fenced block under body:, so it cannot be copied exactly')
            mark, collected = fence.group(1), []
            index += 1
            while index < len(lines) and not re.match(r'^\s*' + re.escape(mark[0]) + '{' + str(len(mark)) + r',}\s*$', lines[index]):
                collected.append(lines[index])
                index += 1
            if index >= len(lines):
                raise ValueError('The fenced PR body has no closing fence')
            body = '\n'.join(collected).strip()
            break
        index += 1
    if not title or title.lower() in ('none', 'none when blocked') or '\n' in title or len(title) > 256:
        raise ValueError('The PR report has no one-line title')
    if not body:
        raise ValueError('The PR report has no body')
    if CLOSING.search(title + '\n' + body):
        raise ValueError('The PR draft closes an issue by itself (Fixes/Closes/Resolves); use Refs #N')
    return title, body


def patch_for(repo, revision, before, change):
    """A binary-safe patch from the tested revision to the reviewed files, read from the working tree."""
    parts = []
    for path in sorted(change):
        if path in before:
            parts.append(run_git(repo, *DIFF, revision, '--', path))
        else:
            parts.append(run_git(repo, *DIFF, '--no-index', '--', '/dev/null', path, codes=(0, 1)))
    return b''.join(parts)


def patch_checked(patch, before, change):
    """Each file of the patch goes from the tested blob to the reviewed blob, and nothing else is in it."""
    seen = {}
    current = None
    for line in patch.decode(errors='replace').split('\n'):
        header = re.match(r'^diff --git a/(.+) b/(.+)$', line)
        if header:
            if header.group(1) != header.group(2):
                raise ValueError('Patch renames a file')
            current = header.group(1)
            if current in seen:
                raise ValueError('Patch names a file twice: ' + current)
            seen[current] = {'mode': None}
            continue
        if current is None:
            continue
        for pattern in (r'^new file mode (\d+)$', r'^new mode (\d+)$', r'^deleted file mode (\d+)$'):
            mode = re.match(pattern, line)
            if mode:
                seen[current]['mode'] = None if 'deleted' in pattern else mode.group(1)
                if 'deleted' in pattern:
                    seen[current]['deleted'] = True
        index = re.match(r'^index ([0-9a-f]{40})\.\.([0-9a-f]{40})(?: (\d+))?$', line)
        if index:
            seen[current].update(old=index.group(1), new=index.group(2))
            if index.group(3):
                seen[current]['mode'] = index.group(3)
    if set(seen) != set(change):
        raise ValueError('Patch files differ from the reviewed change')
    for path, record in seen.items():
        old = before.get(path, (ZERO, None))
        new = change[path] or (ZERO, None)
        if record.get('old', old[0]) != old[0] or record.get('new', old[0]) != new[0]:
            raise ValueError('Patch for ' + path + ' does not carry the reviewed content; a Git filter or attribute may '
                             'convert it')
        if change[path] and (record['mode'] or old[1]) != new[1]:
            raise ValueError('Patch for ' + path + ' does not carry the reviewed file mode')


def slug(issue_ref):
    tail = re.split(r'[#/:]', str(issue_ref))[-1] or 'change'
    tail = re.sub(r'[^a-z0-9]+', '-', Path(tail).stem.lower()).strip('-')[:40] or 'change'
    return ('issue-' + tail) if tail.isdigit() else tail


def worktree_folder(repo, name):
    candidate = repo.parent / (repo.name + '-' + name)
    number = 2
    while candidate.exists():
        candidate = repo.parent / (repo.name + '-' + name + '-' + str(number))
        number += 1
    return candidate


def ahead_outside_doforme(repo, base_sha, revision):
    """Commits the run was tested on top of that the PR branch leaves out, other than .doforme-only ones."""
    listed = run_git(repo, 'rev-list', '--max-count=50', base_sha + '..' + revision, '--', '.', ':(exclude).doforme')
    return listed.decode().split()


def plan(repo, run_folder, state, config, issue):
    """Write pr.patch and pr-body.md to the run folder and return the owner's commands."""
    repo, run_folder = Path(repo).resolve(), Path(run_folder).resolve()
    pr = state['results'].get('pr', {})
    if state.get('status') != 'complete' or pr.get('status') != 'complete':
        raise ValueError('A clean PR branch needs a complete run whose PR draft is ready')
    title, body = draft_text(pr['report'])
    before, change = reviewed_change(repo, state, config)
    if not change:
        raise ValueError('The reviewed change is empty: no approved edit path differs from the tested revision')
    current = snapshot(repo)
    moved = sorted(path for path in change if current.get(path) != state['workspace'].get(path))
    if moved:
        raise ValueError('Reviewed files changed in the working tree since Review: ' + ', '.join(moved[:10]))
    patch = patch_for(repo, state['revision'], before, change)
    patch_checked(patch, before, change)
    base = base_branch(repo)
    at_base = tree(repo, base['sha'], sorted(change))
    differs = sorted(path for path in change if at_base.get(path) != before.get(path))
    ahead = ahead_outside_doforme(repo, base['sha'], state['revision'])
    name = 'doforme/' + slug(config['issue_ref'])
    run_git(repo, 'check-ref-format', '--branch', name)
    folder = worktree_folder(repo, 'pr-' + slug(config['issue_ref']))
    patch_path, body_path = run_folder / PATCH_NAME, run_folder / BODY_NAME
    patch_path.write_bytes(patch)
    atomic_text(body_path, body + '\n')
    record = {'contract_version': 1, 'repository': str(repo), 'tested_revision': state['revision'],
              'base': base, 'branch': name, 'title': title,
              'files': {path: (list(value) if value else None) for path, value in sorted(change.items())},
              'patch_digest': digest(patch.decode(errors='replace'))}
    write_json(run_folder / PLAN_NAME, record)
    q = shlex.quote
    build = ['git worktree add -b ' + q(name) + ' ' + q(str(folder)) + ' ' + base['sha'],
             'git -C ' + q(str(folder)) + ' apply --index ' + q(str(patch_path)),
             'git -C ' + q(str(folder)) + ' commit -m ' + q(title)]
    upstream = base['repository']
    publish = {}
    pr_create = ('gh pr create --repo ' + q(upstream or '<owner>/<repo>') + ' --base ' + q(base['branch'])
                 + ' --title ' + q(title) + ' --body-file ' + q(str(body_path)) + ' --draft')
    origin = None
    if base['remote'] == 'upstream':
        try:
            origin = github_name(run_git(repo, 'remote', 'get-url', 'origin').decode())
        except ValueError:
            origin = None
    if origin and origin.lower() != (upstream or '').lower():
        publish['origin_is_your_fork'] = ['git -C ' + q(str(folder)) + ' push -u origin ' + q(name),
                                          pr_create + ' --head ' + q(origin.split('/')[0] + ':' + name)]
    else:
        publish['you_can_push_upstream'] = ['git -C ' + q(str(folder)) + ' push -u ' + q(base['remote']) + ' ' + q(name),
                                            pr_create + ' --head ' + q(name)]
        publish['through_your_fork'] = [
            'gh repo fork --remote --remote-name fork   # once; it also finds a fork you already have',
            'git -C ' + q(str(folder)) + ' push -u fork ' + q(name),
            pr_create + ' --head "$(gh api user --jq .login):' + name + '"']
    notes = ['The branch starts from ' + base['ref'] + ' as this checkout last fetched it (' + base['sha'][:12]
             + '). For a newer one, run git fetch ' + base['remote'] + ' and ask for the PR branch again']
    if differs:
        notes.append(base['ref'] + ' has other content than the tested revision for ' + ', '.join(differs[:10])
                     + '; the patch may not apply, and if it does the branch is not what was reviewed. A new doforme '
                       'run on ' + base['ref'] + ' reviews it there')
    if ahead:
        notes.append('The run was tested on top of ' + str(len(ahead)) + ' commit(s) that change more than .doforme and '
                     'are not on ' + base['ref'] + '; the PR branch leaves them out, so its tests have not run without '
                     'them')
    if not upstream:
        notes.append('The ' + base['remote'] + ' remote is not a GitHub repository; replace <owner>/<repo>')
    return {'status': 'branch_planned', 'base': {k: base[k] for k in ('remote', 'ref', 'sha', 'repository')},
            'branch': name, 'worktree': str(folder), 'title': title, 'files': sorted(change),
            'left_out': '.doforme and every commit between ' + base['ref'] + ' and the tested revision',
            'patch': str(patch_path), 'body_file': str(body_path),
            'run_in': str(repo), 'build_commands': build, 'publish_commands': publish,
            'check': 'After the commit, the branch check compares ' + name + ' with ' + base['ref'] + ' file by file',
            'notes': notes, 'remote_actions': 'none', 'repository_changed': False}


def check(repo, run_folder, state, config, branch):
    """Compare a branch the owner built with the reviewed change: same files, same content, nothing else."""
    repo, run_folder = Path(repo).resolve(), Path(run_folder).resolve()
    if not isinstance(branch, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,199}', branch):
        raise ValueError('Name the local branch to check')
    run_git(repo, 'check-ref-format', '--branch', branch)
    tip = run_git(repo, 'rev-parse', '--verify', 'refs/heads/' + branch + '^{commit}').decode().strip()
    before, change = reviewed_change(repo, state, config)
    base = base_branch(repo)
    fork_point = run_git(repo, 'merge-base', base['sha'], tip).decode().strip()
    start, end = tree(repo, fork_point), tree(repo, tip)
    changed = {path for path in set(start) | set(end) if start.get(path) != end.get(path)}
    extra = sorted(changed - set(change))
    missing = sorted(path for path in change if end.get(path) != change[path])
    commits = run_git(repo, 'rev-list', fork_point + '..' + tip).decode().split()
    problems = []
    rebased = sorted(path for path in change if start.get(path) != before.get(path))
    if rebased:
        problems.append('starts from content other than the tested revision for ' + ', '.join(rebased[:10])
                        + ', so its diff is not the reviewed diff')
    if extra:
        problems.append('carries files outside the reviewed change: ' + ', '.join(extra[:10]))
    if missing:
        problems.append('differs from the reviewed content in: ' + ', '.join(missing[:10]))
    notes = []
    if fork_point != base['sha']:
        notes.append('The branch starts from ' + fork_point[:12] + ', behind the fetched tip of ' + base['ref']
                     + ' (' + base['sha'][:12] + ')')
    return {'status': 'branch_matches' if not problems else 'branch_differs', 'branch': branch, 'tip': tip,
            'base': base['ref'], 'base_sha': base['sha'], 'fork_point': fork_point, 'commits': len(commits),
            'files': sorted(changed), 'problems': problems, 'notes': notes, 'remote_actions': 'none'}
