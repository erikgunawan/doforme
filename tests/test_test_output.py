"""A long failing test run keeps its whole output where the worker and the host can read it.

doforme sends each authorized test command of the fix and test stages on to its own
runner, which saves the whole output in the stage's private folder and shows the
worker a short view naming that file.
"""
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import antigravity_commands as C
import claude_path_guard as G
import test_output as T
import test_workflow as fixtures

WF = fixtures.WF

# Prints a TAP run of 4000 tests whose one failure sits in the middle, then exits 1.
LONG_RED = ("import sys\nfor n in range(1, 4001):\n"
            "    print('not ok %d - quadratic table cell %d' % (n, n) if n == 1999 else 'ok %d - spec %d' % (n, n))\n"
            "    if n == 1999: print('  AssertionError [ERR_ASSERTION]: took 812 calls')\n"
            "print('# tests 4000'); print('# pass 3999'); print('# fail 1'); sys.exit(1)\n")


class TestOutputTests(unittest.TestCase):
    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        (self.repo / 'long_red.py').write_text(LONG_RED)
        (self.repo / 'short_green.py').write_text("print('3 checks OK')\n")
        for command in (['git', 'add', '.'], ['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                                              'commit', '-qm', 'runs']):
            subprocess.run(command, cwd=self.repo, check=True)
        self.private = self.base / 'worker'
        self.private.mkdir(mode=0o700)
        self.config = {**self.config, 'test_commands': [shlex.join([sys.executable, '-B', 'long_red.py']),
                                                         shlex.join([sys.executable, '-B', 'short_green.py'])]}
        self.gate = WF.output_gate(self.private, self.repo, self.config)
        self.outputs = Path(json.loads(self.gate.read_text())['outputs'])

    def runner(self, index):
        out = io.StringIO()
        code = T.run(str(self.gate), index, out)
        return code, out.getvalue()

    @staticmethod
    def call(ident, name, data):
        return {'message': {'content': [{'type': 'tool_use', 'id': ident, 'name': name, 'input': data}]}}

    @staticmethod
    def result(ident, error, content):
        return {'message': {'content': [{'type': 'tool_result', 'tool_use_id': ident, 'is_error': error, 'content': content}]}}

    # The view the worker sees.

    def test_a_short_output_is_shown_whole(self):
        self.assertEqual(T.bounded_view('ok 1\n'), ('ok 1\n', False))

    def test_a_long_output_keeps_its_start_its_failures_and_its_end(self):
        text = 'TAP version 13\n' + ''.join('ok %d\n' % n for n in range(5000)) + 'not ok 9 - cell\n' + \
               ''.join('ok %d\n' % n for n in range(5000)) + '# fail 1\n'
        view, shortened = T.bounded_view(text)
        self.assertTrue(shortened)
        self.assertLess(len(view), 9_000)
        self.assertTrue(view.startswith('TAP version 13'))
        self.assertIn('not ok 9 - cell', view)
        self.assertTrue(view.endswith('# fail 1\n'))
        self.assertIn(str(len(text)) + ' characters', view)

    def test_too_many_failure_lines_are_capped(self):
        text = 'x' * 2000 + ''.join('not ok %d - case\n' % n for n in range(3000)) + 'y' * 4000
        view, _ = T.bounded_view(text)
        self.assertLess(len(view), 9_000)
        self.assertIn('more lines that name failures or errors are in the saved output', view)

    # The runner.

    def test_a_long_red_run_saves_its_whole_output_and_names_the_file(self):
        code, view = self.runner(0)
        self.assertEqual(code, 1)
        saved = sorted(self.outputs.iterdir())
        self.assertEqual([path.name for path in saved], ['run-1.txt'])
        whole = saved[0].read_text()
        self.assertIn('not ok 1999 - quadratic table cell 1999', whole)
        self.assertEqual(whole.count('\nok '), 3998)
        self.assertLess(len(view), 10_000)  # Under the cut Claude Code makes in a failing command's output.
        self.assertIn('not ok 1999 - quadratic table cell 1999', view)
        self.assertIn('# fail 1', view)
        named = [line for line in view.splitlines() if line.startswith(T.SAVED_NOTE)]
        self.assertEqual(named, [T.SAVED_NOTE + str(saved[0])] * 2)
        # A cut in the middle of the view keeps the note at its start and at its end.
        self.assertTrue(view.splitlines()[1].startswith(T.SAVED_NOTE))
        self.assertTrue(view.rstrip('\n').splitlines()[-1].startswith(T.SAVED_NOTE))
        self.assertEqual(saved[0].stat().st_mode & 0o077, 0)

    def test_a_short_run_is_shown_whole_and_each_run_gets_its_own_file(self):
        self.assertEqual(self.runner(1), (0, '3 checks OK\n'))
        self.assertEqual(self.runner(1), (0, '3 checks OK\n'))
        self.assertEqual(sorted(path.name for path in self.outputs.iterdir()), ['run-1.txt', 'run-2.txt'])

    def test_the_runner_runs_only_an_authorized_command_in_the_repository(self):
        with self.assertRaisesRegex(ValueError, 'not an authorized test command'):
            T.run(str(self.gate), 2, io.StringIO())
        script = Path(T.__file__)
        done = subprocess.run([sys.executable, '-B', str(script), '--gate', str(self.gate), '--run', '1'],
                              cwd=self.base, capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout), (0, '3 checks OK\n'))
        done = subprocess.run([sys.executable, '-B', str(script), '--gate', str(self.gate), '--run', '-1'],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 2)

    def test_the_runner_refuses_a_linked_outputs_folder(self):
        os.rmdir(self.outputs)
        (self.base / 'elsewhere').mkdir()
        os.symlink(self.base / 'elsewhere', self.outputs)
        with self.assertRaisesRegex(ValueError, 'saved output folder missing'):
            T.run(str(self.gate), 1, io.StringIO())

    # The hook.

    def test_the_hook_sends_only_an_exact_authorized_command_to_the_runner(self):
        command = self.config['test_commands'][0]
        answer = T.hook(str(self.gate), {'tool_name': 'Bash', 'tool_input': {'command': command, 'timeout': 600000}})
        output = answer['hookSpecificOutput']
        self.assertEqual(output['permissionDecision'], 'allow')
        self.assertEqual(output['updatedInput'], {'command': T.runner_call(str(self.gate), 0), 'timeout': 600000})
        for event in ({'tool_name': 'Bash', 'tool_input': {'command': command + ' --verbose'}},
                      {'tool_name': 'Bash', 'tool_input': {'command': 'git status'}},
                      {'tool_name': 'Bash', 'tool_input': {'command': command, 'run_in_background': True}},
                      {'tool_name': 'Read', 'tool_input': {'file_path': command}}):
            with self.subTest(event=event):
                self.assertIsNone(T.hook(str(self.gate), event))

    def test_a_hook_that_cannot_read_its_gate_lets_the_command_run_as_typed(self):
        script = Path(T.__file__)
        event = json.dumps({'tool_name': 'Bash', 'tool_input': {'command': self.config['test_commands'][0]}})
        for gate in (self.base / 'missing.json', self.repo / 'source.py'):
            done = subprocess.run([sys.executable, '-B', str(script), '--hook', '--gate', str(gate)],
                                  input=event, capture_output=True, text=True)
            self.assertEqual((done.returncode, done.stdout), (0, ''))
        done = subprocess.run([sys.executable, '-B', str(script), '--hook', '--gate', str(self.gate)],
                              input=event, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout)['hookSpecificOutput']['updatedInput']['command'],
                         T.runner_call(str(self.gate), 0))

    # The worker's settings and the path guard.

    def test_worker_settings_add_the_hook_and_let_the_guard_open_saved_output(self):
        settings = WF.worker_settings([], (self.repo, WF.PLUGIN), None, self.gate)
        hooks = settings['hooks']['PreToolUse']
        self.assertIn('--saved ' + shlex.quote(str(self.outputs)), hooks[0]['hooks'][0]['command'])
        self.assertEqual(hooks[1]['matcher'], 'Bash')
        self.assertIn('test_output.py', hooks[1]['hooks'][0]['command'])
        self.assertEqual(shlex.split(hooks[1]['hooks'][0]['command'])[-3:], ['--hook', '--gate', str(self.gate)])
        plain = WF.worker_settings([], (self.repo, WF.PLUGIN))
        self.assertEqual(len(plain['hooks']['PreToolUse']), 1)
        self.assertNotIn('--saved', plain['hooks']['PreToolUse'][0]['hooks'][0]['command'])

    def test_the_guard_opens_only_files_in_the_saved_folder_for_read_and_grep(self):
        self.runner(0)
        saved = str(self.outputs / 'run-1.txt')
        roots, folders = G.folders_from(['--root', str(self.repo), '--saved', str(self.outputs)])
        self.assertIsNone(G.refused('Read', {'file_path': saved}, roots, saved=folders))
        self.assertIsNone(G.refused('Grep', {'path': saved, 'pattern': 'not ok'}, roots, saved=folders))
        for tool, data in (('Edit', {'file_path': saved}), ('Write', {'file_path': saved}),
                           ('Glob', {'path': str(self.outputs), 'pattern': '*'}),
                           ('Grep', {'path': str(self.outputs), 'pattern': 'x'}),
                           ('Read', {'file_path': str(self.private / 'output-gate.json')}),
                           ('Grep', {'path': os.path.expanduser('~/.claude'), 'pattern': 'quadratic_table'})):
            with self.subTest(tool=tool, data=data):
                self.assertIn('outside the repository', G.refused(tool, data, roots, saved=folders))
        self.assertIn('outside the repository', G.refused('Read', {'file_path': saved}, roots))

    def test_the_executor_allows_the_runner_calls_and_returns_the_saved_runs(self):
        from execution_runtime import ExecutionResult
        expected, _ = fixtures.WorkflowTests.executor(self, 'fix', self.repo, '', self.config)
        seen = {}

        def worker(argv, **kwargs):
            settings = json.loads(argv[argv.index('--settings') + 1])
            seen['tools'] = argv[argv.index('--allowedTools') + 1:]
            seen['env'] = kwargs['env']
            seen['hooks'] = settings['hooks']['PreToolUse']
            if len(seen['hooks']) > 1:
                gate = shlex.split(seen['hooks'][1]['hooks'][0]['command'])[-1]
                seen['gate'] = gate
                T.run(gate, 0, io.StringIO())  # As Claude Code would, after the hook sent the command on.
            output = json.dumps({'type': 'result', 'is_error': False, 'permission_denials': [], 'structured_output': expected})
            return ExecutionResult(0, output, '', len(output))

        config = {**self.config, 'max_turns': 10, 'max_budget_usd': 1, 'timeout_seconds': 30, 'edit_paths': ['source.py']}
        with patch.object(WF, 'run_process', side_effect=worker):
            result, rows = WF.ClaudeExecutor()('fix', self.repo, 'prompt', config)
        self.assertEqual(result, expected)
        for index in range(2):
            self.assertIn('Bash(' + T.runner_call(seen['gate'], index) + ')', seen['tools'])
        self.assertEqual(seen['env']['BASH_MAX_OUTPUT_LENGTH'], str(WF.BASH_OUTPUT_CHARS))
        runs = WF.saved_runs(rows)
        self.assertEqual(len(runs), 1)
        self.assertIn('not ok 1999', next(iter(runs.values())))
        self.assertFalse(Path(seen['gate']).exists())  # The private folder is gone after the stage.
        with patch.object(WF, 'run_process', side_effect=worker):
            WF.ClaudeExecutor()('analyze', self.repo, 'prompt', config)
        self.assertNotIn('output-gate', ' '.join(seen['tools']))
        self.assertEqual(len(seen['hooks']), 1)

    # The host.

    def saved_red_trace(self):
        command = self.config['test_commands'][0]
        code, view = self.runner(0)
        path = os.path.realpath(self.outputs / 'run-1.txt')
        return command, path, view, [self.call('a', 'Bash', {'command': command}),
                                     self.result('a', True, 'Exit code 1\n' + view),
                                     self.call('r', 'Grep', {'path': path, 'pattern': 'not ok'}),
                                     *WF.saved_run_rows(self.outputs)]

    def test_evidence_is_judged_from_the_whole_saved_run(self):
        command, path, view, rows = self.saved_red_trace()
        # A view without failure lines: the host still finds the failure in the saved run.
        quiet = view.replace('not ok', 'skipped').replace('AssertionError [ERR_ASSERTION]', 'note').replace('# fail', '# n')
        rows[1] = self.result('a', True, 'Exit code 1\n' + quiet)
        config = {**self.config, 'test_commands': [command]}
        evidence = WF.validation_evidence(rows, config)
        self.assertEqual(evidence[0]['exit_code'], 1)
        self.assertTrue(evidence[0]['assertion_failure'])
        self.assertIn('not ok 1999', evidence[0]['output'])
        # A trace without the host's row is judged from the view alone.
        self.assertFalse(WF.validation_evidence(rows[:3], config)[0]['assertion_failure'])

    def test_the_audit_allows_reading_only_the_saved_runs(self):
        command, path, view, rows = self.saved_red_trace()
        config = {**self.config, 'test_commands': [command]}
        WF.audit_calls(self.repo, rows, 'fix', config)
        WF.audit_calls(self.repo, [*rows[:2], self.call('r', 'Read', {'file_path': path}), rows[3]], 'test', config)
        with self.assertRaisesRegex(ValueError, 'outside target'):
            WF.audit_calls(self.repo, rows[:3], 'fix', config)  # No host row for that file.
        with self.assertRaisesRegex(ValueError, 'outside target'):
            WF.audit_calls(self.repo, rows[2:], 'review', config)
        other = self.call('o', 'Read', {'file_path': str(self.private / 'output-gate.json')})
        with self.assertRaisesRegex(ValueError, 'outside target'):
            WF.audit_calls(self.repo, [*rows, other], 'fix', config)

    def test_only_runner_files_become_host_rows(self):
        self.runner(1)
        (self.outputs / 'notes.txt').write_text('x')
        os.symlink(self.repo / 'source.py', self.outputs / 'run-9.txt')
        rows = WF.saved_run_rows(self.outputs)
        self.assertEqual([Path(row['path']).name for row in rows], ['run-1.txt'])
        self.assertEqual(WF.saved_run_rows(self.base / 'missing'), [])

    def test_fix_and_test_prompts_explain_the_saved_output(self):
        prompts = {}

        def executor(stage, repo, prompt, config):
            prompts[stage] = prompt
            return fixtures.WorkflowTests.executor(self, stage, repo, prompt, config)
        self.config = {**self.config, 'test_commands': ['python3 -m unittest']}
        self.calls = []
        WF.pipeline(self.repo, self.config, self.base / 'output', executor=executor, allow_fix=True, allow_execution=True)
        for stage in ('fix', 'test'):
            self.assertIn(T.SAVED_NOTE.strip(), prompts[stage])
            self.assertIn('Never search for saved output anywhere else', prompts[stage])
        for stage in ('analyze', 'plan', 'review', 'pr'):
            self.assertNotIn(T.SAVED_NOTE.strip(), prompts[stage])


    def test_antigravity_keeps_the_start_and_the_end_of_a_long_run(self):
        self.assertEqual(C.kept_output('ok 1\n'), 'ok 1\n')
        text = 'TAP version 13\n' + 'ok\n' * 100_000 + '# fail 2\n'
        kept = C.kept_output(text)
        self.assertTrue(kept.startswith('TAP version 13'))
        self.assertTrue(kept.endswith('# fail 2\n'))
        self.assertLess(len(kept), C.OUTPUT_LIMIT + 200)
        self.assertIn(str(len(text) - C.OUTPUT_LIMIT) + ' characters left out', kept)


if __name__ == '__main__':
    unittest.main()
