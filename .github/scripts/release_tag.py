"""Name the tag for the plugin version on master and the commit it belongs on.

The tag goes on the first commit of master's first-parent history whose
.claude-plugin/plugin.json carries the current version, so a later docs-only
merge that keeps the version does not move it. Prints tag=... and sha=... lines
for $GITHUB_OUTPUT. Reads Git only; creating the tag is left to the workflow.
"""
import argparse
import json
import re
import subprocess
import sys

MANIFEST = '.claude-plugin/plugin.json'
VERSION = re.compile(r'[0-9]+\.[0-9]+\.[0-9]+')


def git(root, *args):
    return subprocess.run(['git', '-C', root, *args], check=True,
                          capture_output=True, text=True).stdout


def version_at(root, commit):
    version = json.loads(git(root, 'show', f'{commit}:{MANIFEST}')).get('version')
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError(f'{MANIFEST} at {commit[:12]} has no X.Y.Z version')
    return version


def release(root, head):
    head = git(root, 'rev-parse', '--verify', f'{head}^{{commit}}').strip()
    current = version_at(root, head)
    chosen = head
    for commit in git(root, 'rev-list', '--first-parent', head, '--', MANIFEST).split():
        if version_at(root, commit) != current:
            break
        chosen = commit
    return 'v' + current, chosen


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', default='.')
    parser.add_argument('--head', default='HEAD')
    args = parser.parse_args(argv)
    try:
        tag, sha = release(args.root, args.head)
    except (subprocess.CalledProcessError, ValueError, json.JSONDecodeError) as error:
        print(f'release_tag: {error}', file=sys.stderr)
        return 1
    print(f'tag={tag}')
    print(f'sha={sha}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
