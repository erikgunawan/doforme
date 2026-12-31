"""A Gradle run whose --tests filter matched nothing is not green, even when Gradle allows it.

With `failOnNoMatchingTests = false` a Gradle test task whose filter matches no test
finishes, prints no count and the build says BUILD SUCCESSFUL. The task still writes
its results, and leaves `binary/results.bin` empty. doforme runs each authorized test
command itself, so after a Gradle run it looks at the results the run wrote and adds a
line when every `results.bin` is empty. The host reads that line as a count of 0.
These tests use a stand-in gradlew script; no Gradle build runs here.
"""
import io
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import antigravity_commands as C
import gradle_reports as R
import test_output as O
import test_probe as P
import test_workflow as fixtures

WF = fixtures.WF
COMMAND = './gradlew :app:test --rerun --tests com.example.MissingTest'
TASK_OUTPUT = '> Task :app:compileTestKotlin\n> Task :app:test\n\nBUILD SUCCESSFUL in 4s\n'
RESULTS = 'app/build/test-results/test'
XML_WITH_TESTS = ('<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="com.example.ParserTest" tests="1">\n'
                  '  <testcase name="parses" classname="com.example.ParserTest" time="0.01"/>\n</testsuite>\n')


def gradlew(results_bin=b'', xml=None):
    """A stand-in gradlew that writes results the way a Gradle test task does, then succeeds."""
    lines = ['#!/bin/sh', 'rm -rf ' + RESULTS + '/binary', 'rm -f ' + RESULTS + '/TEST-*.xml',
             'mkdir -p ' + RESULTS + '/binary',
             "printf '%s' " + shlex.quote(results_bin.decode()) + ' > ' + RESULTS + '/binary/results.bin']
    if xml is not None:
        lines.append("printf '%s' " + shlex.quote(xml) + ' > ' + RESULTS + '/TEST-com.example.ParserTest.xml')
    lines.append("printf '%s' " + shlex.quote(TASK_OUTPUT))
    return '\n'.join(lines) + '\n'


class Folder(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / 'target'
        self.repo.mkdir()

    def write(self, name, data):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())
        return path


class ResultsTests(Folder):
    def test_empty_results_written_by_the_run_give_a_note(self):
        before = R.snapshot(self.repo)
        self.write(RESULTS + '/binary/results.bin', b'')
        note = R.empty_run_note(self.repo, before)
        self.assertTrue(R.NOTE.search(note))
        self.assertIn(RESULTS + '/binary/results.bin', note)

    def test_results_with_tests_give_no_note(self):
        before = R.snapshot(self.repo)
        self.write(RESULTS + '/binary/results.bin', b'\x01\x02data')
        self.assertEqual(R.empty_run_note(self.repo, before), '')

    def test_any_task_with_tests_gives_no_note(self):
        before = R.snapshot(self.repo)
        self.write(RESULTS + '/binary/results.bin', b'')
        self.write('lib/build/test-results/test/binary/results.bin', b'\x01results')
        self.assertEqual(R.empty_run_note(self.repo, before), '')

    def test_a_junit_report_with_a_test_case_gives_no_note(self):
        before = R.snapshot(self.repo)
        self.write(RESULTS + '/binary/results.bin', b'')
        self.write(RESULTS + '/TEST-com.example.ParserTest.xml', XML_WITH_TESTS)
        self.assertEqual(R.empty_run_note(self.repo, before), '')

    def test_results_the_run_did_not_write_give_no_note(self):
        # An empty results.bin from an earlier run, and a run that wrote no results at all.
        self.write(RESULTS + '/binary/results.bin', b'')
        before = R.snapshot(self.repo)
        self.assertEqual(R.empty_run_note(self.repo, before), '')
        self.assertEqual(R.empty_run_note(self.repo, R.snapshot(self.repo)), '')

    def test_results_written_again_count_even_when_they_look_the_same(self):
        path = self.write(RESULTS + '/binary/results.bin', b'')
        before = R.snapshot(self.repo)
        path.unlink()
        self.write(RESULTS + '/binary/results.bin', b'')
        self.assertTrue(R.empty_run_note(self.repo, before))

    def test_folders_that_hold_no_gradle_build_are_not_walked(self):
        before = R.snapshot(self.repo)
        self.write('node_modules/pkg/build/test-results/test/binary/results.bin', b'')
        self.write('.git/build/test-results/test/binary/results.bin', b'')
        self.assertEqual(R.empty_run_note(self.repo, before), '')

    def test_only_gradle_commands_are_checked(self):
        self.assertTrue(R.is_gradle(COMMAND))
        self.assertTrue(R.is_gradle('JAVA_HOME=/opt/jdk ./gradlew test --rerun'))
        self.assertFalse(R.is_gradle('python3 -m unittest'))
        self.assertFalse(R.is_gradle('./gradlew assemble'))


class CountTests(unittest.TestCase):
    NOTE = R.NOTE_PREFIX + '0 tests ran (each results.bin this run wrote is empty: ' + RESULTS + '/binary/results.bin)'

    def test_the_note_makes_a_gradle_run_empty(self):
        self.assertEqual(WF.no_tests_executed(TASK_OUTPUT), '')
        self.assertEqual(WF.tests_executed(TASK_OUTPUT), 1)
        output = R.with_note(TASK_OUTPUT, self.NOTE)
        self.assertEqual(WF.no_tests_executed(output), self.NOTE)
        self.assertEqual(WF.tests_executed(output), 0)

    def test_another_runner_count_still_wins(self):
        self.assertEqual(WF.no_tests_executed(R.with_note('Tests run: 3, Failures: 0, Errors: 0, Skipped: 0\n', self.NOTE)), '')

    def test_a_note_without_zero_is_not_read(self):
        self.assertEqual(WF.no_tests_executed(TASK_OUTPUT + R.NOTE_PREFIX + 'something else\n'), '')

    def test_fix_and_test_refuse_the_empty_run(self):
        config = {'test_commands': [COMMAND]}
        rows = [{'message': {'content': [{'type': 'tool_use', 'id': 'r1', 'name': 'Bash', 'input': {'command': COMMAND}}]}},
                {'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'r1', 'is_error': False,
                                          'content': R.with_note(TASK_OUTPUT, self.NOTE)}]}}]
        with self.assertRaisesRegex(ValueError, 'ran no tests'):
            WF.validation_checked(rows, 'test', config)
        rows[1]['message']['content'][0]['content'] = TASK_OUTPUT
        self.assertEqual(WF.validation_checked(rows, 'test', config)[-1]['exit_code'], 0)


class RunnerTests(Folder):
    def setUp(self):
        super().setUp()
        self.outputs = self.base / 'outputs'
        self.outputs.mkdir(mode=0o700)
        self.gate = self.base / 'output-gate.json'
        self.gate.write_text(json.dumps({'repo': str(self.repo), 'test_commands': [COMMAND],
                                         'outputs': str(self.outputs)}))

    def gradlew(self, **results):
        path = self.write('gradlew', gradlew(**results))
        path.chmod(0o755)

    def run_once(self):
        out = io.StringIO()
        code = O.run(str(self.gate), 0, out)
        saved = max(self.outputs.iterdir(), key=lambda path: path.stat().st_mtime_ns).read_text()
        return code, out.getvalue(), saved

    def test_the_runner_adds_the_note_to_the_view_and_the_saved_output(self):
        self.gradlew()
        code, view, saved = self.run_once()
        self.assertEqual(code, 0)
        for text in (view, saved):
            self.assertTrue(text.startswith(TASK_OUTPUT))
            self.assertTrue(WF.no_tests_executed(text).startswith(R.NOTE_PREFIX + '0 tests ran'))

    def test_the_runner_adds_nothing_when_tests_ran(self):
        self.gradlew(results_bin=b'results')
        self.assertEqual(self.run_once()[1:], (TASK_OUTPUT, TASK_OUTPUT))

    def test_the_setup_probe_reports_no_tests_selected(self):
        self.gradlew()
        text, code, stopped, _, _ = P._run(self.repo, COMMAND, 30, self.outputs)
        kind, line, message = P.outcome(text, code, stopped, COMMAND)
        self.assertEqual((kind, code), ('no_tests_selected', 0))
        self.assertTrue(line.startswith(R.NOTE_PREFIX))
        self.assertIn('still exited with 0', message)
        self.gradlew(results_bin=b'results')
        text, code, stopped, _, _ = P._run(self.repo, COMMAND, 30, self.outputs)
        self.assertEqual(P.outcome(text, code, stopped, COMMAND)[0], 'ran_tests')


class AntigravityTests(unittest.TestCase):
    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        path = self.repo / 'gradlew'
        path.write_text(gradlew())
        path.chmod(0o755)
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm',
                        'gradlew'], cwd=self.repo, check=True)
        self.config = WF.config_checked(self.repo, {**self.config, 'test_runners': ['./gradlew'],
                                                    'test_commands': [COMMAND], 'timeout_seconds': 30})
        receipts = self.base / 'receipts'
        receipts.mkdir(mode=0o700)
        self.policy = {'repo': str(self.repo), 'skills': str(WF.PLUGIN / 'skills'), 'stage': 'test',
                       'config': self.config, 'commands': C.commands_for('test', self.config), 'receipts': str(receipts)}

    def test_the_antigravity_command_result_carries_the_note(self):
        record = C.execute(self.policy, self.policy['commands'].index(COMMAND))
        self.assertEqual(record['exit_code'], 0)
        self.assertTrue(WF.no_tests_executed(record['output']).startswith(R.NOTE_PREFIX + '0 tests ran'))


if __name__ == '__main__':
    unittest.main()
