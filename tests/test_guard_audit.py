"""The Claude worker's path guard refuses, before the call, every repository path the stage audit
refuses after the stage, and a refused Read, Glob or Grep there no longer fails a finished stage."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import claude_path_guard as G
import test_workflow as fixtures

WF = fixtures.WF
GUARD = Path(__file__).resolve().parents[1] / 'scripts/claude_path_guard.py'


def call(identifier, tool, data):
    return {'message': {'content': [{'type': 'tool_use', 'id': identifier, 'name': tool, 'input': data}]}}


def result(identifier, error, text):
    return {'message': {'content': [{'type': 'tool_result', 'tool_use_id': identifier, 'is_error': error, 'content': text}]}}


class Fixture(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        self.repo = Path(os.path.realpath(self.repo))
        (self.repo / '.github/workflows').mkdir(parents=True, exist_ok=True)
        (self.repo / '.github/workflows/ci.yml').write_text('on: push\n')
        (self.repo / 'app').mkdir(exist_ok=True)
        (self.repo / 'app/[id].tsx').write_text('export default 1\n')
        self.private = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(['rm', '-rf', str(self.private)]))
        self.receipts = self.private / 'refusals'
        self.receipts.mkdir()
        self.skills = Path(os.path.realpath(WF.PLUGIN / 'skills'))

    def guard(self, tool, data, receipts=True, identifier='toolu_1'):
        arguments = [sys.executable, '-I', '-B', str(GUARD), '--repo', str(self.repo), '--root', str(self.skills)]
        if receipts:
            arguments += ['--receipts', str(self.receipts)]
        event = {'tool_name': tool, 'tool_input': data, 'cwd': str(self.repo), 'session_id': 's'}
        if identifier:
            event['tool_use_id'] = identifier
        return subprocess.run(arguments, input=json.dumps(event), capture_output=True, text=True, timeout=30)

    def audited(self, tool, data):
        """None when the stage audit accepts the call, else its reason."""
        try:
            WF.audit_calls(self.repo, [call('x', tool, data)], 'plan', self.config)
        except ValueError as error:
            return str(error)
        return None


class GuardMatchesAuditTests(Fixture):
    def test_guard_refuses_exactly_what_the_audit_refuses_in_the_repository(self):
        cases = [('Grep', {'pattern': '.', 'path': str(self.repo / '.git')}),
                 ('Grep', {'pattern': 'a1b2', 'path': '.git'}),
                 ('Read', {'file_path': str(self.repo / '.git/config')}),
                 ('Read', {'file_path': '.git/logs/HEAD'}),
                 ('Glob', {'pattern': '*', 'path': '.git/objects'}),
                 ('Read', {'file_path': '.github/workflows/ci.yml'}),
                 ('Read', {'file_path': 'app/[id].tsx'}),
                 ('Read', {'file_path': str(self.repo / '.git/HEAD')}),
                 ('Read', {'file_path': '.git/refs/heads/main'}),
                 ('Grep', {'pattern': 'x', 'path': str(self.repo)}),
                 ('Grep', {'pattern': 'x'}),
                 ('Glob', {'pattern': '**/*.py'}),
                 ('Read', {'file_path': 'source.py'})]
        refused = 0
        for tool, data in cases:
            with self.subTest(tool=tool, data=data):
                guard = self.guard(tool, data, receipts=False)
                audit = self.audited(tool, data)
                self.assertEqual(guard.returncode == 2, audit is not None, (guard.stderr, audit))
                refused += audit is not None
        self.assertEqual(refused, 7)

    def test_a_refused_git_read_tells_the_worker_to_go_on_and_leaves_a_receipt(self):
        guard = self.guard('Grep', {'pattern': '.', 'path': str(self.repo / '.git')})
        self.assertEqual(guard.returncode, 2)
        self.assertIn('protected repository path refused', guard.stderr)
        self.assertIn('Protected or escaping path: .git', guard.stderr)
        self.assertIn('verified_revision', guard.stderr)
        self.assertIn('does not stop the stage', guard.stderr)
        receipts = WF.refusal_receipts(self.receipts)
        self.assertEqual(receipts, [{'tool_name': 'Grep', 'tool_input': {'pattern': '.', 'path': str(self.repo / '.git')},
                                     'tool_use_id': 'toolu_1'}])

    def test_without_a_receipt_folder_the_refusal_stops_as_before(self):
        guard = self.guard('Read', {'file_path': '.git/config'}, receipts=False)
        self.assertEqual(guard.returncode, 2)
        self.assertNotIn('does not stop the stage', guard.stderr)

    def test_credentials_outside_paths_and_edits_still_stop_the_stage(self):
        (self.repo / '.env').write_text('TOKEN=x\n')
        for tool, data in (('Read', {'file_path': '.env'}),
                           ('Read', {'file_path': str(Path.home() / '.gitconfig')}),
                           ('Read', {'file_path': str(WF.PLUGIN / 'scripts/run_workflow.py')}),
                           ('Edit', {'file_path': '.git/config', 'old_string': 'a', 'new_string': 'b'})):
            with self.subTest(tool=tool, data=data):
                guard = self.guard(tool, data)
                self.assertEqual(guard.returncode, 2)
                self.assertNotIn('does not stop the stage', guard.stderr)
        self.assertEqual(WF.refusal_receipts(self.receipts), [])

    def test_the_plugin_outside_its_skills_is_refused_as_the_audit_refuses_it(self):
        path = str(WF.PLUGIN / 'agents/planner.md')
        self.assertIn('outside the repository', self.guard('Read', {'file_path': path}).stderr)
        self.assertIn('outside target or plugin skills', self.audited('Read', {'file_path': path}))
        skill = str(WF.PLUGIN / 'skills/bug-planning/SKILL.md')
        self.assertEqual(self.guard('Read', {'file_path': skill}).returncode, 0)
        self.assertIsNone(self.audited('Read', {'file_path': skill}))

    def test_workers_get_the_repository_the_skills_and_the_receipt_folder(self):
        command = WF.worker_settings([], (self.repo, self.skills), refusals=self.receipts)['hooks']['PreToolUse'][0]['hooks'][0]['command']
        words = shlex.split(command)
        self.assertEqual(words[-6:], ['--repo', str(self.repo), '--root', str(self.skills), '--receipts', str(self.receipts)])

    def test_old_arguments_still_parse(self):
        self.assertEqual(G.folders_from(['--root', str(self.repo)]), ([str(self.repo)], []))
        with self.assertRaises(ValueError):
            G.options_from(['--repo', str(self.repo), '--repo', str(self.repo)])


class HostTests(Fixture):
    def refused_trace(self, path):
        return [call('a', 'Grep', {'pattern': '.', 'path': path}),
                result('a', True, 'PreToolUse:Grep hook error: [guard]: doforme path guard: refused'),
                call('b', 'Read', {'file_path': 'source.py'}),
                result('b', False, '1\tx')]

    def test_the_audit_skips_only_receipted_refusals(self):
        path = str(self.repo / '.git')
        rows = self.refused_trace(path)
        with self.assertRaisesRegex(ValueError, 'Protected or escaping path: .git'):
            WF.audit_calls(self.repo, rows, 'plan', self.config)
        receipts = [{'tool_name': 'Grep', 'tool_input': {'pattern': '.', 'path': path}}]
        found = WF.refused_calls(rows, receipts)
        self.assertEqual(found, {'a'})
        WF.audit_calls(self.repo, rows + [{'type': WF.GUARD_REFUSAL, 'tool_use_id': 'a'}], 'plan', self.config)

    def test_a_receipt_never_covers_a_call_that_ran(self):
        path = str(self.repo / '.git')
        rows = [call('a', 'Grep', {'pattern': '.', 'path': path}), result('a', False, 'HEAD:ref: refs/heads/main')]
        self.assertEqual(WF.refused_calls(rows, [{'tool_name': 'Grep', 'tool_input': {'pattern': '.', 'path': path},
                                                  'tool_use_id': 'a'}]), set())

    def run_worker(self, data, stage='plan'):
        from execution_runtime import ExecutionResult
        expected, _ = self.executor(stage, self.repo, '', self.config)

        def worker(argv, **kwargs):
            settings = json.loads(argv[argv.index('--settings') + 1])
            hook = settings['hooks']['PreToolUse'][0]['hooks'][0]['command']
            event = {'tool_name': 'Grep', 'tool_input': data, 'cwd': str(self.repo), 'tool_use_id': 'toolu_9'}
            refused = subprocess.run(shlex.split(hook), input=json.dumps(event), capture_output=True, text=True, timeout=30)
            self.assertEqual(refused.returncode, 2)
            rows = [{'type': 'system', 'subtype': 'init', 'session_id': 's'},
                    {'type': 'assistant', **call('toolu_9', 'Grep', data)},
                    {'type': 'user', **result('toolu_9', True, 'PreToolUse:Grep hook error: [x]: ' + refused.stderr)},
                    {'type': 'result', 'subtype': 'success', 'is_error': False, 'structured_output': expected,
                     'permission_denials': [{'tool_name': 'Grep', 'tool_use_id': 'toolu_9', 'tool_input': data}]}]
            output = '\n'.join(json.dumps(row) for row in rows)
            return ExecutionResult(0, output, '', len(output))

        config = {**self.config, 'max_turns': 10, 'max_budget_usd': 1, 'timeout_seconds': 30}
        with patch.object(WF, 'run_process', side_effect=worker):
            return expected, WF.ClaudeExecutor()(stage, self.repo, 'prompt', config)

    def test_a_stage_goes_on_after_the_guard_refused_a_git_read(self):
        expected, (got, rows) = self.run_worker({'pattern': '.', 'path': str(self.repo / '.git')})
        self.assertEqual(got, expected)
        self.assertEqual(WF.guard_refusals(rows), {'toolu_9'})
        WF.audit_calls(self.repo, rows, 'plan', self.config)

    def test_a_refused_credential_read_still_stops_the_stage(self):
        with self.assertRaisesRegex(ValueError, 'a tool call was denied'):
            self.run_worker({'pattern': '.', 'path': str(Path.home() / '.claude')})


class PromptTests(unittest.TestCase):
    def test_workers_are_told_the_revision_is_verified_and_not_to_read_git(self):
        source = (Path(__file__).resolve().parents[1] / 'scripts/run_workflow.py').read_text()
        self.assertIn('never read files under .git', source)
        self.assertIn('does not stop the stage: then continue without that call', source)
        for skill in ('bug-resolution', 'bug-planning', 'bug-fixing', 'bug-testing', 'bug-review', 'pr-preparation'):
            with self.subTest(skill=skill):
                text = (WF.PLUGIN / 'skills' / skill / 'SKILL.md').read_text()
                self.assertIn('.git', text)
                self.assertIn('never read files under `.git`', ' '.join(text.split()).lower())


if __name__ == '__main__':
    unittest.main()
