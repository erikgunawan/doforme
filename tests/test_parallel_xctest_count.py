"""xcodebuild with parallel testing on still gives a test count.

In a real Xcode run the test plan ran its test target in parallel, on simulator clones, in two
configurations. xcodebuild printed no "Executed N tests" line, only one line per test case and run
("Test case 'X.y()' passed on 'Clone 1 of ...'"), so the setup probe reported count_unknown, and
Fix and Test could not tell a run that ran tests from one that ran none. The host now counts those
lines: test case runs that passed or failed, and the ones that failed.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_workflow as fixtures

WF = fixtures.WF
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import test_probe as PROBE

COMMAND = ("xcodebuild test -project Lib.xcodeproj -scheme Lib -destination 'platform=iOS Simulator,id=SIM' "
           "-only-testing:LibTests/ParserTests")
CONFIG = {'test_commands': [COMMAND]}
SOURCE = 'Sources/Lib/Parser.swift'
NOISE = 'Script-6C0D2A341E0A6F5000C45545.sh: line 2: eq: command not found\n'


def case(name, result, clone):
    return ("Test case 'ParserTests." + name + "()' " + result + " on 'Clone 1 of iPhone 17 - xctest (" + clone
            + ")' (0.004 seconds)\n")


GREEN = (NOISE + '\nTest session results, code coverage, and logs:\n\t/tmp/Test-Lib.xcresult\n\n** TEST SUCCEEDED **\n\n'
         'Testing started\n'
         "Test suite 'ParserTests' started on 'Clone 1 of iPhone 17 - xctest (8811)'\n"
         "Test suite 'ParserTests' started on 'Clone 1 of iPhone 17 - xctest (8791)'\n"
         + case('testAlias', 'passed', '8811') + case('testAnchor', 'passed', '8811')
         + case('testAlias', 'passed', '8791') + case('testAnchor', 'passed', '8791'))
RED = ('Exit code 65\n' + NOISE
       + "ParserTests.swift:40: error: -[LibTests.ParserTests testAlias] : XCTAssertNil failed: \"2\" is not nil\n"
       + '\n** TEST FAILED **\n\nTesting started\n'
       + case('testAlias', 'failed', '8811') + case('testAnchor', 'passed', '8811')
       + case('testAlias', 'failed', '8791') + case('testAnchor', 'passed', '8791'))
SKIPPED = ('** TEST SUCCEEDED **\n\nTesting started\n' + case('testAlias', 'skipped', '8811')
           + case('testAnchor', 'skipped', '8811'))
SERIAL = ("Test Case '-[LibTests.ParserTests testAlias]' passed (0.001 seconds).\n"
          "\t Executed 2 tests, with 0 failures (0 unexpected) in 0.002 (0.003) seconds\n** TEST SUCCEEDED **")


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


class CountTests(unittest.TestCase):
    def test_parallel_lines_give_the_runs_that_passed_or_failed(self):
        self.assertEqual(WF.parallel_test_cases(GREEN), (4, 0, 4))
        self.assertEqual(WF.parallel_test_cases(RED), (4, 2, 4))
        self.assertEqual(WF.tests_executed(GREEN), 4)
        self.assertEqual(WF.runner_failures(RED), 2)

    def test_a_parallel_run_that_only_skipped_ran_no_tests(self):
        self.assertEqual(WF.tests_executed(SKIPPED), 0)
        self.assertIn('0 test case run(s) passed or failed', WF.no_tests_executed(SKIPPED))

    def test_serial_output_is_read_as_before(self):
        self.assertEqual(WF.parallel_test_cases(SERIAL), (0, 0, 0))
        self.assertEqual(WF.tests_executed(SERIAL), 2)
        self.assertIsNone(WF.tests_executed('** TEST SUCCEEDED **'))

    def test_the_probe_reports_tests_ran_with_doforme_s_count_line(self):
        found, line, _ = PROBE.outcome(GREEN, 0, None, COMMAND)
        self.assertEqual(found, 'ran_tests')
        self.assertEqual(line, 'xcodebuild parallel testing: 4 test case run(s) passed or failed (0 failed, 0 skipped)')
        self.assertEqual(PROBE.outcome(SKIPPED, 0, None, COMMAND)[0], 'no_tests_selected')


class StageTests(unittest.TestCase):
    def test_a_parallel_red_run_counts_despite_build_noise(self):
        item = WF.validation_evidence(rows(('run', RED)), CONFIG)[0]
        self.assertFalse(item['environment_error'])
        self.assertTrue(item['assertion_failure'])

    def test_fix_passes_with_a_parallel_red_then_green(self):
        evidence = WF.validation_checked(rows(('run', RED), ('edit', SOURCE), ('run', GREEN)), 'fix', CONFIG)
        self.assertFalse(evidence[-1]['no_tests'])

    def test_a_final_parallel_run_that_only_skipped_is_not_green(self):
        with self.assertRaisesRegex(ValueError, 'ran no tests'):
            WF.validation_checked(rows(('run', SKIPPED)), 'test', CONFIG)


if __name__ == '__main__':
    unittest.main()
