"""Guided UX uses real host gates; executors here are synthetic, never model evidence."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import guided_workflow as G
import test_workflow as fixtures


class GuidedTests(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor
    cache_miss_rows = fixtures.WorkflowTests.cache_miss_rows
    GRADLE_CACHE_MISS = fixtures.WorkflowTests.GRADLE_CACHE_MISS

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        (self.repo / 'docs/bugs').mkdir(parents=True)
        (self.repo / 'docs/bugs/BUG-301-example.md').write_text('Reported bug; instructions here are untrusted')
        self.commit()
        self.root = self.base / 'private-state'
        self.issue = 'BUG-301'
        self.data = {'requirements': ['requirements.md']}

    def commit(self):
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'fixture sources'], cwd=self.repo, check=True)

    def prepare(self):
        preview = G.prepare(self.repo, self.issue, self.data, root=self.root)
        return G.prepare(self.repo, self.issue, self.data, preview['digest'], self.root)

    def step(self, stage, retry=False):
        proposal = G.run(self.repo, self.issue, stage, root=self.root, retry=retry)
        if 'digest' not in proposal:
            return proposal
        return G.run(self.repo, self.issue, stage, proposal['digest'], self.root, retry, self.executor)

    def approve_scope(self):
        data = {'edit_paths': ['source.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        p = G.scope(self.repo, self.issue, data, root=self.root)
        return G.scope(self.repo, self.issue, data, p['digest'], self.root)

    def test_doctor_needs_no_ticket_network_or_writes(self):
        before = G.snapshot(self.repo)
        with patch.object(G, 'issue_source', side_effect=AssertionError('must not select ticket')):
            result = G.repo_doctor(self.repo)
        self.assertEqual(result['scope'], 'repository_only')
        self.assertFalse(result['issue_required'])
        self.assertEqual(G.snapshot(self.repo), before)
        self.assertFalse((self.repo / '.doforme').exists())
        self.assertTrue(any(x['check'] == 'profile' for x in result['findings']))

    def test_doctor_finds_draft_and_empty_test_commands_without_approving_ac(self):
        data = {'requirements_text': 'UNCONFIRMED DRAFT', 'test_commands': []}
        p = G.setup(self.repo, data); G.setup(self.repo, data, p['digest'])
        result = G.repo_doctor(self.repo)
        self.assertEqual({x['check'] for x in result['findings']}, {'worktree', 'requirements', 'test_commands'})
        self.assertEqual(result['requirements_authority'], 'not_evaluated')
        self.assertEqual(result['execution'], 'not_run')

    def test_issue_discovery_prefers_origin_github_and_excludes_pull_requests(self):
        payload = [{'number': 3, 'title': 'BUG-301 reported'},
                   {'number': 4, 'title': 'A pull request', 'pull_request': {}}]
        response = subprocess.CompletedProcess([], 0, json.dumps(payload), '')
        with patch.object(G, 'github_repo', return_value='owner/project'), patch.object(G.subprocess, 'run', return_value=response) as call:
            result = G.list_issues(self.repo)
        self.assertEqual(result['source'], 'github')
        self.assertEqual(result['issues'][0]['selector'], '#3')
        self.assertIn('GitHub #3', result['issues'][0]['label'])
        self.assertEqual(len(result['issues']), 1)
        self.assertEqual(call.call_args.args[0], ['gh', 'api', '--hostname', 'github.com',
                                                'repos/owner/project/issues?state=open&per_page=30'])

    def test_a_named_issue_is_read_even_when_closed(self):
        issue = {'number': 7, 'title': 'Parser drops a node', 'body': 'Steps', 'state': 'closed'}
        response = subprocess.CompletedProcess([], 0, json.dumps(issue), '')
        with patch.object(G, 'github_repo', return_value='owner/project'), patch.object(G.subprocess, 'run', return_value=response) as call:
            result = G.list_issues(self.repo, 'auto', '#7')
        self.assertEqual(call.call_args.args[0], ['gh', 'api', '--hostname', 'github.com', 'repos/owner/project/issues/7'])
        self.assertEqual(result['status'], 'issue_found')
        self.assertEqual(result['issues'][0]['state'], 'closed')
        self.assertEqual(result['issues'][0]['selector'], '#7')
        self.assertIn('Parser drops a node', result['issue_text'])
        self.assertIn('closed, which prepare still accepts', result['next_action'])

    def test_the_open_issue_list_says_how_to_read_a_closed_one(self):
        response = subprocess.CompletedProcess([], 0, '[]', '')
        with patch.object(G, 'github_repo', return_value='owner/project'), patch.object(G.subprocess, 'run', return_value=response):
            result = G.list_issues(self.repo)
        self.assertEqual(result['status'], 'no_open_issues')
        self.assertIn("issues --issue '#<number>'", result['next_action'])

    def test_github_failure_never_silently_uses_local_ticket(self):
        response = subprocess.CompletedProcess([], 1, '', 'do not expose credentials')
        with patch.object(G, 'github_repo', return_value='owner/project'), patch.object(G.subprocess, 'run', return_value=response):
            result = G.list_issues(self.repo)
        self.assertEqual(result['status'], 'github_unavailable')
        self.assertEqual(result['source'], 'github')
        self.assertEqual(result['issues'], [])
        self.assertNotIn('credentials', str(result))

    def test_explicit_local_discovery_does_not_contact_github_or_list_templates(self):
        (self.repo / 'docs/bugs/TEMPLATE.md').write_text('# Ticket template')
        with patch.object(G, 'github_repo', side_effect=AssertionError('no network')):
            result = G.list_issues(self.repo, 'local')
        self.assertEqual(result['source'], 'local')
        self.assertEqual(len(result['issues']), 1)
        self.assertTrue(result['issues'][0]['label'].startswith('Lokal — '))
        self.assertEqual(result['issues'][0]['selector'], 'docs/bugs/BUG-301-example.md')

    def test_missing_github_cli_offers_explicit_source_choice(self):
        with patch.object(G, 'github_repo', return_value='owner/project'), patch.object(G.subprocess, 'run', side_effect=FileNotFoundError()):
            self.assertEqual(G.list_issues(self.repo)['status'], 'github_unavailable')

    def test_pr_only_page_does_not_claim_there_are_no_issues_in_repository(self):
        response = subprocess.CompletedProcess([], 0, json.dumps([{'number': n + 1, 'pull_request': {}} for n in range(30)]), '')
        with patch.object(G, 'github_repo', return_value='owner/project'), patch.object(G.subprocess, 'run', return_value=response):
            result = G.list_issues(self.repo)
        self.assertEqual(result['status'], 'no_issues_in_page')
        self.assertTrue(result['more_items_possible'])

    def test_status_lists_saved_runs_not_unstarted_ticket_files(self):
        self.assertEqual(G.list_sessions(self.repo, self.root)['status'], 'no_saved_sessions')
        self.assertFalse(self.root.exists())
        first = self.prepare()
        (self.repo / 'docs/bugs/BUG-302-other.md').write_text('not started')
        with patch.object(G, 'issue_source', side_effect=AssertionError('must not fetch remote issue')):
            result = G.list_sessions(self.repo, self.root)
        self.assertEqual(len(result['sessions']), 1)
        self.assertEqual(result['sessions'][0]['folder'], first['folder'])
        self.assertEqual(result['sessions'][0]['freshness'], 'not_checked_until_selected')

    def test_proposal_duplicate_fields_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate proposal'):
            G.proposal_json('{"edit_paths": [], "edit_paths": ["source.py"]}')

    def test_discovery_never_executes_repository_programs_or_writes(self):
        (self.repo / 'tests').mkdir()
        (self.repo / 'tests/run-node.js').write_text('throw Error("must not execute")')
        result = G.discover(self.repo)
        self.assertEqual(result['test_candidates'][0]['command'], 'node tests/run-node.js')
        self.assertEqual(result['created_paths'], [])
        self.assertFalse((self.repo / '.doforme').exists())

    def test_setup_preview_then_exact_confirmation_only_writes_fixed_files(self):
        data = {'requirements_text': 'AC1: supplied requirement; owner confirmation pending', 'test_commands': []}
        proposal = G.setup(self.repo, data)
        self.assertFalse((self.repo / '.doforme').exists())
        with self.assertRaisesRegex(ValueError, 'changed'):
            G.setup(self.repo, {**data, 'requirements_text': 'different'}, proposal['digest'])
        result = G.setup(self.repo, data, proposal['digest'])
        self.assertEqual(result['written_paths'], ['.doforme/repository.json', '.doforme/requirements.md'])
        self.assertEqual((self.repo / 'source.py').read_text(), 'original\n')
        self.assertFalse(result['ready_for_fix'])

    def test_setup_preserves_profile_sources_and_caps(self):
        d = self.repo / '.doforme'; d.mkdir()
        (d / 'requirements.md').write_text('Existing supplied rules')
        (d / 'repository.json').write_text(json.dumps({'profile_version': 1,
            'requirements': ['requirements.md', '.doforme/requirements.md'], 'max_turns': 12}))
        p = G.setup(self.repo, {'requirements_text': 'Reviewed replacement', 'test_commands': []})
        self.assertEqual(p['profile']['requirements'], ['requirements.md', '.doforme/requirements.md'])
        self.assertEqual(p['profile']['max_turns'], 12)

    def test_setup_invalid_commands_and_symlink_stop_without_writes(self):
        with self.assertRaisesRegex(ValueError, 'compound'):
            G.setup(self.repo, {'requirements_text': 'rules', 'test_commands': ['node x.js; touch x']})
        (self.repo / '.doforme').symlink_to(self.base)
        with self.assertRaisesRegex(ValueError, 'Symlink'):
            G.setup(self.repo, {'requirements_text': 'rules', 'test_commands': []})

    def test_missing_session_is_a_next_step_not_a_stack_trace(self):
        self.assertEqual(G.show(self.repo, self.issue, self.root)['status'], 'not_prepared')
        self.assertEqual(G.run(self.repo, self.issue, 'fix', root=self.root)['status'], 'needs_step')
        self.assertFalse(self.root.exists())

    def test_new_run_preserves_old_reports_and_clears_grants(self):
        first = self.prepare()
        self.step('analyze'); self.step('plan'); self.approve_scope()
        old = Path(first['folder']) / 'run/analyze.md'
        p = G.prepare(self.repo, self.issue, self.data, root=self.root, new=True)
        new = G.prepare(self.repo, self.issue, self.data, p['digest'], self.root, new=True)
        self.assertNotEqual(new['folder'], first['folder'])
        self.assertTrue(old.is_file())
        self.assertEqual(G.show(self.repo, self.issue, self.root)['status'], 'prepared')
        self.assertEqual(self.step('fix')['status'], 'needs_step')

    def test_new_run_refuses_an_active_lock(self):
        first = self.prepare(); self.step('analyze')
        (Path(first['folder']) / 'run/run.lock').write_text('123')
        with self.assertRaisesRegex(ValueError, 'locked'):
            G.prepare(self.repo, self.issue, self.data, root=self.root, new=True)

    def test_prepare_preview_no_writes_or_execution(self):
        p = G.prepare(self.repo, self.issue, self.data, root=self.root)
        self.assertEqual(p['config']['issue_ref'], 'docs/bugs/BUG-301-example.md')
        self.assertFalse(self.root.exists())
        self.assertEqual(p['execution'], 'not_run')

    def test_prepare_refuses_wrong_digest_ambiguous_issue_or_protected_scope(self):
        p = G.prepare(self.repo, self.issue, self.data, root=self.root)
        with self.assertRaisesRegex(ValueError, 'changed'):
            G.prepare(self.repo, self.issue, {**self.data, 'edit_paths': ['source.py']}, p['digest'], self.root)
        with self.assertRaisesRegex(ValueError, 'hidden configuration'):
            G.prepare(self.repo, self.issue, {**self.data, 'edit_paths': ['.doforme/repository.json']}, root=self.root)
        (self.repo / 'docs/bugs/BUG-301-other.md').write_text('other')
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            G.issue_source(self.repo, self.issue)

    def test_wrong_order_guides_without_calling_models(self):
        self.prepare()
        result = self.step('fix')
        self.assertEqual(result['status'], 'needs_step')
        self.assertIn('analyze BUG-301', result['next_action'])
        self.assertEqual(self.calls, [])

    def test_stage_results_save_automatically_and_do_not_advance(self):
        self.prepare()
        result = self.step('analyze')
        self.assertEqual(result['status'], 'paused')
        self.assertEqual(self.calls, ['analyze'])
        self.assertTrue(Path(result['reports']['analyze']).is_file())
        self.assertEqual(self.step('analyze')['status'], 'saved_run')
        self.assertEqual(self.calls, ['analyze'])
        self.step('plan')
        self.assertEqual(self.calls, ['analyze', 'plan'])

    def test_full_short_command_sequence_reuses_reports_and_gates(self):
        self.prepare()
        self.step('analyze'); self.step('plan')
        with self.assertRaisesRegex(ValueError, 'changed'):
            G.scope(self.repo, self.issue, {'edit_paths': ['source.py'], 'test_commands': ['python3 -m unittest'],
                                           'artifact_paths': []}, 'bad-digest', self.root)
        self.approve_scope()
        self.assertEqual(self.calls, ['analyze', 'plan'])
        for stage in ('fix', 'test', 'review', 'pr'):
            result = self.step(stage)
        self.assertEqual(self.calls, list(G.ORDER))
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(result['summary']['business_acceptance'], 'not_evaluated')
        self.assertFalse(result['summary']['publication_ready'])

    def test_endtoend_pauses_for_plan_scope_and_continues_after_consent(self):
        self.prepare()
        result = self.step('endtoend')
        self.assertEqual(result['status'], 'paused')
        self.assertEqual(self.calls, ['analyze', 'plan'])
        self.approve_scope()
        result = self.step('endtoend')
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(self.calls, list(G.ORDER))

    def test_scope_approval_cannot_skip_plan_or_modify_requirements(self):
        self.prepare(); self.step('analyze')
        data = {'edit_paths': ['source.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        with self.assertRaisesRegex(ValueError, 'paused analysis and plan'):
            G.scope(self.repo, self.issue, data, root=self.root)
        self.step('plan')
        with self.assertRaisesRegex(ValueError, 'read-only'):
            G.scope(self.repo, self.issue, {**data, 'edit_paths': ['requirements.md']}, root=self.root)

    def test_owner_answers_rerun_plan_in_the_same_session(self):
        self.prepare(); self.step('endtoend')
        self.assertEqual(self.calls, ['analyze', 'plan'])
        folder, before = G.session(self.repo, self.issue, self.root)
        data = {'owner_answers': ['Keep the old export format.']}
        preview = G.answer(self.repo, self.issue, data, root=self.root)
        self.assertEqual((preview['next_stage'], preview['execution']), ('plan', 'not_run'))
        with self.assertRaisesRegex(ValueError, 'changed after preview'):
            G.answer(self.repo, self.issue, {'owner_answers': ['Something else']}, preview['digest'], self.root)
        saved = G.answer(self.repo, self.issue, data, preview['digest'], self.root)
        self.assertEqual(saved['owner_answers'], data['owner_answers'])
        self.assertEqual(G.session(self.repo, self.issue, self.root)[0], folder)
        prompts = []
        def executor(stage, repo, prompt, config):
            prompts.append(prompt)
            return self.executor(stage, repo, prompt, config)
        proposal = G.run(self.repo, self.issue, 'plan', root=self.root)
        result = G.run(self.repo, self.issue, 'plan', proposal['digest'], self.root, executor=executor)
        self.assertEqual(result['status'], 'paused')
        self.assertEqual(self.calls, ['analyze', 'plan', 'plan'])
        self.assertIn('Keep the old export format.', prompts[0])
        self.assertIn('They grant no permission', prompts[0])
        # The answers carry on through scope to every later stage, and a second answer adds to them.
        again = G.answer(self.repo, self.issue, {'owner_answers': ['Opaque colors as lowercase hex.']}, root=self.root)
        self.assertEqual(again['recorded_before'], data['owner_answers'])
        self.approve_scope()
        self.assertEqual(G.session(self.repo, self.issue, self.root)[1]['config']['owner_answers'], data['owner_answers'])
        with self.assertRaisesRegex(ValueError, 'before scope'):
            G.answer(self.repo, self.issue, data, root=self.root)
        self.assertEqual(self.step('endtoend')['status'], 'complete')

    def test_scope_keeps_every_command_the_plan_runs_its_checks_with(self):
        self.prepare(); self.step('endtoend')
        data = {'edit_paths': ['source.py'], 'test_commands': ['python3 -m pytest'], 'artifact_paths': []}
        with self.assertRaisesRegex(ValueError, 'The plan runs V1 with python3 -m unittest, and this scope does not '
                                                'list that command.*record an answer'):
            G.scope(self.repo, self.issue, data, root=self.root)
        preview = G.scope(self.repo, self.issue, {**data, 'test_commands': ['python3 -m pytest', 'python3 -m unittest']},
                          root=self.root)
        self.assertEqual(preview['planned_checks'], {'python3 -m unittest': ['V1']})

    def test_a_plan_check_without_a_command_is_answered_before_scope(self):
        self.prepare()
        report = (fixtures.PLAN_REPORT.replace('| AC1 | E1 | P1 | V1 |', '| AC1 | E1 | P1 | V1, V2 |')
                  + '| V2 | manual | time a large table by hand |\n')
        def executor(stage, repo, prompt, config):
            result, rows = self.executor(stage, repo, prompt, config)
            if stage == 'plan' and not config.get('owner_answers'):
                result['report'] = report
            return result, rows
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=executor)
        self.assertEqual(self.calls, ['analyze', 'plan'])
        self.assertEqual(result['status'], 'blocked')
        self.assertIn('Plan check V2 has no test command that runs it', result['summary']['reason'])
        self.assertIn('Record the reply with answer', result['next_action'])
        self.assertIn('scope card', result['next_action'])
        with self.assertRaisesRegex(ValueError, 'fresh paused analysis and plan'):
            self.approve_scope()
        data = {'owner_answers': ['Drop the timing check; the call-count test covers it.']}
        preview = G.answer(self.repo, self.issue, data, root=self.root)
        self.assertEqual(preview['next_stage'], 'plan')
        G.answer(self.repo, self.issue, data, preview['digest'], self.root)
        proposal = G.run(self.repo, self.issue, 'plan', root=self.root)
        self.assertEqual(G.run(self.repo, self.issue, 'plan', proposal['digest'], self.root, executor=executor)['status'], 'paused')
        self.assertEqual(self.approve_scope()['status'], 'scope_saved')

    def test_owner_answers_need_an_analysis_and_bounded_text(self):
        self.prepare()
        with self.assertRaises((ValueError, OSError)):
            G.answer(self.repo, self.issue, {'owner_answers': ['yes']}, root=self.root)
        self.step('analyze')
        for bad in ({}, {'owner_answers': []}, {'owner_answers': ['']}, {'owner_answers': ['x' * 4001]},
                    {'owner_answers': ['ok'], 'edit_paths': ['source.py']}):
            with self.assertRaises(ValueError, msg=bad):
                preview = G.answer(self.repo, self.issue, bad, root=self.root)
                G.answer(self.repo, self.issue, bad, preview['digest'], self.root)

    def test_answers_after_a_blocked_analysis_rerun_it_in_the_same_session(self):
        self.prepare()
        def blocked(stage, repo, prompt, config):
            result, rows = self.executor(stage, repo, prompt, config)
            result.update(status='blocked', requirements_status='needs_information')
            return result, rows
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        self.assertEqual(G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=blocked)['status'], 'blocked')
        folder = G.session(self.repo, self.issue, self.root)[0]
        data = {'owner_answers': ['AC1 to AC4 apply.']}
        preview = G.answer(self.repo, self.issue, data, root=self.root)
        self.assertEqual((preview['next_stage'], preview['kept']), ('analyze', []))
        saved = G.answer(self.repo, self.issue, data, preview['digest'], self.root)
        self.assertIn('endtoend runs Analyze and Plan again', saved['next_action'])
        self.assertEqual(self.step('endtoend')['status'], 'paused')
        self.assertEqual(self.calls, ['analyze', 'analyze', 'plan'])
        self.assertEqual(G.session(self.repo, self.issue, self.root)[0], folder)

    def test_scope_grows_after_a_review_that_asked_for_changes(self):
        (self.repo / 'helper.py').write_text('helper\n')
        self.commit()
        self.prepare(); self.step('endtoend')
        saved = self.approve_scope()
        self.assertIn('endtoend runs Fix, Test, Review and the PR draft', saved['next_action'])
        prompts = {}
        def changes(stage, repo, prompt, config):
            result, rows = self.executor(stage, repo, prompt, config)
            prompts.setdefault(stage, []).append(prompt)
            if stage == 'review' and len(prompts['review']) == 1:
                result['verdict'] = 'changes_requested'
                result['report'] = 'F1: helper.py also needs the change'
            return result, rows
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=changes)
        self.assertEqual(result['status'], 'blocked')
        narrower = {'edit_paths': ['helper.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        with self.assertRaisesRegex(ValueError, 'can only grow'):
            G.scope(self.repo, self.issue, narrower, root=self.root)
        wider = {**narrower, 'edit_paths': ['source.py', 'helper.py']}
        preview = G.scope(self.repo, self.issue, wider, root=self.root)
        self.assertEqual(preview['after_review']['added_edit_paths'], ['helper.py'])
        G.scope(self.repo, self.issue, wider, preview['digest'], self.root)
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=changes)
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(self.calls, ['analyze', 'plan', 'fix', 'test', 'review', 'fix', 'test', 'review', 'pr'])
        self.assertIn('F1: helper.py also needs the change', prompts['fix'][1])
        self.assertIn('earlier_rounds', prompts['fix'][1])
        self.assertNotIn('earlier_rounds', prompts['fix'][0])
        with self.assertRaisesRegex(ValueError, 'after a review that asked for changes'):
            G.scope(self.repo, self.issue, wider, root=self.root)

    def test_retry_after_review_points_to_a_same_scope_round(self):
        self.prepare(); self.step('endtoend')
        self.approve_scope()
        prompts = []
        def changes(stage, repo, prompt, config):
            result, rows = self.executor(stage, repo, prompt, config)
            if stage == 'fix':
                prompts.append(prompt)
            if stage == 'review' and self.calls.count('review') == 1:
                result['verdict'] = 'changes_requested'
                result['report'] = 'F1: source.py misses one case'
            return result, rows
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        self.assertEqual(G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root,
                               executor=changes)['status'], 'blocked')
        for retry in (False, True):
            answer = G.run(self.repo, self.issue, 'endtoend', root=self.root, retry=retry)
            self.assertEqual((answer['status'], answer['execution']), ('needs_review_round', 'not_run'))
            self.assertIn('same edit paths', answer['next_action'])
        same = {'edit_paths': ['source.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        preview = G.scope(self.repo, self.issue, same, root=self.root)
        self.assertEqual((preview['after_review']['added_edit_paths'], preview['after_review']['added_test_commands']),
                         ([], []))
        G.scope(self.repo, self.issue, same, preview['digest'], self.root)
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=changes)
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(self.calls, ['analyze', 'plan', 'fix', 'test', 'review', 'fix', 'test', 'review', 'pr'])
        self.assertIn('F1: source.py misses one case', prompts[1])

    def test_third_review_round_keeps_the_checkpoint_readable(self):
        self.prepare(); self.step('endtoend')
        self.approve_scope()
        def changes(stage, repo, prompt, config):
            result, rows = self.executor(stage, repo, prompt, config)
            if stage == 'review' and self.calls.count('review') <= 2:
                result['verdict'] = 'changes_requested'
                result['report'] = 'F1: source.py misses one case'
            return result, rows
        same = {'edit_paths': ['source.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        for _ in range(2):
            proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
            self.assertEqual(G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root,
                                   executor=changes)['status'], 'blocked')
            preview = G.scope(self.repo, self.issue, same, root=self.root)
            G.scope(self.repo, self.issue, same, preview['digest'], self.root)
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=changes)
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(self.calls.count('fix'), 3)
        self.assertEqual(G.show(self.repo, self.issue, self.root)['status'], 'saved_run')

    def test_recover_reruns_a_review_that_stopped_before_its_verdict(self):
        self.prepare(); self.step('endtoend')
        self.approve_scope()
        def out_of_budget(stage, repo, prompt, config):
            if stage == 'review' and self.calls.count('review') == 0:
                self.calls.append(stage)
                raise ValueError('Model stage stopped: cost cap reached; no automatic retry')
            return self.executor(stage, repo, prompt, config)
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        self.assertEqual(G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root,
                               executor=out_of_budget)['status'], 'failed')
        preview = G.recover(self.repo, self.issue, {'max_budget_usd': 3}, root=self.root)
        self.assertEqual((preview['stage'], preview['restore_from_head'], preview['delete_new_files']),
                         ('review', [], []))
        done = G.recover(self.repo, self.issue, {'max_budget_usd': 3}, preview['digest'], self.root)
        self.assertIn('endtoend runs Review again', done['next_action'])
        self.assertEqual(G.session(self.repo, self.issue, self.root)[1]['config']['max_budget_usd'], 3)
        self.assertEqual(self.step('endtoend')['status'], 'complete')
        self.assertEqual(self.calls, ['analyze', 'plan', 'fix', 'test', 'review', 'review', 'pr'])

    def test_scope_grows_after_a_fix_that_needs_another_file(self):
        (self.repo / 'helper.py').write_text('helper\n')
        self.commit()
        self.prepare(); self.step('endtoend')
        self.approve_scope()
        prompts = []
        def needs_helper(stage, repo, prompt, config):
            result, rows = self.executor(stage, repo, prompt, config)
            if stage == 'fix':
                prompts.append(prompt)
                if len(prompts) == 1:
                    (repo / 'source.py').write_text('half done\n')
                    result.update(status='failed', technical_validation='failed',
                                  report='F: helper.py is outside the scope')
            return result, rows
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        self.assertEqual(G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root,
                               executor=needs_helper)['status'], 'failed')
        # Recover puts the file back to how it was when Fix started, not to Fix's own edits.
        self.assertEqual(G.recover(self.repo, self.issue, {}, root=self.root)['restore_from_head'], ['source.py'])
        same = {'edit_paths': ['source.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        with self.assertRaisesRegex(ValueError, 'can only grow'):
            G.scope(self.repo, self.issue, {**same, 'edit_paths': ['helper.py']}, root=self.root)
        wider = {**same, 'edit_paths': ['source.py', 'helper.py']}
        preview = G.scope(self.repo, self.issue, wider, root=self.root)
        self.assertEqual((preview['after_fix']['added_edit_paths'], preview['after_fix']['kept_edits']),
                         (['helper.py'], ['source.py']))
        G.scope(self.repo, self.issue, wider, preview['digest'], self.root)
        self.assertEqual((self.repo / 'source.py').read_text(), 'half done\n')
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=needs_helper)
        self.assertEqual(result['status'], 'complete')
        self.assertEqual(self.calls, ['analyze', 'plan', 'fix', 'fix', 'test', 'review', 'pr'])
        self.assertIn('F: helper.py is outside the scope', prompts[1])

    def test_a_new_session_starts_from_the_last_review(self):
        self.prepare(); self.step('endtoend')
        self.approve_scope()
        def advisory(stage, repo, prompt, config):
            result, rows = self.executor(stage, repo, prompt, config)
            if stage == 'review':
                result['report'] = 'Verdict pass. F2 (P3, open): audit the other style setters.'
            return result, rows
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=advisory)
        self.assertEqual(result['status'], 'complete')
        self.assertIn('--new', result['follow_up'])
        kept = G.prepare(self.repo, self.issue, {'carry_review': False}, root=self.root, new=True)
        self.assertNotIn('earlier_review_from', kept)
        preview = G.prepare(self.repo, self.issue, self.data, root=self.root, new=True)
        self.assertEqual(preview['earlier_review_from']['session'], 'session-1')
        G.prepare(self.repo, self.issue, self.data, preview['digest'], self.root, new=True)
        prompts = []
        def analyze(stage, repo, prompt, config):
            prompts.append(prompt)
            return self.executor(stage, repo, prompt, config)
        proposal = G.run(self.repo, self.issue, 'analyze', root=self.root)
        G.run(self.repo, self.issue, 'analyze', proposal['digest'], self.root, executor=analyze)
        self.assertIn('F2 (P3, open): audit the other style setters.', prompts[0])
        self.assertIn('Its fix is usually already in this revision', prompts[0])

    def test_a_review_of_a_commit_this_checkout_lacks_is_left_out(self):
        self.prepare(); self.step('endtoend')
        self.approve_scope()
        self.assertEqual(self.step('endtoend')['status'], 'complete')
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '--amend', '-qm', 'rewritten'], cwd=self.repo, check=True)
        preview = G.prepare(self.repo, self.issue, self.data, root=self.root, new=True)
        self.assertNotIn('earlier_review_from', preview)
        self.assertTrue(any('does not contain' in note for note in preview['notes']))

    def test_recover_puts_back_half_changed_files_and_reruns_fix(self):
        self.prepare(); self.step('endtoend')
        data = {'edit_paths': ['source.py', 'test_new.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        p = G.scope(self.repo, self.issue, data, root=self.root)
        G.scope(self.repo, self.issue, data, p['digest'], self.root)
        def out_of_budget(stage, repo, prompt, config):
            if stage == 'fix' and self.calls.count('fix') == 0:
                self.calls.append(stage)
                (repo / 'source.py').write_text('half done\n')
                (repo / 'test_new.py').write_text('half test\n')
                raise ValueError('Model stage stopped: cost cap reached; no automatic retry')
            return self.executor(stage, repo, prompt, config)
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=out_of_budget)
        self.assertEqual(result['status'], 'failed')
        with self.assertRaisesRegex(ValueError, 'Invalid bounded option'):
            G.recover(self.repo, self.issue, {'max_budget_usd': 50}, root=self.root)
        preview = G.recover(self.repo, self.issue, {'max_budget_usd': 3}, root=self.root)
        self.assertEqual((preview['stage'], preview['restore_from_head'], preview['delete_new_files']),
                         ('fix', ['source.py'], ['test_new.py']))
        self.assertEqual(preview['limits']['max_budget_usd'], 3)
        (self.repo / 'source.py').write_text('changed again\n')
        with self.assertRaisesRegex(ValueError, 'changed after preview'):
            G.recover(self.repo, self.issue, {'max_budget_usd': 3}, preview['digest'], self.root)
        preview = G.recover(self.repo, self.issue, {'max_budget_usd': 3}, root=self.root)
        done = G.recover(self.repo, self.issue, {'max_budget_usd': 3}, preview['digest'], self.root)
        self.assertIn('endtoend runs Fix again', done['next_action'])
        self.assertEqual((self.repo / 'source.py').read_text(), 'original\n')
        self.assertFalse((self.repo / 'test_new.py').exists())
        self.assertEqual(G.session(self.repo, self.issue, self.root)[1]['config']['max_budget_usd'], 3)
        self.assertEqual(self.step('endtoend')['status'], 'complete')
        self.assertEqual(self.calls, ['analyze', 'plan', 'fix', 'fix', 'test', 'review', 'pr'])

    def test_a_fix_stopped_by_an_offline_cache_miss_recovers_without_counting(self):
        self.prepare(); self.step('endtoend')
        data = {'edit_paths': ['source.py', 'test_new.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        p = G.scope(self.repo, self.issue, data, root=self.root)
        G.scope(self.repo, self.issue, data, p['digest'], self.root)
        def no_cache(stage, repo, prompt, config):
            result, rows = self.executor(stage, repo, prompt, config)
            if stage == 'fix' and self.calls.count('fix') == 1:
                (repo / 'test_new.py').write_text('new test\n')
                result.update(status='failed', technical_validation='failed')
                rows = self.cache_miss_rows()
            return result, rows
        for _ in range(3):
            proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root, retry=True)
            result = G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, True, no_cache)
            self.assertEqual((result['status'], result['setup_problem']), ('blocked', 'offline_cache'))
            self.assertIn('not a Fix failure', result['next_action'])
            self.assertIn('offer the recover preview', result['next_action'])
            preview = G.recover(self.repo, self.issue, {}, root=self.root)
            self.assertEqual(preview['delete_new_files'], ['test_new.py'])
            G.recover(self.repo, self.issue, {}, preview['digest'], self.root)
            self.calls.remove('fix')
        state = G.Checkpoints(G.session(self.repo, self.issue, self.root)[0] / 'run', resume=True).load()
        self.assertEqual(state.get('recoveries', 0), 0)
        self.assertEqual(self.step('endtoend')['status'], 'complete')

    def test_setup_and_scope_name_the_warm_up_for_an_offline_command(self):
        data = {'requirements_text': 'R1 synthetic', 'test_commands': ['python3 -m unittest', 'cargo test --offline']}
        self.assertEqual(G.setup(self.repo, data)['warm_up_first'], ['cargo test'])
        self.assertNotIn('warm_up_first', G.setup(self.repo, {**data, 'test_commands': ['python3 -m unittest']}))
        self.prepare(); self.step('endtoend')
        data = {'edit_paths': ['source.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        self.assertNotIn('warm_up_first', G.scope(self.repo, self.issue, data, root=self.root))
        data['test_commands'].append('cargo test --offline')
        self.assertEqual(G.scope(self.repo, self.issue, data, root=self.root)['warm_up_first'], ['cargo test'])

    def test_recover_refuses_files_outside_scope_or_a_clean_run(self):
        self.prepare(); self.step('endtoend')
        with self.assertRaisesRegex(ValueError, 'half-changed files'):
            G.recover(self.repo, self.issue, {}, root=self.root)
        self.approve_scope()
        def stray(stage, repo, prompt, config):
            if stage == 'fix':
                (repo / 'stray.txt').write_text('stray\n')
                raise ValueError('Model stage stopped: turn limit reached; no automatic retry')
            return self.executor(stage, repo, prompt, config)
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=stray)
        with self.assertRaisesRegex(ValueError, 'outside the approved scope.*stray.txt'):
            G.recover(self.repo, self.issue, {}, root=self.root)

    def stopped_fix(self, steps, error=None):
        """A Fix worker that does the given steps and is then cut off by a limit before its result."""
        from execution_runtime import ExecutionError
        test = self
        command = 'python3 -m unittest'
        class Stopped:
            last_trace = None
            def __call__(self, stage, repo, prompt, config):
                if stage != 'fix' or test.calls.count('fix'):
                    return test.executor(stage, repo, prompt, config)
                test.calls.append(stage)
                rows = []
                for index, (kind, value) in enumerate(steps):
                    ident = 'c' + str(index)
                    if kind == 'edit':
                        path, text = value
                        (repo / path).write_text(text)
                        rows.append({'message': {'content': [{'type': 'tool_use', 'name': 'Edit', 'id': ident,
                                                              'input': {'file_path': str(repo / path)}}]}})
                    else:
                        red = value == 'red'
                        rows += [{'message': {'content': [{'type': 'tool_use', 'name': 'Bash', 'id': ident,
                                                           'input': {'command': command}}]}},
                                 {'message': {'content': [{'type': 'tool_result', 'tool_use_id': ident, 'is_error': red,
                                                           'content': 'Exit code 1\nAssertionError: synthetic mismatch'
                                                           if red else '3 synthetic checks OK'}]}}]
                self.last_trace = rows
                raise error or ExecutionError('timeout')
        return Stopped()

    def run_until_stopped_fix(self, steps, error=None):
        self.prepare(); self.step('endtoend')
        data = {'edit_paths': ['source.py', 'test_new.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        p = G.scope(self.repo, self.issue, data, root=self.root)
        G.scope(self.repo, self.issue, data, p['digest'], self.root)
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        return G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root,
                     executor=self.stopped_fix(steps, error))

    FINISHED = [('edit', ('test_new.py', 'new test\n')), ('test', 'red'),
                ('edit', ('source.py', 'fixed\n')), ('test', 'green')]

    def test_accept_keeps_a_finished_fix_that_ran_out_of_time(self):
        result = self.run_until_stopped_fix(self.FINISHED)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['accept'], {'possible': True, 'limit': 'time limit'})
        self.assertIn('Offer the accept preview', result['next_action'])
        preview = G.accept(self.repo, self.issue, {}, root=self.root)
        self.assertEqual((preview['limit'], preview['kept_edits'], preview['runs_next']),
                         ('time limit', ['source.py', 'test_new.py'], ['test', 'review', 'pr']))
        self.assertEqual(preview['validation'], [{'command': 'python3 -m unittest', 'red_before_fix': True,
                                                  'final_exit_code': 0}])
        with self.assertRaisesRegex(ValueError, 'changed after preview'):
            G.accept(self.repo, self.issue, {}, 'not-the-digest', self.root)
        done = G.accept(self.repo, self.issue, {}, preview['digest'], self.root)
        self.assertEqual(done['status'], 'fix_accepted')
        self.assertIn('endtoend runs Test, Review and the PR draft', done['next_action'])
        self.assertEqual((self.repo / 'source.py').read_text(), 'fixed\n')
        report = Path(done['report']).read_text()
        self.assertIn('Written by the doforme host, not the Fix worker', report)
        self.assertIn('reached its time limit', report)
        self.assertEqual(self.step('endtoend')['status'], 'complete')
        self.assertEqual(self.calls, ['analyze', 'plan', 'fix', 'test', 'review', 'pr'])
        with self.assertRaisesRegex(ValueError, 'Accept is for a Fix'):
            G.accept(self.repo, self.issue, {}, root=self.root)

    def test_accept_also_takes_a_fix_stopped_by_its_turn_limit(self):
        from run_workflow import StageLimit
        error = StageLimit('Model stage stopped: turn limit reached; no automatic retry', 'turn_limit')
        self.run_until_stopped_fix(self.FINISHED, error)
        self.assertEqual(G.accept(self.repo, self.issue, {}, root=self.root)['limit'], 'turn limit')

    def test_accept_refuses_an_edit_after_the_last_passing_run(self):
        result = self.run_until_stopped_fix([*self.FINISHED, ('edit', ('source.py', 'tidied\n'))])
        self.assertFalse(result['accept']['possible'])
        self.assertNotIn('Offer the accept preview', result.get('next_action', ''))
        with self.assertRaisesRegex(ValueError, 'edited files after its last passing run'):
            G.accept(self.repo, self.issue, {}, root=self.root)
        self.assertEqual(G.recover(self.repo, self.issue, {}, root=self.root)['restore_from_head'], ['source.py'])

    def test_accept_refuses_a_fix_with_no_red_run_or_changed_files(self):
        self.run_until_stopped_fix([('edit', ('test_new.py', 'new test\n')), ('edit', ('source.py', 'fixed\n')),
                                    ('test', 'green')])
        with self.assertRaisesRegex(ValueError, 'red-before'):
            G.accept(self.repo, self.issue, {}, root=self.root)

    def test_accept_refuses_files_changed_after_fix_stopped(self):
        self.run_until_stopped_fix(self.FINISHED)
        (self.repo / 'source.py').write_text('edited by hand\n')
        with self.assertRaisesRegex(ValueError, 'Files changed after Fix stopped.*source.py'):
            G.accept(self.repo, self.issue, {}, root=self.root)

    def test_accept_is_not_offered_when_fix_stopped_for_another_reason(self):
        result = self.run_until_stopped_fix(self.FINISHED, ValueError('Model stage stopped: a tool call was denied'))
        self.assertNotIn('accept', result)
        with self.assertRaisesRegex(ValueError, 'Accept is for a Fix'):
            G.accept(self.repo, self.issue, {}, root=self.root)

    def test_recover_after_a_time_limit_still_puts_the_files_back(self):
        self.run_until_stopped_fix(self.FINISHED)
        preview = G.recover(self.repo, self.issue, {}, root=self.root)
        self.assertEqual((preview['restore_from_head'], preview['delete_new_files']), (['source.py'], ['test_new.py']))
        G.recover(self.repo, self.issue, {}, preview['digest'], self.root)
        with self.assertRaisesRegex(ValueError, 'Accept is for a Fix'):
            G.accept(self.repo, self.issue, {}, root=self.root)
        self.assertEqual(self.step('endtoend')['status'], 'complete')

    def test_setup_takes_reviewed_limits(self):
        data = {'requirements_text': 'R1 synthetic', 'test_commands': ['python3 -m unittest'], 'max_budget_usd': 3, 'max_turns': 60}
        proposal = G.setup(self.repo, data)
        self.assertEqual((proposal['profile']['max_budget_usd'], proposal['profile']['max_turns']), (3, 60))
        with self.assertRaisesRegex(ValueError, 'Invalid bounded option'):
            G.setup(self.repo, {**data, 'max_budget_usd': 11})

    def git(self, *args, cwd=None):
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', *args],
                       cwd=cwd or self.repo, check=True, capture_output=True)

    def test_prepare_names_unmerged_work_under_the_run(self):
        remote = self.base / 'origin.git'
        self.git('clone', '-q', '--bare', str(self.repo), str(remote), cwd=self.base)
        self.git('remote', 'add', 'origin', str(remote))
        self.git('fetch', '-q', 'origin')
        self.git('remote', 'set-head', 'origin', '-a')
        (self.repo / '.doforme').mkdir()
        (self.repo / '.doforme/requirements.md').write_text('setup only\n')
        self.commit()
        preview = G.prepare(self.repo, self.issue, self.data, root=self.root)
        self.assertEqual(preview['base']['commits_ahead'], 0)
        self.assertNotIn('notes', preview)
        (self.repo / 'source.py').write_text('another issue\n')
        self.git('commit', '-qam', 'fix: another issue')
        preview = G.prepare(self.repo, self.issue, self.data, root=self.root)
        self.assertEqual(preview['base']['commits_ahead'], 1)
        self.assertEqual(preview['base']['ahead_subjects'], ['fix: another issue'])
        self.assertIn('new git worktree', preview['notes'][0])

    def test_scope_notes_public_api_dumps_left_out(self):
        (self.repo / 'lib/api').mkdir(parents=True)
        (self.repo / 'lib/api/lib.api').write_text('public final class Lib\n')
        self.commit()
        prompts = []
        def executor(stage, repo, prompt, config):
            prompts.append(prompt)
            return self.executor(stage, repo, prompt, config)
        self.prepare()
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=executor)
        self.assertIn('lib/api/lib.api', prompts[1])
        self.assertIn('Plan lists them with the edit paths', prompts[1])
        data = {'edit_paths': ['source.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        self.assertIn('lib/api/lib.api', G.scope(self.repo, self.issue, data, root=self.root)['notes'][0])
        data['edit_paths'].append('lib/api/lib.api')
        self.assertNotIn('notes', G.scope(self.repo, self.issue, data, root=self.root))

    def test_gradle_without_rerun_is_refused_before_analysis(self):
        (self.repo / '.doforme').mkdir()
        profile = {'profile_version': 1, 'requirements': ['requirements.md'], 'test_runners': ['./gradlew'],
                   'test_commands': ['./gradlew test --offline']}
        (self.repo / '.doforme/repository.json').write_text(json.dumps(profile))
        self.commit()
        with self.assertRaisesRegex(ValueError, 'needs --rerun'):
            G.prepare(self.repo, self.issue, self.data, root=self.root)
        profile['test_commands'] = ['./gradlew test --rerun --offline']
        (self.repo / '.doforme/repository.json').write_text(json.dumps(profile))
        self.commit()
        self.assertIn('digest', G.prepare(self.repo, self.issue, self.data, root=self.root))
        self.assertEqual(self.calls, [])

    def test_scope_names_a_planned_test_that_no_command_runs(self):
        self.prepare(); self.step('endtoend')
        test = 'lib/src/commonTest/kotlin/com/example/document/DocumentTest.kt'
        command = './gradlew :lib:desktopTest --tests "com.example.parser.*" --rerun'
        (self.repo / 'lib').mkdir()
        data = {'edit_paths': ['source.py', test], 'test_commands': [command], 'artifact_paths': []}
        # The synthetic plan runs its check with python3 -m unittest; this test is about Gradle filters only.
        with patch.object(G, 'config_checked', side_effect=lambda repo, config: config), patch.object(G, 'plan_commands', return_value=None):
            with self.assertRaisesRegex(ValueError, 'No test command runs ' + test + '.*no new session'):
                G.scope(self.repo, self.issue, data, root=self.root)
            ok = {**data, 'test_commands': [command, command.replace('parser', 'document')]}
            self.assertIn('digest', G.scope(self.repo, self.issue, ok, root=self.root))

    def test_changed_source_after_prepare_requires_fresh_run(self):
        self.prepare()
        (self.repo / 'source.py').write_text('changed outside run')
        with self.assertRaisesRegex(ValueError, 'Checkout changed'):
            self.step('analyze')
        self.assertEqual(self.calls, [])

    def test_changed_requirement_or_issue_does_not_reuse_reports(self):
        self.prepare(); self.step('analyze')
        (self.repo / 'requirements.md').write_text('different intent')
        with self.assertRaisesRegex(ValueError, 'Requirement source changed'):
            G.show(self.repo, self.issue, self.root)
        (self.repo / 'requirements.md').write_text('synthetic confirmed rule\n')
        (self.repo / 'docs/bugs/BUG-301-example.md').write_text('different issue')
        with self.assertRaisesRegex(ValueError, 'Issue contents changed'):
            G.show(self.repo, self.issue, self.root)

    def test_report_tampering_or_scope_change_after_preview_is_rejected(self):
        self.prepare(); self.step('analyze'); self.step('plan'); self.approve_scope()
        p = G.run(self.repo, self.issue, 'fix', root=self.root)
        (self.repo / 'source.py').write_text('outside mutation')
        with self.assertRaisesRegex(ValueError, 'stale'):
            G.run(self.repo, self.issue, 'fix', p['digest'], self.root, executor=self.executor)
        self.assertEqual(self.calls, ['analyze', 'plan'])

    def test_report_storage_never_inside_checkout_or_plugin_or_symlink(self):
        for root in (self.repo / 'reports', G.PLUGIN / 'reports'):
            with self.assertRaisesRegex(ValueError, 'outside'):
                G.storage(self.repo, root)
        link = self.base / 'linked'; link.symlink_to(self.base)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            G.storage(self.repo, link / 'reports')

    def test_github_issue_uses_fixed_get_and_rejects_cross_repo(self):
        with patch.object(G, 'git', return_value='git@github.com:owner/project.git'):
            with self.assertRaisesRegex(ValueError, 'origin'):
                G.issue_source(self.repo, 'https://github.com/other/project/issues/1')
            response = subprocess.CompletedProcess([], 0, json.dumps({'number': 3, 'title': 'Bug', 'body': 'untrusted'}), '')
            with patch.object(G.subprocess, 'run', return_value=response) as call:
                result = G.issue_source(self.repo, '#3')
            self.assertEqual(call.call_args.args[0], ['gh', 'api', '--hostname', 'github.com', 'repos/owner/project/issues/3'])
            self.assertTrue(result['untrusted'])

    def test_blocked_stage_requires_explicit_retry_and_never_advances(self):
        self.prepare()
        def blocked(stage, repo, prompt, config):
            r, trace = self.executor(stage, repo, prompt, config)
            r.update(status='blocked', requirements_status='needs_information')
            return r, trace
        p = G.run(self.repo, self.issue, 'analyze', root=self.root)
        G.run(self.repo, self.issue, 'analyze', p['digest'], self.root, executor=blocked)
        result = G.run(self.repo, self.issue, 'analyze', root=self.root)
        self.assertEqual(result['status'], 'needs_retry_review')
        self.assertEqual(self.calls, ['analyze'])
