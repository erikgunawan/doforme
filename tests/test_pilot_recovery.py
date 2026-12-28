"""Regression coverage for failures observed in the real KlikDown pilot."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import antigravity_runtime as A
import antigravity_commands as C
import guided_workflow as G
import run_workflow as W
from execution_runtime import ExecutionError, ExecutionResult
import test_workflow as F


class PilotRecoveryTests(unittest.TestCase):
    def setUp(self):
        F.WorkflowTests.setUp(self)
        self.config = W.config_checked(self.repo, self.config)
        self.issue = {k: v for k, v in self.config.items() if k != 'test_runners'}

    def test_aborted_worker_retains_receipts_after_temporary_folder_cleanup(self):
        for reason in ('timeout', 'cancelled', 'output_limit'):
            for partial in (None, ExecutionResult(-15, 'bounded partial output', '', 22)):
                executor = A.AntigravityExecutor()
                observed = {}

                def aborted(argv, *, cwd, env, timeout_seconds, input_text=None):
                    scope = json.loads(env['DOFORME_AGY_GUARD'])
                    folder = Path(scope['receipts'])
                    observed['folder'] = folder
                    guard = {'step': 1, 'decision': 'deny', 'call': {'tool': 'Bash'}}
                    (folder / 'guard-1.json').write_text(json.dumps(guard))
                    # A real broker execution, not a model claim. The fixture
                    # command may pass/fail; either outcome must be retained.
                    observed['receipt'] = C.execute(scope, len(scope['commands']) - 1)
                    raise ExecutionError(reason, partial)

                with self.subTest(reason=reason, partial=bool(partial)), patch.object(A, 'run_process', side_effect=aborted):
                    with self.assertRaises(ExecutionError) as raised:
                        executor('fix', self.repo, 'fixture prompt', self.config)
                self.assertEqual(raised.exception.reason, reason)
                self.assertFalse(observed['folder'].exists())
                header = executor.last_trace[0]
                self.assertEqual(header['execution_failure'], reason)
                self.assertEqual(header['execution_receipts'], [observed['receipt']])
                self.assertEqual(header['guard_receipts'][0]['decision'], 'deny')
                self.assertEqual(header['policy']['config'], self.config)
                self.assertEqual(header['antigravity_partial_stdout'], partial.stdout if partial else '')
                # A diagnostic header cannot become a valid terminal trace.
                with self.assertRaises(ValueError):
                    A.check_normalized_trace(executor.last_trace, 'fix', self.config, self.repo)

    def test_reviewed_setup_timeout_is_bounded_previewed_and_optional(self):
        data = {'requirements_text': 'Owner confirmed AC-1: preserve fixture values.',
                'test_commands': self.config['test_commands'], 'timeout_seconds': 600}
        preview = G.setup(self.repo, data)
        self.assertEqual(preview['profile']['timeout_seconds'], 600)
        self.assertFalse((self.repo / '.doforme/repository.json').exists())
        changed = {**data, 'timeout_seconds': 300}
        with self.assertRaisesRegex(ValueError, 'changed since preview'):
            G.setup(self.repo, changed, preview['digest'])
        G.setup(self.repo, data, preview['digest'])
        saved = json.loads((self.repo / '.doforme/repository.json').read_text())
        self.assertEqual(saved['timeout_seconds'], 600)
        legacy = {k:v for k,v in data.items() if k != 'timeout_seconds'}
        self.assertEqual(G.setup(self.repo, legacy)['profile']['timeout_seconds'], 600)
        self.assertEqual(G.setup(self.repo, {**data, 'timeout_seconds': 1800})['profile']['timeout_seconds'], 1800)
        for timeout in (0, 1801, True, '600', 300.5):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                G.setup(self.repo, {**data, 'timeout_seconds': timeout})
        from repo_profile import compose
        with self.assertRaisesRegex(ValueError, 'cannot increase repository limit'):
            compose(self.repo, {**saved, 'timeout_seconds': 180}, {**self.issue, 'timeout_seconds': 600})

    def rows(self, output, *, error=True, code=1):
        command = self.config['test_commands'][0]
        return [{'message': {'content': [
            {'type': 'tool_use', 'id': 'r', 'name': 'Bash', 'input': {'command': command}},
            {'type': 'tool_result', 'tool_use_id': 'r', 'is_error': error,
             'content': 'Exit code ' + str(code) + '\n' + output}]}}]

    def test_localized_harness_red_then_green_satisfies_existing_gate(self):
        red = ('GAGAL  tests/dashboard-render.test.js  Rilis Login (AC-1)\n'
               '       Board harus memiliki tepat 3 kolom status sesuai D3\n'
               'GAGAL  tests/dashboard-render.test.js  Android (AC-3)\n'
               '       Board harus memiliki tepat 3 kolom status sesuai D3\n'
               '\n16 test, 14 lulus, 2 gagal\n')
        self.assertTrue(W.validation_evidence(self.rows(red), self.config)[0]['assertion_failure'])
        # Distinct tool IDs are necessary for red/green evidence binding.
        green = self.rows('16 test, 16 lulus, 0 gagal\n', error=False, code=0)
        green[0]['message']['content'][0]['id'] = 'g'
        green[0]['message']['content'][1]['tool_use_id'] = 'g'
        evidence = W.validation_checked(self.rows(red) + green, 'fix', self.config)
        self.assertEqual([x['exit_code'] for x in evidence], [1, 0])
        for invalid in (
            'GAGAL\n',
            '16 test, 14 lulus, 2 gagal\n',
            red.replace('14 lulus', '15 lulus'),
            red.replace('2 gagal', '1 gagal'),
            red + '16 test, 14 lulus, 2 gagal\n',
            red.replace('Board harus', 'SyntaxError: Board harus'),
            red.replace('Board harus', 'TypeError: Board harus'),
            red + 'ModuleNotFoundError: missing dependency\n',
        ):
            with self.subTest(invalid=invalid):
                self.assertFalse(W.validation_evidence(self.rows(invalid), self.config)[0]['assertion_failure'])
        self.assertFalse(W.validation_evidence(self.rows(red, error=False, code=0), self.config)[0]['assertion_failure'])
