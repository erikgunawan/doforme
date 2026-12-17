"""Claude Code saves a long tool result (a Gradle run) to a file and names it.

The worker may read that file when an earlier result in the same stage named it,
and the validation evidence is judged from the saved output.
"""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import repo_policy as P
import test_workflow as fixtures

WF = fixtures.WF


class SavedOutputTests(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor
    run_pipeline = fixtures.WorkflowTests.run_pipeline

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        self.config_dir = (self.base / 'claude-config').resolve()
        self.results = self.config_dir / 'projects/-target/session/tool-results'
        self.results.mkdir(parents=True)
        (self.config_dir / '.credentials.json').write_text('CANARY')
        environment = patch.dict(os.environ, {'CLAUDE_CONFIG_DIR': str(self.config_dir)})
        environment.start()
        self.addCleanup(environment.stop)

    def saved(self, name, text):
        path = self.results / name
        path.write_text(text)
        return path

    def note(self, path):
        return ('<persisted-output>\nOutput too large (212.4KB). Full output saved to: ' + str(path) +
                '\n\nPreview (first 2KB):\n> Task :richeditor-compose:compileKotlinDesktop\n</persisted-output>')

    @staticmethod
    def call(ident, name, data):
        return {'message': {'content': [{'type': 'tool_use', 'id': ident, 'name': name, 'input': data}]}}

    @staticmethod
    def result(ident, error, content):
        return {'message': {'content': [{'type': 'tool_result', 'tool_use_id': ident, 'is_error': error, 'content': content}]}}

    def test_only_saved_output_inside_the_configuration_folder_counts(self):
        path = self.saved('a.txt', 'x')
        self.assertTrue(P.claude_tool_results(path))
        self.assertEqual(P.saved_output_paths(self.note(path)), [str(path)])
        self.assertFalse(P.claude_tool_results(self.config_dir / '.credentials.json'))
        self.assertFalse(P.claude_tool_results(self.base / 'elsewhere/tool-results/a.txt'))
        self.assertEqual(P.saved_output_paths('saved to: /tmp/tool-results/a.txt'), [])

    def test_a_named_saved_output_may_be_read(self):
        path = self.saved('b.txt', 'BUILD SUCCESSFUL')
        command = self.config['test_commands'][0]
        rows = [self.call('t', 'Bash', {'command': command}), self.result('t', False, self.note(path)),
                self.call('r', 'Read', {'file_path': str(path)})]
        WF.audit_calls(self.repo, rows, 'test', self.config)

    def test_an_unnamed_saved_output_or_another_config_file_is_refused(self):
        other = self.saved('other.txt', 'from another session')
        for path in (other, self.config_dir / '.credentials.json'):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'outside target'):
                WF.audit_calls(self.repo, [self.call('r', 'Read', {'file_path': str(path)})], 'test', self.config)
        path = self.saved('c.txt', 'x')
        rows = [self.result('t', False, self.note(path)), self.call('g', 'Glob', {'path': str(path.parent), 'pattern': '*'})]
        with self.assertRaisesRegex(ValueError, 'outside target'):
            WF.audit_calls(self.repo, rows, 'test', self.config)
        rows = [self.call('g', 'Grep', {'path': str(other), 'pattern': 'x'})]
        with self.assertRaisesRegex(ValueError, 'outside target'):
            WF.audit_calls(self.repo, rows, 'test', self.config)

    def test_a_named_saved_output_may_be_searched(self):
        # compose-rich-editor #885, session-6: the fixer searched the saved Gradle output for BUILD SUCCESSFUL.
        path = self.saved('d.txt', 'BUILD SUCCESSFUL in 44s')
        command = self.config['test_commands'][0]
        rows = [self.call('t', 'Bash', {'command': command}), self.result('t', False, self.note(path)),
                self.call('g', 'Grep', {'path': str(path), 'pattern': 'BUILD (SUCCESSFUL|FAILED)|tests completed'})]
        WF.audit_calls(self.repo, rows, 'fix', self.config)
        with self.assertRaisesRegex(ValueError, 'outside target'):
            WF.audit_calls(self.repo, rows, 'fix', self.config, runtime='antigravity')

    def test_a_refusal_names_the_tool_and_path(self):
        outside = str(self.base / 'elsewhere.txt')
        with self.assertRaises(ValueError) as caught:
            WF.audit_calls(self.repo, [self.call('g', 'Grep', {'path': outside, 'pattern': 'x'})], 'fix', self.config)
        self.assertEqual(str(caught.exception), 'Read/search outside target or plugin skills: Grep ' + outside)

    def test_evidence_is_judged_from_the_saved_output(self):
        red = self.saved('red.txt', 'MarkBackgroundColorHtmlTest > markDataColorOnly FAILED\n'
                                    '    org.opentest4j.AssertionFailedError at MarkTest.kt:12\n'
                                    '11 tests completed, 9 failed\nBUILD FAILED\n')
        command = self.config['test_commands'][0]
        rows = [self.call('a', 'Bash', {'command': command}), self.result('a', True, 'Exit code 1\n' + self.note(red))]
        evidence = WF.validation_evidence(rows, self.config)
        self.assertEqual(evidence[0]['exit_code'], 1)
        self.assertTrue(evidence[0]['assertion_failure'])
        self.assertIn('markDataColorOnly FAILED', evidence[0]['output'])

    def test_an_exit_code_kept_only_in_the_saved_output_is_read(self):
        red = self.saved('red2.txt', 'Exit code 1\n' + 'x\n' * 120000 + 'check FAILED\nAssertionError: no\n')
        command = self.config['test_commands'][0]
        rows = [self.call('a', 'Bash', {'command': command}), self.result('a', True, self.note(red))]
        evidence = WF.validation_evidence(rows, self.config)
        self.assertEqual(evidence[0]['exit_code'], 1)
        self.assertTrue(evidence[0]['assertion_failure'])

    def test_fix_passes_when_the_red_run_was_saved_and_read(self):
        red = self.saved('fix-red.txt', 'SyntheticTest > check FAILED\nAssertionError: synthetic mismatch\nBUILD FAILED\n')

        def executor(stage, repo, prompt, config):
            result, trace = self.executor(stage, repo, prompt, config)
            if stage == 'fix':
                command = config['test_commands'][0]
                trace = [self.call('s', 'Bash', {'command': command}),
                         self.result('s', True, 'Exit code 1\n' + self.note(red)),
                         self.call('r', 'Read', {'file_path': str(red)}),
                         *trace[2:]]
            return result, trace
        result = self.run_pipeline(executor, allow_fix=True, allow_execution=True)
        self.assertEqual(result['status'], 'complete')


if __name__ == '__main__':
    unittest.main()
