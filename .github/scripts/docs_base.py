"""Pick the revision the documentation check compares history against.

A pull request is checked against its base. A push to the default branch is
checked against the commit it replaced, so every push there must keep the
earlier history as a prefix. A push to any other branch is checked against
where it leaves the default branch (the merge base), the same comparison its
pull request makes once the branch is up to date. Comparing such a branch with
its own previous head would fail after it merges a newer default branch,
because the default branch's entries then come before the branch's own entry.
Prints the revision, or nothing when only the generated documents are checked.
"""
import argparse
import re
import subprocess
import sys

ZERO = re.compile(r'0{40,64}')


def git(root, *args):
    return subprocess.run(['git', '-C', root, *args], check=True,
                          capture_output=True, text=True).stdout.strip()


def base(root, event, ref, default_branch, before='', pr_base='', head='HEAD'):
    if event == 'pull_request':
        return pr_base
    if event != 'push':
        return ''
    if ref == 'refs/heads/' + default_branch and before and not ZERO.fullmatch(before):
        return before
    try:
        return git(root, 'merge-base', head, 'refs/remotes/origin/' + default_branch)
    except subprocess.CalledProcessError:
        # No shared history with the default branch: fall back to the old head.
        return before


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', default='.')
    parser.add_argument('--event', required=True)
    parser.add_argument('--ref', default='')
    parser.add_argument('--default-branch', required=True)
    parser.add_argument('--before', default='')
    parser.add_argument('--pr-base', default='')
    parser.add_argument('--head', default='HEAD')
    args = parser.parse_args(argv)
    print(base(args.root, args.event, args.ref, args.default_branch,
               args.before, args.pr_base, args.head))
    return 0


if __name__ == '__main__':
    sys.exit(main())
