"""A failing XCTest or Swift Testing run is red even when a build script printed noise.

In a real Xcode run the project's SwiftLint Run Script phase began with `if $CI eq true`.
With CI unset, every build printed `eq: command not found` and went on. The host read that
line as an environment error, so the run where the new tests failed on the old code never
counted as the red run, and Fix stopped with "No observed assertion red-before/green-after"
although the tests had run and failed. XCTest and Swift Testing print their counts only after
tests ran, so a count of failing tests there now wins over such a line.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_workflow as fixtures

WF = fixtures.WF
COMMAND = ("xcodebuild test -project Lib.xcodeproj -scheme Lib -destination 'platform=iOS Simulator,id=SIM' "
           "-parallel-testing-enabled NO -only-testing:LibTests/ParserTests")
CONFIG = {'test_commands': [COMMAND]}
SOURCE = 'Sources/Lib/Parser.swift'
NOISE = ('/Users/me/lib/DerivedData/Build/Intermediates.noindex/Lib.build/Debug-iphonesimulator/Lib.build/'
         'Script-6C0D2A341E0A6F5000C45545.sh: line 2: eq: command not found\n'
         'warning: SwiftLint not installed, download from https://github.com/realm/SwiftLint\n')
XCTEST_RED = ('Exit code 65\n' + NOISE
              + "ParserTests.swift:40: error: -[LibTests.ParserTests testAliasAcrossDocuments] : "
                "XCTAssertNil failed: \"2\" is not nil\n"
              + "Test Suite 'Selected tests' failed at 2026-12-31 23:16:02.118.\n"
                "\t Executed 36 tests, with 4 failures (0 unexpected) in 0.152 (0.190) seconds\n** TEST FAILED **")
SWIFT_TESTING_RED = ('Exit code 1\n' + NOISE
                     + '\u2718 Test "Alias across documents" recorded an issue at ParserTests.swift:12:5\n'
                       '\u2718 Test run with 5 tests in 2 suites failed after 0.010 seconds with 1 issue.')
GREEN = (NOISE + "Test Suite 'Selected tests' passed at 2026-12-31 23:16:40.501.\n"
         "\t Executed 36 tests, with 0 failures (0 unexpected) in 0.150 (0.188) seconds\n** TEST SUCCEEDED **")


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


def first(output):
    return WF.validation_evidence(rows(('run', output)), CONFIG)[0]


class FailureCountTests(unittest.TestCase):
    def test_xctest_and_swift_testing_failure_counts_are_read(self):
        self.assertEqual(WF.runner_failures(XCTEST_RED), 4)
        self.assertEqual(WF.runner_failures(SWIFT_TESTING_RED), 1)
        self.assertEqual(WF.runner_failures("\t Executed 1 test, with 1 failure (0 unexpected) in 0.0 seconds"), 1)

    def test_no_failures_or_no_count_reads_as_zero(self):
        self.assertEqual(WF.runner_failures(GREEN), 0)
        self.assertEqual(WF.runner_failures('\u2714 Test run with 5 tests in 2 suites passed after 0.01 seconds.'), 0)
        self.assertEqual(WF.runner_failures('Exit code 65\n' + NOISE + '** TEST FAILED **'), 0)
        self.assertEqual(WF.runner_failures('FAILED (failures=2)\ncommand not found'), 0)


class RedRunTests(unittest.TestCase):
    def test_failing_tests_after_build_noise_are_the_red_run(self):
        for output in (XCTEST_RED, SWIFT_TESTING_RED):
            with self.subTest(output=output[-60:]):
                item = first(output)
                self.assertFalse(item['environment_error'])
                self.assertTrue(item['assertion_failure'])

    def test_fix_passes_with_red_then_green_and_the_same_noise_in_both(self):
        evidence = WF.validation_checked(rows(('run', XCTEST_RED), ('edit', SOURCE), ('run', GREEN)), 'fix', CONFIG)
        self.assertTrue(evidence[0]['assertion_failure'])
        self.assertEqual(evidence[-1]['exit_code'], 0)

    def test_a_build_that_failed_before_any_test_is_still_an_environment_error(self):
        broken = ('Exit code 65\n' + NOISE + "Parser.swift:12:5: error: cannot find 'anchors' in scope\n"
                  '** TEST FAILED **\n\nThe following build commands failed:\n\tCompileSwift normal arm64')
        item = first(broken)
        self.assertTrue(item['environment_error'])
        self.assertFalse(item['assertion_failure'])
        with self.assertRaisesRegex(ValueError, 'red-before'):
            WF.validation_checked(rows(('run', broken), ('edit', SOURCE), ('run', GREEN)), 'fix', CONFIG)

    def test_a_failed_exit_with_no_failing_test_is_not_red(self):
        crashed = ('Exit code 65\n' + NOISE + "\t Executed 36 tests, with 0 failures (0 unexpected) in 0.1 seconds\n"
                   'Testing failed:\n\tLib (12345) encountered an error\n** TEST FAILED **')
        self.assertFalse(first(crashed)['assertion_failure'])

    def test_other_runners_keep_the_environment_error_rule(self):
        pytest_red = 'Exit code 1\nsh: 1: lint: command not found\nE   AssertionError\n=== 1 failed, 3 passed in 0.10s ==='
        item = first(pytest_red)
        self.assertTrue(item['environment_error'])
        self.assertFalse(item['assertion_failure'])
        python_import = 'Exit code 1\nModuleNotFoundError: No module named lib\n\t Executed 0 tests, with 0 failures'
        self.assertTrue(first(python_import)['environment_error'])


if __name__ == '__main__':
    unittest.main()
