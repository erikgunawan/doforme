"""Fix shows its regression red on the old source before it edits source.

compose-rich-editor #885, session-7: the fixer edited source and created a new
source file, then wrote the tests and ran them once, green. Nothing showed that
the tests catch the bug, so the stage failed after all its work.
"""
import io
import json
import re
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


class TestReportEvidenceTests(unittest.TestCase):
    """compose-rich-editor #885, session-8: the red run showed only Gradle warnings inline, and the failed
    tests were in the JUnit XML that the worker searched next."""
    config = {'test_commands': ['./gradlew desktopTest']}
    REPORT = 'richeditor-compose/build/test-results/desktopTest'
    XML = ('TEST-Issue885MarkColorHtmlTest.xml:3:<testsuite name="Issue885MarkColorHtmlTest" tests="12" failures="9">\n'
           'TEST-Issue885MarkColorHtmlTest.xml:5:<failure message="expected:&lt;#FF0000&gt;" type="AssertionFailedError">')
    WARNINGS = 'Exit code 1\nw: file:///x/RichTextState.kt:12:5 Parameter never used\n> Task :richeditor-compose:compileKotlinDesktop'

    def run_then(self, run_output, report_text, error=True):
        return [call('a', 'Bash', {'command': self.config['test_commands'][0]}), result('a', error, run_output),
                call('g', 'Grep', {'path': self.REPORT, 'pattern': '<failure message'}), result('g', False, report_text)]

    def green(self):
        return [call('w', 'Write', {'file_path': SOURCE, 'content': 'x'}),
                call('b', 'Bash', {'command': self.config['test_commands'][0]}), result('b', False, GREEN)]

    def test_a_failed_run_with_failures_in_its_report_is_red(self):
        rows = self.run_then(self.WARNINGS, self.XML) + self.green()
        evidence = WF.validation_checked(rows, 'fix', self.config)
        self.assertTrue(evidence[0]['assertion_failure'])
        self.assertEqual(evidence[0]['assertion_source'], 'test_report')
        self.assertIn('<failure message', evidence[0]['report_excerpt'])

    def test_a_compile_error_or_a_passing_run_is_not_made_red_by_a_report(self):
        compile_error = 'Exit code 1\ne: file:///x/Issue885MarkColorHtmlTest.kt:9:5 Unresolved reference: HtmlBackgroundOrigin'
        for rows in (self.run_then(compile_error, self.XML), self.run_then(GREEN, self.XML, error=False),
                     self.run_then(self.WARNINGS, 'tests="12" failures="0" errors="0"')):
            with self.subTest(rows=rows[1]), self.assertRaisesRegex(ValueError, 'red-before'):
                WF.validation_checked(rows + self.green(), 'fix', self.config)

    def test_a_report_counts_only_for_the_run_just_before_it(self):
        rows = [call('a', 'Bash', {'command': self.config['test_commands'][0]}), result('a', True, self.WARNINGS),
                call('c', 'Bash', {'command': self.config['test_commands'][0]}), result('c', False, GREEN),
                call('g', 'Grep', {'path': self.REPORT, 'pattern': '<failure'}), result('g', False, self.XML)]
        evidence = WF.validation_evidence(rows, self.config)
        self.assertEqual([item['assertion_failure'] for item in evidence], [False, False])
        self.assertTrue(WF.test_report({'glob': self.REPORT + '/*.xml'}))
        self.assertFalse(WF.test_report({'path': 'src/test-results.kt'}))


class ReusedGradleResultTests(unittest.TestCase):
    """compose-rich-editor #885, run after 0.35.4: Fix passed, but Test ran the same Gradle command with
    the same inputs and Gradle reported desktopTest UP-TO-DATE, so no test ran in the Test stage."""
    COMMAND = './gradlew :richeditor-compose:desktopTest --offline --no-daemon'
    config = {'test_commands': [COMMAND]}
    REUSED = ('> Task :richeditor-compose:compileTestKotlinDesktop UP-TO-DATE\n'
              '> Task :richeditor-compose:desktopTest UP-TO-DATE\n\nBUILD SUCCESSFUL in 3s')

    def gradle(self, ident, error, output):
        return [call(ident, 'Bash', {'command': self.COMMAND}), result(ident, error, output)]

    def test_test_stage_refuses_a_replayed_green_and_names_the_task(self):
        with self.assertRaisesRegex(ValueError, r'reused an earlier result .*:richeditor-compose:desktopTest UP-TO-DATE.*--rerun'):
            WF.validation_checked(self.gradle('a', False, self.REUSED), 'test', self.config)
        cached = self.REUSED.replace('desktopTest UP-TO-DATE', 'desktopTest FROM-CACHE')
        with self.assertRaisesRegex(ValueError, 'FROM-CACHE'):
            WF.validation_checked(self.gradle('a', False, cached), 'test', self.config)

    def test_a_real_run_counts_and_a_later_replay_is_ignored(self):
        ran = '> Task :richeditor-compose:compileTestKotlinDesktop UP-TO-DATE\n> Task :richeditor-compose:desktopTest\n' + GREEN
        evidence = WF.validation_checked(self.gradle('a', False, ran), 'test', self.config)
        self.assertEqual(evidence[0]['reused_result'], [])
        rows = (self.gradle('r', True, RED) + [call('w', 'Write', {'file_path': SOURCE, 'content': 'x'})]
                + self.gradle('g', False, ran) + self.gradle('h', False, self.REUSED))
        self.assertEqual(len(WF.validation_checked(rows, 'fix', self.config)), 3)

    def test_a_gradle_command_without_rerun_is_refused(self):
        self.assertTrue(P.gradle_without_rerun(self.COMMAND))
        for command in (self.COMMAND.replace('desktopTest', 'desktopTest --rerun'), 'gradle test --rerun-tasks',
                        'python3 -m unittest'):
            self.assertFalse(P.gradle_without_rerun(command), command)
        with self.assertRaisesRegex(ValueError, '--rerun right after the test task.*' + re.escape(self.COMMAND)):
            P.rerun_checked(['python3 -m unittest', self.COMMAND])
        P.rerun_checked(['python3 -m unittest', self.COMMAND.replace('desktopTest', 'desktopTest --rerun')])


class TestCoverageTests(unittest.TestCase):
    BASE = 'richeditor-compose/src/commonTest/kotlin/com/mohamedrejeb/richeditor/'
    HTML = './gradlew :richeditor-compose:desktopTest --tests "com.mohamedrejeb.richeditor.parser.html.*" --rerun --offline'

    def test_a_test_file_outside_every_tests_filter_is_named(self):
        files = [self.BASE + 'parser/html/Issue885MarkColorHtmlTest.kt', self.BASE + 'document/Issue885DocumentTest.kt',
                 'richeditor-compose/src/commonMain/kotlin/com/mohamedrejeb/richeditor/model/RichSpanStyle.kt']
        self.assertEqual(P.unrun_test_files(files, [self.HTML]), [files[1]])
        document = self.HTML.replace('parser.html.*', 'document.*')
        self.assertEqual(P.unrun_test_files(files, [self.HTML, document]), [])

    def test_filters_follow_gradle_matching(self):
        path = self.BASE + 'model/Issue224AutoLinkTest.kt'
        for filters in ('*AutoLink*', 'Issue224AutoLinkTest', 'com.mohamedrejeb.richeditor.model.Issue224AutoLinkTest.links',
                        'com.mohamedrejeb.*'):
            command = './gradlew :richeditor-compose:desktopTest --tests "' + filters + '" --rerun'
            self.assertEqual(P.unrun_test_files([path], [command]), [], filters)
        for filters in ('*Shortcut*', 'com.mohamedrejeb.richeditor.parser.*', 'AutoLink'):
            command = './gradlew :richeditor-compose:desktopTest --tests "' + filters + '" --rerun'
            self.assertEqual(P.unrun_test_files([path], [command]), [path], filters)

    def test_modules_and_other_runners(self):
        path = self.BASE + 'model/FooTest.kt'
        self.assertEqual(P.unrun_test_files([path], ['./gradlew :other:test --rerun']), [path])
        self.assertEqual(P.unrun_test_files([path], ['./gradlew desktopTest --rerun']), [])
        self.assertEqual(P.unrun_test_files([path], ['./gradlew :other:test --rerun', 'python3 -m unittest']), [])
        with tempfile.TemporaryDirectory() as folder:
            # A project renamed in settings has no folder of that name, so its module is not judged.
            self.assertEqual(P.unrun_test_files([path], ['./gradlew :renamed:test --rerun'], folder), [])
            (Path(folder) / 'other').mkdir()
            self.assertEqual(P.unrun_test_files([path], ['./gradlew :other:test --rerun'], folder), [path])



class UnparsedResultTests(unittest.TestCase):
    def test_the_reason_shows_how_the_answer_began(self):
        import run_workflow as WF
        prose = 'I could not finish the analysis because ' + 'x' * 300
        try:
            WF.parse_result_text(prose)
        except ValueError as error:
            reason = WF.unparsed_reason(prose, error)
        self.assertIn('without a JSON result (No complete structured result object)', reason)
        self.assertIn('began: "I could not finish the analysis because', reason)
        self.assertIn('..."', reason)
        self.assertNotIn('x' * 200, reason)
        self.assertIn('was empty', WF.unparsed_reason('  ', ValueError('x')))
        self.assertNotIn('\x1b', WF.unparsed_reason('\x1b[31m{"a": 1} trailing', ValueError('Extra')))

if __name__ == '__main__':
    unittest.main()
