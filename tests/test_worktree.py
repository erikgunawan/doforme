"""doforme runs in a linked git worktree, and a changed checkout names the changed files."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import guided_workflow as G
import repo_policy as P
import test_guided_workflow as guided
import test_workflow as fixtures

WF = fixtures.WF


def read_row(path, tool='Read'):
    field = 'file_path' if tool == 'Read' else 'path'
    return {'message': {'content': [{'type': 'tool_use', 'name': tool, 'input': {field: str(path)}}]}}


class Fixture(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor
    run_pipeline = fixtures.WorkflowTests.run_pipeline

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)
        self.main = self.repo
        self.repo = self.base / 'worktree'
        subprocess.run(['git', 'worktree', 'add', '-q', str(self.repo), '-b', 'fix/worktree'], cwd=self.main, check=True)
        self.gitdir = Path(P.git(self.repo, 'rev-parse', '--absolute-git-dir'))


class WorktreeAuditTests(Fixture):
    def test_the_worktree_pointer_and_its_head_and_refs_can_be_read(self):
        self.assertTrue((self.repo / '.git').is_file())
        for row in (read_row('.git'), read_row(self.repo / '.git'), read_row(self.gitdir / 'HEAD'),
                    read_row(self.main / '.git/refs/heads/fix/worktree'), read_row(self.main / '.git/refs', 'Glob')):
            with self.subTest(row=row):
                WF.audit_calls(self.repo, [row], 'plan', self.config)

    def test_other_git_files_stay_refused_in_a_worktree(self):
        for path in ('.git/config', self.main / '.git/config', self.gitdir / 'index', self.main / 'source.py'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                WF.audit_calls(self.repo, [read_row(path)], 'plan', self.config)

    def test_a_git_folder_is_still_refused_in_a_normal_checkout(self):
        with self.assertRaisesRegex(ValueError, 'Protected or escaping path: .git'):
            WF.audit_calls(self.main, [read_row('.git')], 'plan', self.config)
        with self.assertRaises(ValueError):
            WF.audit_calls(self.main, [read_row(self.main / '.git/config')], 'plan', self.config)

    def test_the_whole_workflow_passes_in_a_worktree_when_the_planner_reads_the_pointer(self):
        def executor(stage, repo, prompt, config):
            result, trace = self.executor(stage, repo, prompt, config)
            return result, [read_row('.git'), *trace]
        result = self.run_pipeline(executor, allow_fix=True, allow_execution=True)
        self.assertEqual(result['status'], 'complete')


class ChangedFileNameTests(Fixture):
    def test_changed_names_lists_a_few_and_counts_the_rest(self):
        self.assertEqual(P.changed_names({'a': 1}, {'a': 1}), '')
        self.assertEqual(P.changed_names({'a': 1, 'b': 1}, {'a': 2, 'c': 1}), 'a, b, c')
        many = P.changed_names({}, {str(n): 1 for n in range(8)})
        self.assertTrue(many.endswith(' and 3 more'))

    def test_an_unexpected_change_during_a_stage_names_the_file(self):
        def executor(stage, repo, prompt, config):
            if stage == 'fix':
                (Path(repo) / 'other.py').write_text('x\n')
            return self.executor(stage, repo, prompt, config)
        result = self.run_pipeline(executor, allow_fix=True, allow_execution=True)
        self.assertEqual((result['status'], result['stopped_stage']), ('failed', 'fix'))
        self.assertIn('other.py', json.dumps(result))


class GuidedChangedCheckoutTests(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor
    setUp = guided.GuidedTests.setUp
    commit = guided.GuidedTests.commit
    prepare = guided.GuidedTests.prepare
    step = guided.GuidedTests.step

    def test_a_file_written_after_preparation_is_named_with_the_way_out(self):
        self.prepare()
        (self.repo / '.remember').mkdir()
        (self.repo / '.remember/session.log').write_text('note\n')
        with self.assertRaises(ValueError) as caught:
            self.step('analyze')
        message = str(caught.exception)
        self.assertIn('Checkout changed since preparation', message)
        self.assertIn('.remember/session.log', message)
        self.assertIn('build_output_dirs', message)


if __name__ == '__main__':
    unittest.main()
