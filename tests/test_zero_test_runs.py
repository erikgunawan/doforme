"""A test command that finishes without running a test is not a green run.

In a real Xcode run the approved command's -only-testing named a test class that did
not exist. xcodebuild printed "Executed 0 tests" and TEST SUCCEEDED, exit 0, so the
run looked green although it showed nothing about the code. Most runners do the same
when a filter matches nothing or no test file is found. The host now reads each
runner's own count of tests that ran and refuses a final run where every count is 0.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_workflow as fixtures

WF = fixtures.WF
COMMAND = 'xcodebuild test -scheme Lib -only-testing:LibTests/ViewTests'
CONFIG = {'test_commands': [COMMAND]}
TEST = 'Tests/LibTests/ViewTests.swift'
SOURCE = 'Sources/Lib/View.swift'

# Output a runner prints when it ran no test, each with exit 0 unless the runner exits otherwise.
EMPTY = {
    'xcodebuild': "Test Suite 'Selected tests' passed at 2026-12-28.\n"
                  "\t Executed 0 tests, with 0 failures (0 unexpected) in 0.000 (0.002) seconds\n** TEST SUCCEEDED **",
    'swift test (XCTest)': "Test Suite 'All tests' passed.\n\t Executed 0 tests, with 0 failures (0 unexpected) in 0.0 "
                           "(0.0) seconds\nwarning: No matching test cases were run",
    'swift test (Swift Testing)': '\u2714 Test run with 0 tests passed after 0.001 seconds.',
    'unittest': '\n----------------------------------------------------------------------\nRan 0 tests in 0.000s\n\nOK',
    'unittest 3.12': 'Exit code 5\n\n------------------------------------------------------------------\n'
                     'Ran 0 tests in 0.000s\n\nNO TESTS RAN',
    'pytest': 'collected 0 items\n\n============================ no tests ran in 0.01s =============================',
    'pytest -k': 'collected 12 items / 12 deselected / 0 selected\n\n'
                 '=========================== 12 deselected in 0.03s ============================',
    'pytest -q': 'no tests ran in 0.00s',
    'go test': 'ok  \texample.com/lib\t0.002s [no tests to run]\n?   \texample.com/lib/cmd\t[no test files]',
    'cargo test': 'running 0 tests\n\ntest result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 14 filtered out; '
                  'finished in 0.00s\n\n   Doc-tests lib\n\nrunning 0 tests\n\ntest result: ok. 0 passed; 0 failed; '
                  '0 ignored; 0 measured; 3 filtered out; finished in 0.00s',
    'jest --passWithNoTests': 'No tests found, exiting with code 0',
    'jest -t': 'Test Suites: 2 skipped, 0 of 2 total\nTests:       9 skipped, 9 total\nSnapshots:   0 total',
    'vitest --passWithNoTests': 'No test files found, exiting with code 0',
    'vitest -t': ' Test Files  1 skipped (1)\n      Tests  4 skipped (4)\n   Duration  210ms',
    'node --test': 'TAP version 13\n1..0\n# tests 0\n# suites 0\n# pass 0\n# fail 0\n# cancelled 0\n# skipped 0',
    'node --test (spec)': '\u2139 tests 0\n\u2139 suites 0\n\u2139 pass 0\n\u2139 fail 0\n\u2139 duration_ms 40.1',
    'mocha': '\n\n  0 passing (2ms)\n',
    'mvn test': '[INFO] Results:\n[INFO] \n[INFO] Tests run: 0, Failures: 0, Errors: 0, Skipped: 0\n[INFO] BUILD SUCCESS',
    'mvn test (all skipped)': '[INFO] Tests run: 3, Failures: 0, Errors: 0, Skipped: 3\n[INFO] BUILD SUCCESS',
    'mvn test (no tests)': '[INFO] No tests to run.\n[INFO] BUILD SUCCESS',
    'gradle': '> Task :lib:compileTestKotlin NO-SOURCE\n> Task :lib:testDebugUnitTest NO-SOURCE\n\nBUILD SUCCESSFUL in 2s',
}

# Output of runs that ran tests, so they still count as green.
RAN = {
    'xcodebuild': "\t Executed 0 tests, with 0 failures (0 unexpected) in 0.0 seconds\n"
                  "Test Suite 'All tests' passed.\n\t Executed 52 tests, with 0 failures (0 unexpected) in 0.4 "
                  "seconds\n** TEST SUCCEEDED **",
    'swift test (both)': "\t Executed 0 tests, with 0 failures (0 unexpected)\n"
                         "\u2714 Test run with 5 tests in 2 suites passed after 0.01 seconds.",
    'unittest': 'Ran 3 tests in 0.010s\n\nOK',
    'pytest': '========================= 3 passed, 1 deselected in 0.12s =========================',
    'pytest -q': '3 passed in 0.02s',
    'go test': 'ok  \texample.com/lib\t0.004s\n?   \texample.com/lib/cmd\t[no test files]',
    'cargo test': 'running 4 tests\n\ntest result: ok. 4 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out\n\n'
                  '   Doc-tests lib\n\nrunning 0 tests\n\ntest result: ok. 0 passed; 0 failed; 0 ignored; 0 measured',
    'jest': 'Tests:       1 skipped, 3 passed, 4 total',
    'vitest': '      Tests  3 passed | 1 skipped (4)',
    'node --test': '# tests 2\n# pass 2\n# fail 0',
    'mocha': '  3 passing (12ms)',
    'mvn test': '[INFO] Tests run: 4, Failures: 0, Errors: 0, Skipped: 1',
    'gradle': '> Task :lib:compileTestKotlin\n> Task :lib:testDebugUnitTest\n\nBUILD SUCCESSFUL in 9s',
    'unknown runner': 'All 7 checks OK',
    'no output': '',
}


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
            trace += [call(ident, 'Bash', {'command': COMMAND}), result(ident, value.startswith('Exit code'), value)]
    return trace


GREEN = RAN['xcodebuild']
RED = 'Exit code 65\nViewTests.swift:12: error: XCTAssertEqual failed\n\t Executed 8 tests, with 1 failure\n** TEST FAILED **'


class CountTests(unittest.TestCase):
    def test_each_runner_that_ran_no_test_is_seen(self):
        for runner, output in EMPTY.items():
            with self.subTest(runner=runner):
                self.assertTrue(WF.no_tests_executed(output))

    def test_runs_that_ran_tests_or_print_no_count_are_not_empty(self):
        for runner, output in RAN.items():
            with self.subTest(runner=runner):
                self.assertEqual(WF.no_tests_executed(output), '')

    def test_the_line_that_says_so_is_kept(self):
        self.assertIn('Executed 0 tests', WF.no_tests_executed(EMPTY['xcodebuild']))
        self.assertIn('no tests to run', WF.no_tests_executed(EMPTY['go test']))

    def test_tests_executed_gives_the_largest_count_or_none(self):
        self.assertEqual(WF.tests_executed(RAN['xcodebuild']), 52)
        self.assertEqual(WF.tests_executed(RAN['cargo test']), 4)
        self.assertEqual(WF.tests_executed(EMPTY['go test']), 0)
        self.assertIsNone(WF.tests_executed(RAN['unknown runner']))

    def test_a_run_with_tests_that_were_reused_is_left_to_the_reuse_check(self):
        self.assertEqual(WF.no_tests_executed('> Task :lib:testDebugUnitTest UP-TO-DATE\nBUILD SUCCESSFUL'), '')


class StageTests(unittest.TestCase):
    def test_a_final_run_with_no_tests_fails_fix_and_test(self):
        for runner, output in EMPTY.items():
            trace = rows(('run', RED), ('edit', SOURCE), ('run', output))
            for stage in ('fix', 'test'):
                with self.subTest(runner=runner, stage=stage), \
                        self.assertRaisesRegex(ValueError, 'ran no tests.*not a green run.*test filter'):
                    WF.validation_checked(trace, stage, CONFIG)

    def test_the_refusal_names_the_command_and_what_it_printed(self):
        with self.assertRaises(ValueError) as caught:
            WF.validation_checked(rows(('run', EMPTY['xcodebuild'])), 'test', CONFIG)
        message = str(caught.exception)
        self.assertIn(COMMAND + ' passed but ran no tests', message)
        self.assertIn('Executed 0 tests, with 0 failures', message)

    def test_a_failing_run_with_no_tests_is_named_too(self):
        with self.assertRaisesRegex(ValueError, 'ended with exit 5 but ran no tests'):
            WF.validation_checked(rows(('run', EMPTY['unittest 3.12'])), 'test', CONFIG)

    def test_a_run_with_no_tests_is_never_the_red_run(self):
        empty_red = 'Exit code 1\nFAILED: No tests found, exiting with code 1'
        self.assertFalse(WF.validation_evidence(rows(('run', empty_red)), CONFIG)[0]['assertion_failure'])
        with self.assertRaisesRegex(ValueError, 'red-before'):
            WF.validation_checked(rows(('run', empty_red), ('edit', SOURCE), ('run', GREEN)), 'fix', CONFIG)

    def test_a_real_red_then_green_still_passes(self):
        evidence = WF.validation_checked(rows(('run', RED), ('edit', SOURCE), ('run', GREEN)), 'fix', CONFIG)
        self.assertFalse(evidence[-1]['no_tests'])
        self.assertEqual(WF.validation_checked(rows(('run', GREEN)), 'test', CONFIG)[-1]['exit_code'], 0)

    def test_an_empty_run_earlier_does_not_matter_when_the_last_run_ran_tests(self):
        WF.validation_checked(rows(('run', EMPTY['xcodebuild']), ('run', GREEN)), 'test', CONFIG)

    def test_a_test_only_fix_needs_a_last_run_that_ran_tests(self):
        config = {**CONFIG, 'test_only': True}
        with self.assertRaisesRegex(ValueError, 'ran no tests'):
            WF.validation_checked(rows(('edit', TEST), ('run', EMPTY['xcodebuild'])), 'fix', config)
        WF.validation_checked(rows(('edit', TEST), ('run', GREEN)), 'fix', config)

    def test_the_run_after_the_last_edit_must_run_tests(self):
        # The check behind accept for a Fix a limit stopped, and after the last edit of any Fix.
        with self.assertRaisesRegex(ValueError, 'ran no tests'):
            WF.green_after_last_edit(rows(('run', RED), ('edit', TEST), ('run', EMPTY['xcodebuild'])), CONFIG)
        WF.green_after_last_edit(rows(('run', RED), ('edit', TEST), ('run', GREEN)), CONFIG)


if __name__ == '__main__':
    unittest.main()
