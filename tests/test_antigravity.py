"""Antigravity contract fixtures are synthetic, not successful model runs."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import antigravity_runtime as A
import build_antigravity as B
import run_workflow as W
import guided_workflow as G
from execution_runtime import ExecutionResult
import test_workflow as F


def events(path, result=None):
    return [{'event': 'init', 'init': {'agent': A.AGENT, 'tools': list(A.TOOLS)}},
            {'event': 'step_update', 'step_update': {'step_type': 'tool', 'state': 'DONE',
                'step_index': 1, 'tool_name': 'view_file', 'tool_info': {
                    'name': 'view_file', 'parameters': {'AbsolutePath': str(path)}, 'output': 'fixture'}}},
            {'event': 'result', 'result': {'status': 'SUCCESS', 'structured_output': result or {}}}]


def audited(rows):
    receipts = []
    for row in rows:
        step = row.get('step_update', {})
        if step.get('step_type') == 'tool' and step.get('state') == 'DONE':
            receipts.append({'step': step['step_index'], 'call': A.canonical_call(step['tool_name'], step['tool_info']['parameters']), 'decision': 'allow'})
    return [{'antigravity_raw': rows, 'guard_receipts': receipts}, *A.normalize(rows)]


class AntigravityTests(unittest.TestCase):
    setUp = F.WorkflowTests.setUp
    executor = F.WorkflowTests.executor

    def test_unknown_write_shell_message_and_delegation_tools_rejected(self):
        for name in ('run_command', 'write_to_file', 'send_message', 'invoke_subagent', 'future_tool'):
            rows = events(self.repo / 'source.py')
            rows[1]['step_update'].update(tool_name=name)
            rows[1]['step_update']['tool_info']['name'] = name
            with self.subTest(name=name), self.assertRaises(ValueError):
                A.normalize(rows)

    def test_missing_paths_errors_incomplete_and_unknown_events_fail_closed(self):
        variants = []
        rows = events('source.py'); rows[1]['step_update']['tool_info']['parameters'] = {}; variants.append(rows)
        rows = events('source.py'); rows[1]['step_update']['tool_info']['error'] = {'type': 'permission'}; variants.append(rows)
        rows = events('source.py'); rows[1]['step_update']['state'] = 'ACTIVE'; variants.append(rows)
        rows = events('source.py'); rows[1]['step_update']['subagent_info'] = {'subagents': [{}]}; variants.append(rows)
        rows = events('source.py'); rows[-1]['result']['status'] = 'ERROR'; variants.append(rows)
        rows = events('source.py'); rows.insert(1, {'event': 'future'}); variants.append(rows)
        variants += [events('source.py')[1:], events('source.py')[:-1]]
        for rows in variants:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                A.normalize(rows)

    def test_active_and_done_are_one_call_but_changed_parameters_rejected(self):
        rows = events(self.repo / 'source.py')
        active = copy.deepcopy(rows[1]); active['step_update']['state'] = 'ACTIVE'
        rows.insert(1, active)
        self.assertEqual(len(A.normalize(rows)), 1)
        rows[2]['step_update']['tool_info']['parameters']['AbsolutePath'] = '/elsewhere'
        with self.assertRaisesRegex(ValueError, 'changed'):
            A.normalize(rows)

    def test_native_reads_remain_subject_to_shared_scope_and_secret_audit(self):
        for path in ('/outside/private.txt', str(self.repo / '.env'), str(self.repo / '.git/config')):
            rows = events(path)
            with self.subTest(path=path), self.assertRaises(ValueError):
                W.audit_calls(self.repo, A.normalize(rows), 'analyze', self.config)
        rows = events(self.repo / 'source.py')
        W.audit_calls(self.repo, A.normalize(rows), 'analyze', self.config)

    def test_normalized_trace_cannot_hide_raw_call(self):
        rows = events(self.repo / 'source.py')
        trace = audited(rows)
        A.check_normalized_trace(trace)
        with self.assertRaises(ValueError):
            A.check_normalized_trace(trace[:1])

    def test_guard_rejects_mutations_secrets_escape_and_symlinks_before_execution(self):
        skills = ROOT / 'skills'
        for name, params in [('run_command', {'CommandLine': 'echo unsafe'}),
                             ('read_file', {'Path': '/outside/private.txt'}),
                             ('read_file', {'Path': str(self.repo / '.env')})]:
            with self.subTest(name=name, params=params), self.assertRaises(ValueError):
                A.guard_call(name, params, self.repo, skills)
        link = self.repo / 'link'; link.symlink_to(self.repo / 'source.py')
        with self.assertRaises(ValueError):
            A.guard_call('read_file', {'Path': str(link)}, self.repo, skills)
        A.guard_call('read_file', {'Path': str(self.repo / 'source.py')}, self.repo, skills)
        A.guard_call('view_file', {'AbsolutePath': str(skills / 'bug-resolution/SKILL.md')}, self.repo, skills)

    def test_every_tool_requires_one_matching_pre_execution_receipt(self):
        rows = events(self.repo / 'source.py')
        trace = audited(rows)
        for receipts in ([], trace[0]['guard_receipts'] * 2,
                         [{**trace[0]['guard_receipts'][0], 'decision': 'deny'}],
                         [{**trace[0]['guard_receipts'][0], 'call': {'tool': 'Read', 'field': 'file_path', 'path': '/other'}}]):
            changed = copy.deepcopy(trace); changed[0]['guard_receipts'] = receipts
            with self.subTest(receipts=receipts), self.assertRaises(ValueError):
                A.check_normalized_trace(changed)

    def test_cli_catalog_is_not_mistaken_for_effective_tool_allowlist(self):
        rows = events(self.repo / 'source.py')
        rows[0]['init']['tools'].append('run_command')
        A.check_normalized_trace(audited(rows))
        rows[1]['step_update']['tool_name'] = 'run_command'
        rows[1]['step_update']['tool_info']['name'] = 'run_command'
        with self.assertRaises(ValueError):
            A.normalize(rows)

    def test_guard_script_denies_unmarked_workers_and_records_worker_decisions(self):
        import subprocess
        bundle = self.base / 'bundle'; B.build(bundle)
        helper = bundle / 'scripts/antigravity_guard.py'
        env = dict(os.environ); env.pop('DOFORME_AGY_GUARD', None)
        plain = subprocess.run([sys.executable, '-B', str(helper)], input='', text=True,
                               capture_output=True, env=env, check=True)
        self.assertEqual(json.loads(plain.stdout)['decision'], 'allow')
        ordinary = {'stepIdx': 1, 'agent': 'default', 'toolCall': {'name': 'run_command', 'args': {}}}
        for event, expected in [(ordinary, 'allow'), ({**ordinary, 'agent': 'doforme-fixer'}, 'deny'),
                                ({**ordinary, 'agent': None, 'conversation': {'agentName': 'doforme-reader'}}, 'deny'),
                                ({**ordinary, 'agent': {'name': 'Doforme-Tester'}}, 'deny')]:
            unmarked = subprocess.run([sys.executable, '-B', str(helper)], input=json.dumps(event), text=True,
                                      capture_output=True, env=env, check=True)
            self.assertEqual(json.loads(unmarked.stdout)['decision'], expected, event)
        receipts = self.base / 'receipts'; receipts.mkdir()
        env['DOFORME_AGY_GUARD'] = json.dumps({'repo': str(self.repo), 'skills': str(ROOT / 'skills'), 'receipts': str(receipts),
                                             'config': {'max_turns': 10}})
        for name, args, expected in [('read_file', {'Path': str(self.repo / 'source.py')}, 'allow'),
                                      ('run_command', {'CommandLine': 'echo unsafe'}, 'deny'),
                                      ('read_file', {'Path': str(self.repo / 'source.py')}, 'deny')]:
            result = subprocess.run([sys.executable, '-B', str(helper)], input=json.dumps({
                'stepIdx': 1, 'toolCall': {'name': name, 'args': args}}), text=True, capture_output=True, env=env, check=True)
            self.assertEqual(json.loads(result.stdout)['decision'], expected)
        self.assertEqual(len(list(receipts.glob('*.json'))), 3)

    def test_executor_uses_native_schema_denies_and_no_other_provider_auth(self):
        expected, _ = self.executor('analyze', self.repo, '', self.config)
        rows = events(self.repo / 'source.py', expected)
        stdout = '\n'.join(json.dumps(row) for row in rows)
        execution = ExecutionResult(0, stdout, '', len(stdout))
        def observed_process(*args, **kwargs):
            policy = json.loads(kwargs['env']['DOFORME_AGY_GUARD'])
            Path(policy['receipts'], 'guard-observed.json').write_text(json.dumps(audited(rows)[0]['guard_receipts'][0]))
            return execution
        with patch.object(A, 'run_process', side_effect=observed_process) as process, patch.dict(
                os.environ, {'ANTHROPIC_API_KEY': 'sentinel'}):
            actual, trace = A.AntigravityExecutor()('analyze', self.repo, 'fixture',
                {**self.config, 'timeout_seconds': 30, 'max_turns': 10})
        self.assertEqual(actual, expected)
        A.check_normalized_trace(trace)
        argv = process.call_args.args[0]
        self.assertEqual(argv[0], 'agy')
        self.assertNotIn('--json-schema', argv)
        self.assertNotIn('--dangerously-skip-permissions', argv)
        self.assertNotIn('ANTHROPIC_API_KEY', process.call_args.kwargs['env'])
        settings = json.loads(argv[argv.index('--settings') + 1])
        self.assertIn('write_file(*)', settings['permissions']['deny'])
        self.assertIn('command(*)', settings['permissions']['deny'])
        self.assertEqual(process.call_args.kwargs['timeout_seconds'], 30)
        self.assertEqual(argv[-1], '-p=')
        self.assertNotIn('-p', argv)
        self.assertEqual(argv[argv.index('--input-format') + 1], 'stream-json')
        message = json.loads(process.call_args.kwargs['input_text'])
        self.assertEqual(set(message), {'event', 'message'})
        self.assertEqual((message['event'], message['message']['role']), ('user', 'user'))
        self.assertTrue(message['message']['content'].startswith('You are the doforme analyze worker.'))
        self.assertTrue(message['message']['content'].endswith('fixture'))
        self.assertFalse(any('fixture' in value or 'doforme analyze worker' in value for value in argv))

    def test_a_long_prompt_goes_on_standard_input_not_in_an_argument(self):
        expected, _ = self.executor('plan', self.repo, '', self.config)
        rows = events(self.repo / 'source.py', expected)
        rows[0]['init']['agent'] = A.STAGE_AGENTS['plan']
        stdout = '\n'.join(json.dumps(row) for row in rows)
        def observed_process(*args, **kwargs):
            policy = json.loads(kwargs['env']['DOFORME_AGY_GUARD'])
            Path(policy['receipts'], 'guard-observed.json').write_text(json.dumps(audited(rows)[0]['guard_receipts'][0]))
            return ExecutionResult(0, stdout, '', len(stdout))
        report = 'Analyze report line with \u00e9 and "quotes"\n' * 6000
        with patch.object(A, 'run_process', side_effect=observed_process) as process:
            A.AntigravityExecutor()('plan', self.repo, report, {**self.config, 'timeout_seconds': 30, 'max_turns': 10})
        argv = process.call_args.args[0]
        self.assertGreater(len(report.encode()), 200_000)
        self.assertLess(max(len(value.encode()) for value in argv), 128 * 1024)
        self.assertTrue(json.loads(process.call_args.kwargs['input_text'])['message']['content'].endswith(report))
        with self.assertRaisesRegex(ValueError, 'Empty Antigravity prompt'):
            A.stream_input('  ')

    def test_missing_structured_output_and_non_json_output_fail(self):
        for stdout in ('not json', '\n'.join(json.dumps(row) for row in events('source.py')[:-1] + [
                {'event': 'result', 'result': {'status': 'SUCCESS', 'response': 'tests passed'}}])):
            with patch.object(A, 'run_process', return_value=ExecutionResult(0, stdout, '', len(stdout))), self.assertRaises(ValueError):
                A.AntigravityExecutor()('analyze', self.repo, '', {'timeout_seconds': 30, 'max_turns': 10})

    def test_version_gate_rejects_unreviewed_major_minor_and_old_versions(self):
        for version in ('1.5.13', '1.4.99', '1.7.0', '1.60.0', '1.6', '1.6.3-beta', '2.0.0', 'not a version'):
            with self.subTest(version=version), patch.object(A, 'run_process', return_value=ExecutionResult(0, version, '', 10)), \
                    self.assertRaisesRegex(ValueError, '>=1.5.14 and <1.7.0'):
                A.runtime_identity()
        for version in ('1.5.14', '1.5.20', '1.6.0', '1.6.3', '1.6.12'):
            with self.subTest(version=version), patch.object(A, 'run_process', return_value=ExecutionResult(0, version + '\n', '', 7)), \
                    patch.object(A, 'installation_identity', return_value='fixture'):
                self.assertEqual(A.runtime_identity()['cli_version'], version)

    def test_a_cli_1_6_stream_without_tool_calls_is_read_and_unknown_steps_still_stop(self):
        # Shape seen from CLI 1.6.3: extra conversation, text, timing and usage fields.
        rows = [{'event': 'init', 'conversation_id': 'c', 'init': {
                    'cwd': '/repo', 'agent': A.AGENT, 'tools': list(A.TOOLS), 'permission_mode': 'request-review'}},
                {'event': 'step_update', 'step_update': {'conversation_id': 'c', 'step_index': 0, 'state': 'DONE',
                                                         'step_type': 'user_input'}},
                {'event': 'step_update', 'step_update': {'conversation_id': 'c', 'step_index': 1, 'state': 'DONE',
                                                         'step_type': 'agent_response', 'text_delta': 'status: blocked',
                                                         'duration_seconds': 2.6, 'usage': {'input_tokens': 1}}},
                {'event': 'result', 'result': {'conversation_id': 'c', 'status': 'SUCCESS', 'response': 'status: blocked',
                                               'num_turns': 1, 'usage': {'input_tokens': 1}}}]
        self.assertEqual(A.normalize(rows), [])
        for step in ({'step_type': 'tool_call', 'state': 'DONE'},
                     {'step_type': 'tool', 'state': 'DONE', 'step_index': 2, 'tool_name': 'view_file',
                      'tool_info': {'tool': 'view_file', 'args': {}}}):
            with self.subTest(step=step), self.assertRaises(ValueError):
                A.normalize([*rows[:-1], {'event': 'step_update', 'step_update': step}, rows[-1]])

    def test_full_runtime_still_requires_the_shared_execution_grant(self):
        def native(stage, repo, prompt, config):
            result, _ = self.executor(stage, repo, prompt, config)
            return result, audited(events(repo / 'source.py', result))
        with patch.object(A, 'runtime_identity', return_value={'name': 'antigravity', 'adapter_version': 2}):
            state = W.pipeline(self.repo, self.config, self.base / 'out', runtime='antigravity', executor=native)
        self.assertEqual((state['status'], state['stopped_stage']), ('blocked', 'fix'))
        self.assertEqual(self.calls, ['analyze', 'plan'])

    def test_runtime_binding_and_persisted_raw_audit(self):
        def native(stage, repo, prompt, config):
            result, _ = self.executor(stage, repo, prompt, config)
            rows = events(repo / 'source.py', result)
            return result, audited(rows)
        identity = {'name': 'antigravity', 'adapter_version': 1, 'cli_version': '1.5.14'}
        out = self.base / 'out'
        with patch.object(A, 'runtime_identity', return_value=identity):
            state = W.pipeline(self.repo, self.config, out, executor=native, runtime='antigravity', stop_after='plan')
            self.assertEqual(state['status'], 'paused')
            self.assertEqual(list(state['results']), ['analyze', 'plan'])
            self.assertEqual(W.compact(state)['supported_stages'], list(W.ORDER))
            self.assertTrue(W.status_checkpoint(self.repo, out)['fresh'])
            with self.assertRaisesRegex(ValueError, 'Runtime'):
                W.pipeline(self.repo, self.config, out, executor=self.executor, resume=True)
            with patch.object(A, 'runtime_identity', return_value={**identity, 'cli_version': '1.5.15'}), self.assertRaisesRegex(ValueError, 'Runtime'):
                W.pipeline(self.repo, self.config, out, executor=native, resume=True, runtime='antigravity', stop_after='plan')
        record = state['runtime_traces']['analyze']
        (out / 'history' / record['filename']).write_text('[]')
        with self.assertRaises(ValueError):
            W.status_checkpoint(self.repo, out)

    def test_plain_response_must_be_one_unambiguous_json_object(self):
        result, _ = self.executor('analyze', self.repo, '', self.config)
        rows = events(self.repo / 'source.py')
        rows[-1]['result'] = {'status': 'SUCCESS', 'response': json.dumps(result)}
        A.check_normalized_trace(audited(rows))
        W.parse_result_text(rows[-1]['result']['response'])
        with self.assertRaises(ValueError):
            W.parse_result_text(json.dumps(result) + '\n' + json.dumps(result))

    def test_installed_guard_must_match_reviewed_bytes_before_model_calls(self):
        install = self.base / 'install'; install.mkdir()
        source = self.base / 'expected.py'; source.write_text('reviewed')
        with self.assertRaises(ValueError):
            A.installation_identity(install, {'guard.py': source})
        (install / 'guard.py').write_text('reviewed')
        identity = A.installation_identity(install, {'guard.py': source})
        self.assertEqual(len(identity), 64)
        (install / 'guard.py').write_text('changed')
        with self.assertRaises(ValueError):
            A.installation_identity(install, {'guard.py': source})

    def test_guided_missing_prerequisites_never_create_mutation_grants(self):
        (self.repo / 'docs/bugs').mkdir(parents=True)
        (self.repo / 'docs/bugs/BUG-1-fixture.md').write_text('Synthetic issue')
        for stage in ('fix', 'test', 'review', 'pr', 'endtoend'):
            result = G.run(self.repo, 'BUG-1', stage, root=self.base / 'state', runtime='antigravity')
            self.assertEqual(result['status'], 'needs_step')
        self.assertFalse((self.base / 'state').exists())

    def test_package_hides_claude_components_and_preserves_engine(self):
        output = self.base / 'bundle'
        B.build(output)
        self.assertEqual(len(list((output / 'skills').glob('*/SKILL.md'))), 13)
        manifest = json.loads((output / 'plugin.json').read_text())
        from check_plugin import frontmatter
        names = {frontmatter(p)['name'] for p in (output / 'skills').glob('*/SKILL.md')}
        self.assertEqual({manifest['name'] + ':' + name for name in names},
                         {'doforme:' + name for name in ('doforme', 'init', 'doctor', 'status', 'analyze', 'plan', 'fix', 'test', 'review', 'pr', 'endtoend',
                                                  'version', 'update')})
        self.assertEqual({p.stem for p in (output / 'agents').glob('*.md')}, set(A.STAGE_AGENTS.values()))
        self.assertFalse((output / 'commands').exists())
        build = json.loads((output / 'build-info.json').read_text())
        self.assertEqual(build['version'], manifest['version'])
        self.assertRegex(build['source_commit'], '^[0-9a-f]{40}$')
        self.assertIsInstance(build['source_clean'], bool)
        self.assertEqual((output / 'engine/scripts/run_workflow.py').read_bytes(), (ROOT / 'scripts/run_workflow.py').read_bytes())
        original_policy = W.policy_digest()
        with patch.object(W, 'PLUGIN', output / 'engine'):
            self.assertEqual(W.policy_digest(), original_policy)
        self.assertNotIn('CLAUDE_PLUGIN_ROOT', ''.join(p.read_text() for p in (output / 'skills').rglob('*.md')))
        with self.assertRaises(ValueError):
            B.build(output)

    def test_package_refuses_source_tree_and_symlink_outputs(self):
        with self.assertRaises(ValueError):
            B.build(ROOT / 'must-not-create')
        link = self.base / 'link'; link.symlink_to(self.base / 'missing')
        with self.assertRaises(ValueError):
            B.build(link)

    def test_explicit_stop_is_a_successful_cli_exit(self):
        with patch.object(sys, 'argv', ['run_workflow.py', '--repo', str(self.repo), '--input', 'fixture.json',
                '--output', str(self.base / 'out'), '--runtime', 'antigravity', '--stop-after', 'plan']), \
                patch('repo_profile.load', return_value=self.config), \
                patch.object(W, 'pipeline', return_value={'status': 'paused'}), \
                patch.object(W, 'compact', return_value={'status': 'paused'}), \
                patch.object(W.signal, 'signal'):
            self.assertEqual(W.main(), 0)

    def test_build_excludes_untracked_files_and_rejects_tracked_secret_paths(self):
        import shutil
        import subprocess
        source = self.base / 'source-plugin'
        shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns('.git', '__pycache__'))
        subprocess.run(['git', 'init', '-q'], cwd=source, check=True)
        subprocess.run(['git', 'add', '.'], cwd=source, check=True)
        (source / 'scripts/untracked-private.json').write_text('{"synthetic":"not a credential"}')
        with patch.object(B, 'ROOT', source):
            bundle = self.base / 'tracked-bundle'; B.build(bundle)
            self.assertFalse((bundle / 'engine/scripts/untracked-private.json').exists())
            (source / 'scripts/.env').write_text('SYNTHETIC_TEST_ONLY=not-a-secret\n')
            subprocess.run(['git', 'add', '-f', 'scripts/.env'], cwd=source, check=True)
            with self.assertRaisesRegex(ValueError, 'Protected'):
                B.build(self.base / 'secret-bundle')


if __name__ == '__main__':
    unittest.main()
