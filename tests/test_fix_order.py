"""Fix shows its regression red on the old source before it edits source.

compose-rich-editor #885, session-7: the fixer edited source and created a new
source file, then wrote the tests and ran them once, green. Nothing showed that
the tests catch the bug, so the stage failed after all its work.
"""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import claude_order_guard as G
import repo_policy as P
import test_workflow as fixtures

WF = fixtures.WF
TEST = 'richeditor-compose/src/commonTest/kotlin/parser/html/Issue885MarkColorHtmlTest.kt'
SOURCE = 'richeditor-compose/src/commonMain/kotlin/parser/html/CssDecoder.kt'


def call(ident, name, data):
    return {'message': {'content': [{'type': 'tool_use', 'id': ident, 'name': name, 'input': data}]}}


def result(ident, error, content):
    return {'message': {'content': [{'type': 'tool_result', 'tool_use_id': ident, 'is_error': error, 'content': content}]}}


RED = 'Exit code 1\nIssue885MarkColorHtmlTest > markKeepsColor FAILED\nAssertionError: expected red\nBUILD FAILED'
GREEN = 'BUILD SUCCESSFUL in 44s'


class TestPathTests(unittest.TestCase):
    def test_test_files_and_source_sets_are_told_apart(self):
        for name in (TEST, 'tests/test_policy.py', 'pkg/run_test.go', 'Tests/SwiftSoupTests/NodeTests.swift',
                     'src/app.test.ts', 'app/src/test/java/FooTest.java', 'app/src/androidTest/java/A.kt'):
            self.assertTrue(P.test_path(name), name)
        for name in (SOURCE, 'Sources/SwiftSoup/Node.swift', 'scripts/run_workflow.py', 'src/Latest.kt',
                     'lib/contest.py', 'src/main/java/Protest.java'):
            self.assertFalse(P.test_path(name), name)


class OrderAuditTests(unittest.TestCase):
    config = {'test_commands': ['./gradlew desktopTest']}

    def rows(self, *events):
        rows = []
        for index, (kind, value) in enumerate(events):
            ident = 'c' + str(index)
            if kind == 'edit':
                rows.append(call(ident, 'Write', {'file_path': value, 'content': 'x'}))
            else:
                rows += [call(ident, 'Bash', {'command': self.config['test_commands'][0]}),
                         result(ident, value == 'red', RED if value == 'red' else GREEN)]
        return rows

    def test_tests_red_then_source_then_green_passes(self):
        rows = self.rows(('edit', TEST), ('run', 'red'), ('edit', SOURCE), ('run', 'green'))
        WF.validation_checked(rows, 'fix', self.config)

    def test_source_before_the_red_run_is_refused_and_named(self):
        # Session-7's order: source, tests, one green run. Also: source edited, then a red run.
        for events in ((('edit', SOURCE), ('edit', TEST), ('run', 'red'), ('run', 'green')),
                       (('edit', TEST), ('run', 'green'), ('edit', SOURCE), ('run', 'red'), ('run', 'green'))):
            with self.subTest(events=events), self.assertRaisesRegex(ValueError, 'source before a red test run.*CssDecoder'):
                WF.validation_checked(self.rows(*events), 'fix', self.config)

    def test_a_fix_with_no_source_edit_needs_only_red_then_green(self):
        WF.validation_checked(self.rows(('edit', TEST), ('run', 'red'), ('run', 'green')), 'fix', self.config)


class OrderGuardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.repo = (self.folder / 'repo').resolve()
        self.repo.mkdir()
        self.gate = WF.order_gate(self.folder, self.repo, {'test_commands': ['./gradlew desktopTest']})

    def hook(self, tool, data):
        event = {'tool_name': tool, 'tool_input': data, 'cwd': str(self.repo)}
        return G.main(['--gate', str(self.gate)], io.StringIO(json.dumps(event)))

    def test_source_waits_for_a_test_run_and_test_files_do_not(self):
        self.assertEqual(self.hook('Write', {'file_path': str(self.repo / TEST)}), 0)
        self.assertEqual(self.hook('Edit', {'file_path': SOURCE}), 2)
        self.assertEqual(self.hook('Bash', {'command': 'git status'}), 0)
        self.assertEqual(self.hook('Write', {'file_path': str(self.repo / SOURCE)}), 2)
        self.assertEqual(self.hook('Bash', {'command': './gradlew desktopTest'}), 0)
        self.assertEqual(self.hook('Edit', {'file_path': SOURCE}), 0)
        self.assertEqual(self.hook('Edit', {'file_path': TEST}), 0)
        self.assertEqual(self.hook('Write', {'file_path': 'richeditor-compose/src/commonMain/kotlin/New.kt'}), 0)

    def test_the_refusal_says_what_to_do(self):
        stderr = io.StringIO()
        original, sys.stderr = sys.stderr, stderr
        try:
            self.hook('Edit', {'file_path': SOURCE})
        finally:
            sys.stderr = original
        self.assertIn('run the authorized test command', stderr.getvalue())
        self.assertIn('CssDecoder.kt', stderr.getvalue())

    def test_only_the_fix_worker_gets_the_order_guard(self):
        plain = WF.worker_settings([], (self.repo,))['hooks']['PreToolUse']
        gated = WF.worker_settings([], (self.repo,), self.gate)['hooks']['PreToolUse']
        self.assertEqual(len(plain), 1)
        self.assertIn('claude_order_guard.py', gated[1]['hooks'][0]['command'])
        self.assertIn('Edit', gated[1]['matcher'])
        self.assertIn('fix order', WF.FIX_ORDER.lower())

    def test_bad_gate_or_input_blocks(self):
        self.assertEqual(G.main(['--gate', str(self.folder / 'missing.json')], io.StringIO('{}')), 2)
        self.assertEqual(G.main([], io.StringIO('{}')), 2)


class DenialReasonTests(unittest.TestCase):
    def test_a_denial_names_the_tool_and_target(self):
        reason = WF.failure_reason({'permission_denials': [{'tool_name': 'Edit', 'tool_input': {'file_path': SOURCE}}]})
        self.assertIn('Edit ' + SOURCE, reason)


class FailedFixTraceTests(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor
    run_pipeline = fixtures.WorkflowTests.run_pipeline

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)

    def test_a_fix_that_reports_failure_keeps_its_trace(self):
        def executor(stage, repo, prompt, config):
            result, trace = self.executor(stage, repo, prompt, config)
            if stage == 'fix':
                self.assertIn('Fix order', prompt)
                result.update(status='failed', technical_validation='failed')
            return result, trace
        state = self.run_pipeline(executor, allow_fix=True, allow_execution=True)
        self.assertEqual((state['status'], state.get('stopped_stage')), ('failed', 'fix'))
        saved = json.loads((self.base / 'output/fix.trace.json').read_text())
        self.assertEqual(saved[0]['message']['content'][0]['name'], 'Bash')


if __name__ == '__main__':
    unittest.main()
