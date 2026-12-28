"""A Fix of test files only, which the owner accepted may pass from the start.

In a real run the owner asked for a guard assertion that pins current output after a
Review finding, and accepted in the Plan answers that it passes from the start. Plan
predicted no failing run, both approved test commands passed, and Fix still stopped
blocked because its order demands a red run first, so Test, Review and the PR draft
never ran. The owner's scope approval can now say test_only; the host then accepts a
Fix with no red run, but only for test files, and every report says there is no
fail-before proof.
"""
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import guided_workflow as G
import repo_policy as P
import test_workflow as fixtures

WF = fixtures.WF
TEST = 'Tests/LibTests/ViewTests.swift'
SOURCE = 'Sources/Lib/Serializer.swift'
COMMAND = 'xcodebuild test -scheme Lib'
GREEN = 'Test Suite \'All tests\' passed.\n\t Executed 52 tests, with 0 failures (0 unexpected) in 0.4 seconds\n** TEST SUCCEEDED **'
EMPTY = 'Test Suite \'Selected tests\' passed.\n\t Executed 0 tests, with 0 failures (0 unexpected) in 0.0 seconds\n** TEST SUCCEEDED **'
RED = 'Exit code 65\nViewTests.swift:12: error: XCTAssertEqual failed\n\t Executed 8 tests, with 1 failure\n** TEST FAILED **'


def call(ident, name, data):
    return {'message': {'content': [{'type': 'tool_use', 'id': ident, 'name': name, 'input': data}]}}


def result(ident, error, content):
    return {'message': {'content': [{'type': 'tool_result', 'tool_use_id': ident, 'is_error': error, 'content': content}]}}


def rows(*events):
    trace = []
    for index, (kind, value) in enumerate(events):
        ident = 'c' + str(index)
        if kind == 'edit':
            trace.append(call(ident, 'Edit', {'file_path': value, 'old_string': 'a', 'new_string': 'b'}))
        else:
            trace += [call(ident, 'Bash', {'command': COMMAND}), result(ident, value == RED, value)]
    return trace


class ConfigTests(unittest.TestCase):
    def setUp(self):
        fixtures.WorkflowTests.setUp(self)

    def checked(self, **changes):
        return P.config_checked(self.repo, {**self.config, 'test_commands': ['python3 -m unittest'], **changes})

    def test_test_only_takes_test_files_only(self):
        self.assertTrue(self.checked(edit_paths=['tests/test_source.py'], test_only=True)['test_only'])
        with self.assertRaisesRegex(ValueError, 'source.py is not a test file.*red run'):
            self.checked(edit_paths=['tests/test_source.py', 'source.py'], test_only=True)
        with self.assertRaisesRegex(ValueError, 'exact test files'):
            self.checked(edit_paths=[], test_only=True)
        with self.assertRaisesRegex(ValueError, 'true or false'):
            self.checked(edit_paths=['tests/test_source.py'], test_only='yes')
        self.assertNotIn('test_only', self.checked(test_only=False))


class ValidationTests(unittest.TestCase):
    config = {'test_commands': [COMMAND], 'edit_paths': [TEST], 'test_only': True}

    def test_a_test_only_fix_needs_no_red_run(self):
        WF.validation_checked(rows(('edit', TEST), ('run', GREEN)), 'fix', self.config)
        with self.assertRaisesRegex(ValueError, 'red-before'):
            WF.validation_checked(rows(('edit', TEST), ('run', GREEN)), 'fix', {'test_commands': [COMMAND]})

    def test_a_test_only_fix_that_edits_source_fails_even_after_a_red_run(self):
        for events in ((('edit', SOURCE), ('run', GREEN)),
                       (('edit', TEST), ('run', RED), ('edit', SOURCE), ('run', GREEN))):
            with self.subTest(events=events), self.assertRaisesRegex(ValueError, 'test-only Fix edited.*Serializer'):
                WF.validation_checked(rows(*events), 'fix', self.config)

    def test_a_test_only_fix_must_pass_after_its_last_edit(self):
        with self.assertRaisesRegex(ValueError, 'after its last passing run'):
            WF.validation_checked(rows(('run', GREEN), ('edit', TEST)), 'fix', self.config)
        with self.assertRaisesRegex(ValueError, 'actual final successful'):
            WF.validation_checked(rows(('edit', TEST), ('run', RED)), 'fix', self.config)

    def test_a_passing_run_that_executed_no_tests_counts_for_nothing(self):
        for stage, config in (('fix', self.config), ('test', {'test_commands': [COMMAND]})):
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, 'executed no tests.*test filter'):
                WF.validation_checked(rows(('edit', TEST), ('run', EMPTY)), stage, config)
        # A bundle with no tests beside one that ran tests is a real run.
        WF.validation_checked(rows(('run', EMPTY + '\n' + GREEN)), 'test', {'test_commands': [COMMAND]})
        self.assertTrue(WF.no_tests_executed('Ran 0 tests in 0.000s\n\nOK'))
        self.assertFalse(WF.no_tests_executed('Ran 3 tests in 0.010s\n\nOK'))
        self.assertFalse(WF.no_tests_executed('3 synthetic checks OK'))


class AcceptedReportTests(unittest.TestCase):
    def test_the_host_report_of_an_accepted_test_only_fix_claims_no_red_run(self):
        evidence = [{'command': COMMAND, 'assertion_failure': False, 'exit_code': 0}]
        config = {'test_commands': [COMMAND], 'edit_paths': [TEST], 'artifact_paths': [], 'issue_ref': 'inline'}
        plain = WF.accepted_fix_report('turn_limit', [TEST], evidence, config, 'abc')
        self.assertIn('a test failed on the old code', plain)
        report = WF.accepted_fix_report('turn_limit', [TEST], evidence, {**config, 'test_only': True}, 'abc')
        self.assertNotIn('a test failed on the old code', report)
        self.assertIn('no_red_run_by_owner_decision: yes', report)
        self.assertIn('no fail-before proof', report)


class PipelineTests(unittest.TestCase):
    run_pipeline = fixtures.WorkflowTests.run_pipeline

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        (self.repo / 'tests').mkdir()
        (self.repo / 'tests/test_source.py').write_text('import unittest\n')
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'tests'], cwd=self.repo, check=True)
        self.config = {**self.config, 'edit_paths': ['tests/test_source.py'], 'test_only': True}
        self.prompts = {}

    def green_only(self, stage, repo, prompt, config):
        self.prompts[stage] = prompt
        result, _ = fixtures.WorkflowTests.executor(self, stage, repo, prompt, config)
        trace = []
        if stage in ('fix', 'test'):
            trace = [call('g', 'Bash', {'command': config['test_commands'][0]}),
                     result_row('g', 'Ran 3 tests in 0.010s\n\nOK')]
        return result, trace

    def test_a_test_only_run_reaches_the_pr_draft_and_says_there_is_no_fail_before_proof(self):
        state = self.run_pipeline(self.green_only, allow_fix=True, allow_execution=True)
        self.assertEqual(state['status'], 'complete')
        self.assertEqual(self.calls, list(WF.ORDER))
        fix = self.prompts['fix']
        self.assertIn('test-only change', fix)
        self.assertNotIn('Fix order, enforced by the host', fix)
        self.assertIn('"test_only": true', fix)
        for stage in ('test', 'review', 'pr'):
            self.assertIn('no fail-before proof', self.prompts[stage])
        self.assertNotIn('no fail-before proof', self.prompts['analyze'])
        report = state['results']['fix']['report']
        self.assertIn('no_red_run_by_owner_decision: yes', report)
        self.assertIn('There is no fail-before proof', report)
        saved = (self.base / 'output' / 'fix.md').read_text()
        self.assertIn('no_red_run_by_owner_decision: yes', saved)

    def test_without_test_only_the_same_run_stops_at_fix(self):
        self.config.pop('test_only')
        state = self.run_pipeline(self.green_only, allow_fix=True, allow_execution=True)
        self.assertEqual(state['status'], 'failed')
        self.assertEqual(state['stopped_stage'], 'fix')
        self.assertIn('red-before', state['reason'])
        self.assertIn('Fix order, enforced by the host', self.prompts['fix'])


def result_row(ident, content):
    return result(ident, False, content)


class GuidedTests(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        (self.repo / 'tests').mkdir()
        (self.repo / 'tests/test_source.py').write_text('import unittest\n')
        (self.repo / 'docs/bugs').mkdir(parents=True)
        (self.repo / 'docs/bugs/BUG-301-example.md').write_text('Reported bug')
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'fixture sources'], cwd=self.repo, check=True)
        self.root = self.base / 'private-state'
        self.issue = 'BUG-301'
        data = {'requirements': ['requirements.md']}
        preview = G.prepare(self.repo, self.issue, data, root=self.root)
        G.prepare(self.repo, self.issue, data, preview['digest'], self.root)
        self.endtoend(self.executor)
        self.guard = {'edit_paths': ['tests/test_source.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}

    def endtoend(self, executor):
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        return G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=executor)

    def scope(self, data):
        preview = G.scope(self.repo, self.issue, data, root=self.root)
        G.scope(self.repo, self.issue, data, preview['digest'], self.root)
        return preview

    def guard_only(self, stage, repo, prompt, config):
        result, trace = self.executor(stage, repo, prompt, config)
        if stage in ('fix', 'test'):
            trace = [call('g', 'Bash', {'command': config['test_commands'][0]}), result_row('g', '3 synthetic checks OK')]
            if stage == 'fix' and not config.get('test_only'):
                # What the worker does under the red-run rule when the guard passes from the start.
                result.update(status='blocked', technical_validation='passed_scoped',
                              report='regression_red_run blocked: the guard passes on unchanged source')
        return result, trace

    def test_scope_shows_test_only_and_refuses_it_for_source(self):
        with self.assertRaisesRegex(ValueError, 'source.py is not a test file'):
            G.scope(self.repo, self.issue, {**self.guard, 'edit_paths': ['source.py'], 'test_only': True}, root=self.root)
        with self.assertRaisesRegex(ValueError, 'exact edit_paths'):
            G.scope(self.repo, self.issue, {**self.guard, 'red_run': False}, root=self.root)
        preview = G.scope(self.repo, self.issue, {**self.guard, 'test_only': True}, root=self.root)
        self.assertEqual(preview['test_only']['red_run'], 'not required')
        self.assertIn('no fail-before proof', preview['test_only']['meaning'])
        self.assertTrue(preview['config']['test_only'])
        G.scope(self.repo, self.issue, {**self.guard, 'test_only': True}, preview['digest'], self.root)
        # The next scope card asks again: a card without it takes test_only away.
        again = G.scope(self.repo, self.issue, self.guard, root=self.root)
        self.assertNotIn('test_only', again)
        self.assertNotIn('test_only', again['config'])

    def test_a_guard_fix_blocked_for_its_red_run_finishes_after_a_test_only_scope(self):
        self.scope(self.guard)
        state = self.endtoend(self.guard_only)
        self.assertEqual((state['status'], state['summary']['stages']['fix']), ('blocked', 'blocked'))
        preview = self.scope({**self.guard, 'test_only': True})
        self.assertEqual(preview['after_fix']['reruns'], ['fix', 'test', 'review', 'pr'])
        state = self.endtoend(self.guard_only)
        self.assertEqual(state['status'], 'complete')
        folder, saved = G.session(self.repo, self.issue, self.root)
        self.assertTrue(saved['config']['test_only'])
        self.assertIn('no_red_run_by_owner_decision: yes', (folder / 'run' / 'fix.md').read_text())


if __name__ == '__main__':
    unittest.main()
