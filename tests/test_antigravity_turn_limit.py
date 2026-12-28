"""The Antigravity turn limit: the guard counts tool calls, the executor reports the stop as a turn limit.

Synthetic hook inputs and streams, not a real Antigravity run."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import antigravity_runtime as A
import build_antigravity as B
import guided_workflow as G
import run_workflow as W
from execution_runtime import ExecutionError, ExecutionResult
import test_antigravity as T
import test_workflow as F


class ClaimTurnTests(unittest.TestCase):
    def test_each_call_takes_one_slot_and_the_call_past_the_last_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual([A.claim_turn(folder, 3) for _ in range(3)], [True, True, True])
            self.assertFalse((Path(folder) / A.TURN_LIMIT_MARKER).exists())
            self.assertFalse(A.claim_turn(folder, 3))
            self.assertTrue((Path(folder) / A.TURN_LIMIT_MARKER).exists())
            self.assertFalse(A.claim_turn(folder, 3))

    def test_a_missing_or_malformed_limit_refuses_instead_of_allowing(self):
        with tempfile.TemporaryDirectory() as folder:
            for limit in (None, 0, -1, True, 2.0, '5'):
                with self.subTest(limit=limit), self.assertRaises(ValueError):
                    A.claim_turn(folder, limit)
            self.assertEqual(os.listdir(folder), [])


class AntigravityTurnLimitTests(unittest.TestCase):
    setUp = F.WorkflowTests.setUp
    executor = F.WorkflowTests.executor

    def test_guard_script_refuses_the_call_past_max_turns_and_every_later_call(self):
        bundle = self.base / 'bundle'; B.build(bundle)
        helper = bundle / 'scripts/antigravity_guard.py'
        receipts = self.base / 'receipts'; receipts.mkdir()
        env = dict(os.environ)
        env['DOFORME_AGY_GUARD'] = json.dumps({'repo': str(self.repo), 'skills': str(ROOT / 'skills'),
                                               'receipts': str(receipts), 'config': {'max_turns': 2}})
        decisions = []
        for step in range(1, 5):
            result = subprocess.run([sys.executable, '-B', str(helper)], input=json.dumps({
                'stepIdx': step, 'toolCall': {'name': 'read_file', 'args': {'Path': str(self.repo / 'source.py')}}}),
                text=True, capture_output=True, env=env, check=True)
            decisions.append(json.loads(result.stdout)['decision'])
        self.assertEqual(decisions, ['allow', 'allow', 'deny', 'deny'])
        self.assertTrue((receipts / A.TURN_LIMIT_MARKER).exists())
        self.assertTrue((receipts / 'denied').exists())
        self.assertEqual(len(list(receipts.glob('guard-*.json'))), 4)

    def test_guard_script_refuses_a_marked_worker_whose_policy_has_no_turn_limit(self):
        bundle = self.base / 'bundle'; B.build(bundle)
        receipts = self.base / 'receipts'; receipts.mkdir()
        env = dict(os.environ)
        env['DOFORME_AGY_GUARD'] = json.dumps({'repo': str(self.repo), 'skills': str(ROOT / 'skills'), 'receipts': str(receipts)})
        result = subprocess.run([sys.executable, '-B', str(bundle / 'scripts/antigravity_guard.py')], input=json.dumps({
            'stepIdx': 1, 'toolCall': {'name': 'read_file', 'args': {'Path': str(self.repo / 'source.py')}}}),
            text=True, capture_output=True, env=env, check=True)
        self.assertEqual(json.loads(result.stdout)['decision'], 'deny')

    def stage(self, side_effect):
        config = {**self.config, 'timeout_seconds': 30, 'max_turns': 4}
        executor = A.AntigravityExecutor()
        with patch.object(A, 'run_process', side_effect=side_effect) as process:
            with self.assertRaises(W.StageLimit) as caught:
                executor('analyze', self.repo, 'fixture', config)
        return caught.exception, executor, process

    def test_a_stage_the_guard_stopped_at_its_turn_limit_fails_as_a_turn_limit(self):
        expected, _ = self.executor('analyze', self.repo, '', self.config)
        # The worker answered after the refusal, even with a well-formed result: still a turn limit.
        stdout = '\n'.join(json.dumps(row) for row in T.events(self.repo / 'source.py', expected))
        def limited(*args, **kwargs):
            Path(json.loads(kwargs['env']['DOFORME_AGY_GUARD'])['receipts'], A.TURN_LIMIT_MARKER).touch()
            return ExecutionResult(0, stdout, '', len(stdout))
        error, executor, process = self.stage(limited)
        self.assertEqual((error.limit, W.stopped_limit(error)), ('turn_limit', 'turn_limit'))
        self.assertIn('turn limit reached (4 tool calls', str(error))
        self.assertEqual(executor.last_trace[0]['execution_failure'], 'turn_limit')
        self.assertEqual(executor.last_trace[0]['antigravity_partial_stdout'], stdout)
        content = json.loads(process.call_args.kwargs['input_text'])['message']['content']
        self.assertIn('at most 4 tool calls', content)

    def test_a_timeout_after_the_turn_limit_reports_the_turn_limit(self):
        def limited(*args, **kwargs):
            Path(json.loads(kwargs['env']['DOFORME_AGY_GUARD'])['receipts'], A.TURN_LIMIT_MARKER).touch()
            raise ExecutionError('timeout', ExecutionResult(None, '{"event": "init"}', '', 17))
        error, executor, _ = self.stage(limited)
        self.assertEqual(error.limit, 'turn_limit')
        self.assertEqual(executor.last_trace[0]['execution_failure'], 'turn_limit')

    def test_a_plain_timeout_is_still_a_time_limit(self):
        def slow(*args, **kwargs):
            raise ExecutionError('timeout')
        with patch.object(A, 'run_process', side_effect=slow), self.assertRaises(ExecutionError) as caught:
            A.AntigravityExecutor()('analyze', self.repo, 'fixture', {**self.config, 'timeout_seconds': 30, 'max_turns': 4})
        self.assertEqual(W.stopped_limit(caught.exception), 'time_limit')

    def test_the_preview_names_the_turn_limit_and_says_the_dollar_cap_is_not_enforced(self):
        (self.repo / 'docs/bugs').mkdir(parents=True)
        (self.repo / 'docs/bugs/BUG-301-example.md').write_text('Reported bug')
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'fixture sources'], cwd=self.repo, check=True)
        root, data = self.base / 'private-state', {'requirements': ['requirements.md']}
        preview = G.prepare(self.repo, 'BUG-301', data, root=root)
        G.prepare(self.repo, 'BUG-301', data, preview['digest'], root)
        with patch.object(A, 'runtime_identity', return_value={'name': 'antigravity', 'adapter_version': 3}):
            proposal = G.run(self.repo, 'BUG-301', 'analyze', root=root, runtime='antigravity')
        limits = proposal['runtime_limits']
        self.assertEqual(limits['max_budget_usd'], 'not_enforced')
        self.assertEqual(limits['max_turns_counts'], 'tool_calls')
        self.assertEqual(limits['max_turns'], proposal['config']['max_turns'])

if __name__ == '__main__':
    unittest.main()
