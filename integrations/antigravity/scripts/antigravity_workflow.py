"""Native Antigravity entry point: reviewed setup and private workflow reports."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine/scripts'))
import guided_workflow as G
import plugin_version
from init_repo import initialize
from antigravity_runtime import runtime_identity


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('init', 'setup', 'probe', 'doctor', 'status', 'issues', 'prepare', 'scope', 'answer',
                                      'recover', *G.ORDER, 'endtoend', 'branch',
                                      'version', 'update'))
    p.add_argument('--repo')
    p.add_argument('--issue')
    p.add_argument('--data-json')
    p.add_argument('--confirm')
    p.add_argument('--storage')
    p.add_argument('--new', action='store_true')
    p.add_argument('--retry', action='store_true')
    p.add_argument('--branch')
    p.add_argument('--source', choices=('auto', 'github', 'local'), default='auto')
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--write', action='store_true')
    mode.add_argument('--inspect', action='store_true')
    p.add_argument('--offline', action='store_true')
    a = p.parse_args()
    try:
        if a.action in ('version', 'update'):
            if a.issue or a.data_json or a.confirm or a.storage or a.retry or a.new or a.write or a.inspect or a.branch:
                raise ValueError('version and update take no issue, proposal or confirmation')
            check = plugin_version.report if a.action == 'version' else plugin_version.update_plan
            print(json.dumps(check(check_remote=not a.offline), indent=2))
            return 0
        if a.offline:
            raise ValueError('--offline only applies to version and update')
        if not a.repo:
            raise ValueError('Choose the repository with --repo')
        repo = G.repository_root(a.repo)
        if a.data_json and len(a.data_json) > 150000:
            raise ValueError('Proposal JSON exceeds size limit')
        if a.branch and a.action != 'branch':
            raise ValueError('--branch only applies to branch')
        if (a.write or a.inspect) and (a.action != 'init' or a.data_json or a.confirm):
            raise ValueError('--write/--inspect only apply to explicit draft init, without setup data or confirmation')
        if a.action == 'init':
            result = initialize(repo, write=a.write) if a.write or a.inspect else G.discover(repo)
        elif a.action == 'setup':
            result = G.setup(repo, G.proposal_json(a.data_json or '{}'), a.confirm)
        elif a.action == 'probe':
            result = G.probe_setup(repo, G.proposal_json(a.data_json or '{}'), a.confirm, a.storage)
        elif a.action == 'doctor':
            result = G.repo_doctor(repo)
            try:
                result['runtime'] = runtime_identity()
            except (ValueError, OSError) as error:
                result['findings'].append({'check': 'antigravity', 'message': str(error)})
            result['supported_stages'] = list(G.ORDER)
        elif a.action == 'status':
            result = G.show(repo, a.issue, a.storage) if a.issue else G.list_sessions(repo, a.storage)
        elif a.action == 'issues':
            result = G.list_issues(repo, a.source, a.issue)
        elif a.action in ('prepare', 'scope', 'answer', 'recover'):
            if not a.issue:
                raise ValueError('Choose an explicit issue before preparing analysis')
            if a.data_json and len(a.data_json) > 150000:
                raise ValueError('Preparation JSON exceeds size limit')
            data = G.proposal_json(a.data_json or '{}')
            if a.action == 'scope':
                result = G.scope(repo, a.issue, data, a.confirm, a.storage)
            elif a.action == 'answer':
                result = G.answer(repo, a.issue, data, a.confirm, a.storage)
            elif a.action == 'recover':
                result = G.recover(repo, a.issue, data, a.confirm, a.storage)
            else:
                result = G.prepare(repo, a.issue, data, a.confirm, a.storage, a.new)
        elif a.action == 'branch':
            if not a.issue or a.data_json or a.confirm:
                raise ValueError('branch takes an explicit issue and, to check it, --branch')
            result = G.branch(repo, a.issue, a.branch, a.storage)
        else:
            if not a.issue:
                raise ValueError('Choose an explicit issue before analysis/planning')
            result = G.run(repo, a.issue, a.action, a.confirm, a.storage, a.retry, runtime='antigravity')
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        print(json.dumps({'status': 'needs_attention', 'message': str(error),
                          'execution': 'not_established', 'next_action': 'Explain the missing prerequisite; never widen permissions or retry silently'}))
        return 2


if __name__ == '__main__':
    sys.exit(main())
