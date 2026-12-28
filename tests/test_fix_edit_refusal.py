"""In Fix, an edit the guards refuse before it runs (outside the approved edit paths, with a tool the
audit does not allow, or source before the red run) no longer stops the stage: the worker is told to go
on without it, and the post-stage audit and the snapshot check still fail an edit that landed."""
import io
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
import claude_order_guard as O
import test_workflow as fixtures

WF = fixtures.WF
TEST = 'tests/test_source.py'
COMMAND = 'python3 -m unittest'
RED = 'Exit code 1\nFAILED (failures=1)\nAssertionError: synthetic mismatch'
GREEN = 'OK'


def call(identifier, tool, data):
    return {'message': {'content': [{'type': 'tool_use', 'id': identifier, 'name': tool, 'input': data}]}}


def result(identifier, error, text):
    return {'message': {'content': [{'type': 'tool_result', 'tool_use_id': identifier, 'is_error': error, 'content': text}]}}


class Fixture(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        self.repo = Path(os.path.realpath(self.repo))
        (self.repo / 'tests').mkdir()
        (self.repo / TEST).write_text('import unittest\n')
        (self.repo / 'other.py').write_text('other\n')
        (self.repo / '.github/workflows').mkdir(parents=True)
        (self.repo / '.github/workflows/ci.yml').write_text('on: push\n')
        for command in (['git', 'add', '.'], ['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                              'commit', '-qm', 'files']):
            subprocess.run(command, cwd=self.repo, check=True)
        self.config = {**self.config, 'edit_paths': ['source.py', TEST], 'test_commands': [COMMAND]}
        private = tempfile.TemporaryDirectory()
        self.addCleanup(private.cleanup)
        self.private = Path(os.path.realpath(private.name))
        self.receipts = self.private / 'refusals'
        self.receipts.mkdir()
        self.skills = Path(os.path.realpath(WF.PLUGIN / 'skills'))
        self.gate = WF.order_gate(self.private, self.repo, self.config, self.receipts, (self.repo, self.skills))

    def hook(self, tool, data, gate=None, identifier='toolu_1'):
        """The order guard's exit code and message, called as Claude Code calls it."""
        event = {'tool_name': tool, 'tool_input': data, 'cwd': str(self.repo), 'session_id': 's', 'tool_use_id': identifier}
        stderr, original = io.StringIO(), sys.stderr
        sys.stderr = stderr
        try:
            code = O.main(['--gate', str(gate or self.gate)], io.StringIO(json.dumps(event)))
        finally:
            sys.stderr = original
        return code, stderr.getvalue()

    def unlock(self):
        self.assertEqual(self.hook('Bash', {'command': COMMAND})[0], 0)

    def audited(self, tool, data):
        """None when the Fix audit accepts the call, else its reason."""
        try:
            WF.audit_calls(self.repo, [call('x', tool, data)], 'fix', self.config)
        except ValueError as error:
            return str(error)
        return None


class EditGuardMatchesAuditTests(Fixture):
    def test_guard_refuses_exactly_the_edits_the_audit_refuses(self):
        self.unlock()  # Order apart: every case here is after the red run.
        edit = {'old_string': 'a', 'new_string': 'b'}
        cases = [('Edit', {'file_path': str(self.repo / 'source.py'), **edit}),
                 ('Edit', {'file_path': 'source.py', **edit}),
                 ('Write', {'file_path': str(self.repo / TEST), 'content': 'x'}),
                 ('Edit', {'file_path': str(self.repo / 'other.py'), **edit}),
                 ('Write', {'file_path': 'other.py', 'content': 'x'}),
                 ('Write', {'file_path': 'tests/test_new.py', 'content': 'x'}),
                 ('Edit', {'file_path': str(self.repo / '../outside.py'), **edit}),
                 ('Edit', {'file_path': '~/notes.py', **edit}),
                 ('MultiEdit', {'file_path': str(self.repo / 'source.py'), 'edits': []}),
                 ('NotebookEdit', {'notebook_path': str(self.repo / 'source.py'), 'new_source': 'x'})]
        refused = 0
        for tool, data in cases:
            with self.subTest(tool=tool, data=data):
                code, message = self.hook(tool, data)
                audit = self.audited(tool, data)
                self.assertEqual(code == 2, audit is not None, (message, audit))
                refused += audit is not None
        self.assertEqual(refused, 7)

    def test_an_edit_outside_the_scope_tells_the_worker_to_go_on_and_leaves_a_receipt(self):
        self.unlock()
        data = {'file_path': str(self.repo / 'other.py'), 'old_string': 'other', 'new_string': 'changed'}
        code, message = self.hook('Edit', data)
        self.assertEqual(code, 2)
        self.assertIn('doforme edit guard: outside the approved edit paths: other.py', message)
        self.assertIn('finish with status blocked and name that path', message)
        self.assertIn('does not stop the stage', message)
        self.assertEqual(WF.refusal_receipts(self.receipts),
                         [{'tool_name': 'Edit', 'tool_input': data, 'tool_use_id': 'toolu_1'}])
        self.assertEqual((self.repo / 'other.py').read_text(), 'other\n')

    def test_a_source_edit_before_the_red_run_goes_on_too(self):
        code, message = self.hook('Edit', {'file_path': 'source.py', 'old_string': 'a', 'new_string': 'b'})
        self.assertEqual(code, 2)
        self.assertIn('doforme order guard: source.py is source', message)
        self.assertIn('does not stop the stage', message)
        self.assertEqual(len(WF.refusal_receipts(self.receipts)), 1)

    def test_what_the_path_guard_refuses_still_stops_the_stage(self):
        (self.repo / '.env').write_text('TOKEN=x\n')
        self.unlock()
        for data in ({'file_path': '.env', 'content': 'x'},
                     {'file_path': str(self.repo / '.github/workflows/ci.yml'), 'content': 'x'},
                     {'file_path': str(Path.home() / '.bashrc'), 'content': 'x'}):
            with self.subTest(data=data):
                code, message = self.hook('Write', data)
                self.assertEqual(code, 2)
                self.assertNotIn('does not stop the stage', message)
        self.assertEqual(WF.refusal_receipts(self.receipts), [])
        # The plugin's skills are a path guard root, so an edit there is the edit guard's alone to refuse.
        skill = str(self.skills / 'bug-fixing/SKILL.md')
        self.assertIn('does not stop the stage', self.hook('Write', {'file_path': skill, 'content': 'x'})[1])

    def test_without_a_receipt_folder_a_refusal_stops_as_before(self):
        (self.private / 'old').mkdir()
        gate = WF.order_gate(self.private / 'old', self.repo, self.config)
        code, message = self.hook('Edit', {'file_path': 'other.py', 'old_string': 'a', 'new_string': 'b'}, gate)
        self.assertEqual(code, 2)
        self.assertNotIn('does not stop the stage', message)
        self.assertEqual(WF.refusal_receipts(self.receipts), [])

    def test_the_fix_prompt_says_when_to_go_on(self):
        self.assertIn('edit guard', WF.FIX_ORDER)
        self.assertIn('finish blocked and name the path', WF.FIX_ORDER)
        source = (Path(__file__).resolve().parents[1] / 'scripts/run_workflow.py').read_text()
        self.assertIn('path guard, edit guard or order guard refusal that says it does not stop the stage', source)


class HostTests(Fixture):
    def fix_rows(self, refused_edit, refusal_row=True):
        """A Fix trace: test edited, one refused edit, red run, source edited, green run."""
        rows = [call('t', 'Write', {'file_path': str(self.repo / TEST), 'content': 'x'}), result('t', False, 'ok'),
                call('r', *refused_edit),
                result('r', True, 'PreToolUse:Edit hook error: doforme edit guard: refused. This refusal does not stop the stage'),
                call('b1', 'Bash', {'command': COMMAND}), result('b1', True, RED),
                call('s', 'Edit', {'file_path': str(self.repo / 'source.py'), 'old_string': 'a', 'new_string': 'b'}),
                result('s', False, 'ok'),
                call('b2', 'Bash', {'command': COMMAND}), result('b2', False, GREEN)]
        return rows + ([{'type': WF.GUARD_REFUSAL, 'tool_use_id': 'r'}] if refusal_row else [])

    def test_a_refused_out_of_scope_edit_passes_the_audit_only_with_its_host_row(self):
        refused = ('Edit', {'file_path': str(self.repo / 'other.py'), 'old_string': 'a', 'new_string': 'b'})
        WF.audit_calls(self.repo, self.fix_rows(refused), 'fix', self.config)
        WF.validation_checked(self.fix_rows(refused), 'fix', self.config, self.repo)
        with self.assertRaisesRegex(ValueError, 'Unscoped edit tool call: outside the approved edit paths: other.py'):
            WF.audit_calls(self.repo, self.fix_rows(refused, refusal_row=False), 'fix', self.config)

    def test_a_refused_source_edit_before_the_red_run_is_not_counted_as_the_first_source_edit(self):
        refused = ('Edit', {'file_path': str(self.repo / 'source.py'), 'old_string': 'a', 'new_string': 'b'})
        WF.validation_checked(self.fix_rows(refused), 'fix', self.config, self.repo)
        with self.assertRaisesRegex(ValueError, 'source before a red test run'):
            WF.validation_checked(self.fix_rows(refused, refusal_row=False), 'fix', self.config, self.repo)

    def test_a_refused_edit_after_the_last_green_run_does_not_need_another_run(self):
        rows = self.fix_rows(('Edit', {'file_path': 'x', 'old_string': 'a', 'new_string': 'b'}), refusal_row=False)
        rows += [call('late', 'Edit', {'file_path': str(self.repo / 'other.py'), 'old_string': 'a', 'new_string': 'b'}),
                 result('late', True, 'doforme edit guard: refused'), {'type': WF.GUARD_REFUSAL, 'tool_use_id': 'late'}]
        WF.green_after_last_edit(rows, self.config)
        with self.assertRaisesRegex(ValueError, 'after its last passing run'):
            WF.green_after_last_edit(rows[:-1], self.config)

    def test_a_receipt_never_covers_an_edit_that_ran(self):
        data = {'file_path': str(self.repo / 'other.py'), 'old_string': 'a', 'new_string': 'b'}
        rows = [call('a', 'Edit', data), result('a', False, 'The file has been updated')]
        self.assertEqual(WF.refused_calls(rows, [{'tool_name': 'Edit', 'tool_input': data, 'tool_use_id': 'a'}]), set())

    def run_worker(self, tool, data):
        """The Claude executor's Fix, with Claude Code faked: it runs every PreToolUse hook on one call."""
        from execution_runtime import ExecutionResult
        expected, _ = self.executor('fix', self.repo, '', self.config)

        def worker(argv, **kwargs):
            settings = json.loads(argv[argv.index('--settings') + 1])
            event = {'tool_name': tool, 'tool_input': data, 'cwd': str(self.repo), 'session_id': 's', 'tool_use_id': 'toolu_9'}
            codes, messages = [], ''
            for entry in settings['hooks']['PreToolUse']:
                if tool in entry['matcher'].split('|'):
                    ran = subprocess.run(shlex.split(entry['hooks'][0]['command']), input=json.dumps(event),
                                         capture_output=True, text=True, timeout=30)
                    codes.append(ran.returncode)
                    messages += ran.stderr
            self.assertIn(2, codes)
            rows = [{'type': 'system', 'subtype': 'init', 'session_id': 's'},
                    {'type': 'assistant', **call('toolu_9', tool, data)},
                    {'type': 'user', **result('toolu_9', True, 'PreToolUse:' + tool + ' hook error: ' + messages)},
                    {'type': 'result', 'subtype': 'success', 'is_error': False, 'structured_output': expected,
                     'permission_denials': [{'tool_name': tool, 'tool_use_id': 'toolu_9', 'tool_input': data}]}]
            output = '\n'.join(json.dumps(row) for row in rows)
            return ExecutionResult(0, output, '', len(output))

        config = {**self.config, 'max_turns': 10, 'max_budget_usd': 1, 'timeout_seconds': 30}
        with patch.object(WF, 'run_process', side_effect=worker):
            return expected, WF.ClaudeExecutor()('fix', self.repo, 'prompt', config)

    def test_a_fix_goes_on_after_the_guard_refused_an_out_of_scope_edit(self):
        data = {'file_path': str(self.repo / 'other.py'), 'old_string': 'other', 'new_string': 'changed'}
        expected, (got, rows) = self.run_worker('Write', {'file_path': data['file_path'], 'content': 'changed'})
        self.assertEqual(got, expected)
        self.assertEqual(WF.guard_refusals(rows), {'toolu_9'})
        WF.audit_calls(self.repo, rows, 'fix', self.config)
        self.assertEqual((self.repo / 'other.py').read_text(), 'other\n')

    def test_a_refused_credential_edit_still_stops_the_fix(self):
        (self.repo / '.env').write_text('TOKEN=x\n')
        with self.assertRaisesRegex(ValueError, 'a tool call was denied'):
            self.run_worker('Write', {'file_path': str(self.repo / '.env'), 'content': 'x'})

    def test_an_out_of_scope_change_that_landed_still_fails_the_stage(self):
        def landed(stage, repo, prompt, config):
            if stage == 'fix':
                (repo / 'other.py').write_text('changed\n')
            return self.executor(stage, repo, prompt, config)
        state = WF.pipeline(self.repo, self.config, self.base / 'output', executor=landed, allow_fix=True, allow_execution=True)
        self.assertEqual(state['status'], 'failed')
        self.assertIn('other.py', state['reason'])


if __name__ == '__main__':
    unittest.main()
