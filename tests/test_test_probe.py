"""Setup can try each reviewed test command once and say how many tests it ran."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_antigravity as B
from execution_runtime import ExecutionError, ExecutionResult
import guided_workflow as G
import test_probe as T

PASSING = 'import unittest\n\n\nclass T(unittest.TestCase):\n    def test_one(self):\n        pass\n\n    def test_two(self):\n        pass\n'


class Repo(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / 'target'
        self.state = self.base / 'state'
        self.repo.mkdir()
        self.git('init', '-q')
        self.write('source.py', 'VALUE = 1\n')

    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.repo, capture_output=True, text=True, check=True).stdout

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def commit(self):
        self.git('add', '.')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'fixture')


class StaticNoteTests(Repo):
    COMMAND = 'xcodebuild test -project App.xcodeproj -scheme App -only-testing:AppTests/ReaderFileTests'

    def test_an_xcode_filter_that_names_a_file_lists_the_classes_in_that_file(self):
        self.write('Tests/AppTests/ReaderFileTests.swift',
                   'import XCTest\n\nfinal class ReaderTests: XCTestCase {\n    func testRead() {}\n}\n')
        self.commit()
        notes = T.static_notes(self.repo, [self.COMMAND])
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]['problem'], 'no_test_class')
        self.assertEqual(notes[0]['file'], 'Tests/AppTests/ReaderFileTests.swift')
        self.assertEqual(notes[0]['suggested_filters'], ['AppTests/ReaderTests'])
        self.assertIn('-only-testing:AppTests/ReaderTests', notes[0]['message'])

    def test_a_method_in_the_filter_stays_in_the_suggestion(self):
        self.write('Tests/ReaderFileTests.swift', 'import XCTest\nclass ReaderTests: XCTestCase {}\n')
        self.commit()
        notes = T.static_notes(self.repo, [self.COMMAND + '/testRead'])
        self.assertEqual(notes[0]['suggested_filters'], ['AppTests/ReaderTests/testRead'])

    def test_swift_testing_suites_and_objective_c_classes_count(self):
        self.write('Tests/ReaderFileTests.swift', 'import Testing\n\n@Suite("Reader")\nstruct ReaderSuite {\n'
                   '    @Test func reads() {}\n}\n')
        self.write('Tests/LegacyFileTests.m', '@import XCTest;\n@interface LegacyTests : XCTestCase\n@end\n')
        self.commit()
        notes = T.static_notes(self.repo, [self.COMMAND, 'xcodebuild test -scheme App -only-testing LegacyFileTests/LegacyFileTests'])
        self.assertEqual(notes[0]['suggested_filters'], ['AppTests/ReaderSuite'])
        self.assertEqual(notes[1]['suggested_filters'], ['LegacyFileTests/LegacyTests'])

    def test_a_declared_class_or_a_target_only_filter_gets_no_note(self):
        self.write('Tests/ReaderFileTests.swift', 'import XCTest\nfinal class ReaderFileTests: XCTestCase {}\n')
        self.commit()
        self.assertEqual(T.static_notes(self.repo, [self.COMMAND, 'xcodebuild test -scheme App -only-testing:AppTests']), [])

    def test_an_unknown_class_without_a_matching_file_is_named(self):
        self.write('Tests/OtherTests.swift', 'import XCTest\nclass OtherTests: XCTestCase {}\n')
        self.commit()
        notes = T.static_notes(self.repo, [self.COMMAND])
        self.assertEqual(len(notes), 1)
        self.assertNotIn('suggested_filters', notes[0])

    def test_a_gradle_filter_that_matches_no_test_class_is_named(self):
        self.write('app/src/test/kotlin/com/example/ParserTest.kt', 'class ParserTest\n')
        self.commit()
        good = './gradlew :app:test --rerun --tests com.example.ParserTest --offline'
        bad = './gradlew :app:test --rerun --tests com.example.ParsingTest --offline'
        self.assertEqual(T.static_notes(self.repo, [good, './gradlew :app:test --rerun --tests "*Parser*"']), [])
        notes = T.static_notes(self.repo, [bad])
        self.assertEqual([note['filter'] for note in notes], ['com.example.ParsingTest'])

    def test_other_runners_get_no_note(self):
        self.commit()
        self.assertEqual(T.static_notes(self.repo, ['python3 -m unittest discover -s tests', 'go test ./...']), [])


class ProbeTests(Repo):
    def setUp(self):
        super().setUp()
        self.write('tests/test_value.py', PASSING)
        self.commit()

    def data(self, *commands, **extra):
        return {'test_commands': list(commands) or ['python3 -m unittest discover -s tests'], **extra}

    def test_the_preview_runs_nothing_and_writes_nothing(self):
        self.write('tests/test_marker.py', 'from pathlib import Path\nPath("MARKER").write_text("ran")\n')
        before = self.git('status', '--porcelain')
        preview = G.probe_setup(self.repo, self.data(), root=self.state)
        self.assertEqual(preview['execution'], 'not_run')
        self.assertEqual(preview['writes'], [])
        self.assertEqual(preview['timeout_seconds'], 180)
        self.assertIn('digest', preview)
        self.assertFalse((self.repo / 'MARKER').exists())
        self.assertFalse(self.state.exists())
        self.assertEqual(self.git('status', '--porcelain'), before)

    def test_only_the_previewed_digest_runs(self):
        with self.assertRaisesRegex(ValueError, 'changed since preview'):
            G.probe_setup(self.repo, self.data(), 'not-the-digest', root=self.state)
        self.assertFalse(self.state.exists())

    def test_the_setup_data_is_accepted_and_unknown_fields_are_refused(self):
        G.probe_setup(self.repo, self.data(requirements_text='AC1', build_output_dirs=['build']), root=self.state)
        for data in ({'test_commands': ['python3 -m unittest'], 'edit_paths': ['source.py']}, {}, {'test_commands': []},
                     {'test_commands': ['python3 -m unittest'] * 11}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                G.probe_setup(self.repo, data, root=self.state)

    def test_commands_answer_to_the_runner_allowlist_and_the_shell_rules(self):
        for command in ('bash -c pytest', 'python3 -m unittest; touch X', 'curl https://example.invalid'):
            with self.subTest(command=command), self.assertRaises(ValueError):
                G.probe_setup(self.repo, self.data(command), root=self.state)

    def run_probe(self, data):
        preview = G.probe_setup(self.repo, data, root=self.state)
        return G.probe_setup(self.repo, data, preview['digest'], root=self.state)

    def test_an_approved_probe_counts_the_tests_and_saves_the_output_outside_the_repository(self):
        result = self.run_probe(self.data())
        self.assertEqual(result['status'], 'probe_ran')
        self.assertTrue(result['all_ran_tests'])
        item = result['results'][0]
        self.assertEqual((item['outcome'], item['tests_executed'], item['exit_code']), ('ran_tests', 2, 0))
        self.assertRegex(item['count_line'], '^Ran 2 tests in ')
        saved = Path(item['saved_output'])
        self.assertTrue(saved.is_relative_to(self.state))
        self.assertIn('Ran 2 tests', saved.read_text())

    def test_a_filter_that_selects_no_test_is_reported(self):
        result = self.run_probe(self.data('python3 -m unittest discover -s tests -p nothing_here*.py'))
        item = result['results'][0]
        self.assertFalse(result['all_ran_tests'])
        self.assertEqual((item['outcome'], item['tests_executed']), ('no_tests_selected', 0))
        self.assertRegex(item['count_line'], '^Ran 0 tests in ')
        self.assertIn('ran no test', item['message'])

    def test_failing_tests_still_count_as_tests_that_ran(self):
        self.write('tests/test_value.py', PASSING.replace('pass\n\n    def', 'self.fail("red")\n\n    def', 1))
        item = self.run_probe(self.data())['results'][0]
        self.assertEqual((item['outcome'], item['exit_code']), ('ran_tests', 1))
        self.assertRegex(item['count_line'], '^Ran 2 tests in ')
        self.assertIn('expected while the bug is not fixed', item['message'])

    def test_a_program_that_does_not_start_is_reported(self):
        item = self.run_probe(self.data('doforme-missing-runner --all', test_runners=['doforme-missing-runner']))['results'][0]
        self.assertEqual(item['outcome'], 'did_not_start')
        self.assertIsNone(item['exit_code'])

    def test_a_run_past_the_time_limit_is_reported(self):
        partial = ExecutionResult(-1, 'compiling\n', '', 10)
        with patch.object(T, 'run_process', side_effect=ExecutionError('timeout', partial)) as runner:
            item = self.run_probe(self.data(timeout_seconds=30))['results'][0]
        self.assertEqual(runner.call_args.kwargs['timeout_seconds'], 30)
        self.assertEqual(item['outcome'], 'timed_out')
        self.assertIn('compiling', Path(item['saved_output']).read_text())

    def test_an_offline_cache_miss_is_setup_and_names_the_warm_up(self):
        output = ExecutionResult(1, '', 'Could not resolve x.\n> No cached version of x:y:1 available for offline mode.\n', 80)
        with patch.object(T, 'run_process', return_value=output):
            command = './gradlew test --rerun --offline'
            data = self.data(command, test_runners=['./gradlew'])
            preview = G.probe_setup(self.repo, data, root=self.state)
            self.assertEqual(preview['warm_up_first'], ['./gradlew test --rerun'])
            item = G.probe_setup(self.repo, data, preview['digest'], root=self.state)['results'][0]
        self.assertEqual(item['outcome'], 'offline_cache')
        self.assertIn('./gradlew test --rerun once with network access', item['message'])

    def test_leading_assignments_go_into_the_environment(self):
        self.write('tests/test_value.py', 'import os, unittest\n\n\nclass T(unittest.TestCase):\n    def test_env(self):\n'
                   '        self.assertEqual(os.environ.get("TZ"), "UTC")\n')
        item = self.run_probe(self.data('TZ=UTC python3 -m unittest discover -s tests'))['results'][0]
        self.assertEqual((item['outcome'], item['exit_code']), ('ran_tests', 0))

    def test_credentials_stay_out_of_the_run(self):
        source = {'PATH': '/usr/bin', 'ANTHROPIC_API_KEY': 'k', 'GITHUB_TOKEN': 'g', 'CLAUDE_CODE_OAUTH_TOKEN': 'o'}
        self.assertEqual(set(T.probe_environment(source)) & set(source), {'PATH'})

    def test_paths_the_runs_leave_in_the_checkout_are_listed(self):
        self.write('tests/test_value.py', PASSING.replace('pass\n', 'open("left-behind.txt", "w").close()\n', 1))
        self.commit()
        result = self.run_probe(self.data())
        self.assertIn('left-behind.txt', result['worktree_changes'])
        self.assertIn('build_output_dirs', result['worktree_note'])

    def test_the_preview_names_filter_problems_before_anything_runs(self):
        self.write('Tests/ReaderFileTests.swift', 'import XCTest\nfinal class ReaderTests: XCTestCase {}\n')
        self.commit()
        command = 'xcodebuild test -project App.xcodeproj -scheme App -only-testing:AppTests/ReaderFileTests'
        preview = G.probe_setup(self.repo, self.data(command, test_runners=['xcodebuild']), root=self.state)
        self.assertEqual(preview['filter_notes'][0]['suggested_filters'], ['AppTests/ReaderTests'])
        self.assertIn('xcodebuild build-for-testing', ' '.join(preview['warm_up_first']))


class CountTests(unittest.TestCase):
    def test_the_count_line_is_the_runners_last_count(self):
        output = ("Test Suite 'ReaderTests' passed.\n     Executed 3 tests, with 0 failures (0 unexpected) in 0.01 seconds\n"
                  "Test Suite 'All tests' passed.\n     Executed 52 tests, with 0 failures (0 unexpected) in 0.4 seconds\n"
                  '** TEST SUCCEEDED **\n')
        self.assertEqual(T.count_line(output), 'Executed 52 tests, with 0 failures (0 unexpected) in 0.4 seconds')
        self.assertEqual(T.count_line('BUILD SUCCESSFUL in 3s\n'), '')

    def test_an_xcodebuild_run_with_no_test_is_no_tests_selected_even_when_it_succeeds(self):
        output = "Test Suite 'All tests' passed.\n     Executed 0 tests, with 0 failures (0 unexpected) in 0.0 seconds\n** TEST SUCCEEDED **\n"
        kind, line, message = T.outcome(output, 0, None, 'xcodebuild test -scheme App')
        self.assertEqual((kind, line), ('no_tests_selected', 'Executed 0 tests, with 0 failures (0 unexpected) in 0.0 seconds'))
        self.assertIn('still exited with 0', message)

    def test_output_with_no_count_is_count_unknown(self):
        self.assertEqual(T.outcome('BUILD SUCCESSFUL in 3s\n', 0, None, './gradlew test --rerun')[0], 'count_unknown')


class EntryPointTests(Repo):
    def test_the_claude_code_and_antigravity_helpers_take_probe(self):
        self.write('tests/test_value.py', PASSING)
        self.commit()
        bundle = self.base / 'bundle'
        B.build(bundle)
        data = json.dumps({'test_commands': ['python3 -m unittest discover -s tests']})
        for helper in (ROOT / 'scripts/guided_workflow.py', bundle / 'scripts/antigravity_workflow.py'):
            with self.subTest(helper=helper.name):
                out = subprocess.run([sys.executable, '-B', str(helper), 'probe', '--repo', str(self.repo), '--data-json', data,
                                      '--storage', str(self.state)], capture_output=True, text=True)
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                preview = json.loads(out.stdout)
                self.assertEqual((preview['action'], preview['execution']), ('probe', 'not_run'))
                ran = subprocess.run([sys.executable, '-B', str(helper), 'probe', '--repo', str(self.repo), '--data-json', data,
                                      '--storage', str(self.state), '--confirm', preview['digest']], capture_output=True, text=True)
                self.assertEqual(json.loads(ran.stdout)['results'][0]['outcome'], 'ran_tests', ran.stdout + ran.stderr)


if __name__ == '__main__':
    unittest.main()
