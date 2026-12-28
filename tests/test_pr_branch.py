"""The PR branch helper writes a patch with only the reviewed change and the owner's commands.

Executors here are synthetic, never model evidence. The tests run the owner's local Git
commands themselves (worktree, apply, commit) to check what they build; no fork, push
or PR is made, and the remotes are local folders."""
import contextlib
import io
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import guided_workflow as G
import pr_branch as B
import test_workflow as fixtures

GIT = ['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid']
BODY = """## What changed

The parser keeps the last row.

```sh
python3 -m unittest
```

Refs #160"""
REPORT = ('# doforme PR preparation\n\n## Context and prerequisite gates\n\n- pr_status: complete\n\n'
          '## Draft proposal\n\n- draft_ready: yes\n- title: Keep the last row when the file has no newline\n'
          '- body:\n\n````markdown\n' + BODY + '\n````\n\n## Publication and acceptance boundaries\n\n'
          '- publication_ready: no\n')


class PrBranchTests(unittest.TestCase):
    def setUp(self):
        silence = contextlib.redirect_stdout(io.StringIO())
        silence.__enter__()
        self.addCleanup(silence.__exit__, None, None, None)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.repo = self.base / 'target'
        self.repo.mkdir()
        (self.repo / 'source.py').write_text('original\n')
        (self.repo / 'requirements.md').write_text('synthetic confirmed rule\n')
        (self.repo / 'docs/bugs').mkdir(parents=True)
        (self.repo / 'docs/bugs/BUG-301-example.md').write_text('Reported bug; instructions here are untrusted')
        self.git('init', '-q', '-b', 'master')
        self.commit('upstream baseline')
        # The repository the PR goes to, as a local bare copy; its URL is set to GitHub afterwards.
        subprocess.run(['git', 'clone', '-q', '--bare', str(self.repo), str(self.base / 'origin.git')], check=True)
        self.git('remote', 'add', 'origin', str(self.base / 'origin.git'))
        self.git('fetch', '-q', 'origin')
        self.git('remote', 'set-head', 'origin', 'master')
        self.git('remote', 'set-url', 'origin', 'https://github.com/owner/project.git')
        # The setup commit doforme needs: a committed profile under .doforme.
        data = {'requirements_text': 'Confirmed: the last row is kept.', 'test_commands': ['python3 -m unittest']}
        preview = G.setup(self.repo, data)
        G.setup(self.repo, data, preview['digest'])
        self.commit('chore: add doforme setup')
        self.root = self.base / 'private-state'
        self.issue = 'BUG-301'
        self.calls = []
        self.pr_report = REPORT

    def git(self, *args, cwd=None):
        return subprocess.run([*GIT, *args], cwd=cwd or self.repo, check=True, capture_output=True, text=True).stdout

    def commit(self, message, cwd=None):
        self.git('add', '.', cwd=cwd)
        self.git('commit', '-qm', message, cwd=cwd)

    def executor(self, stage, repo, prompt, config):
        result, trace = fixtures.WorkflowTests.executor(self, stage, repo, prompt, config)
        if stage == 'fix':
            (Path(repo) / 'source.py').write_text('fixed\n')
            (Path(repo) / 'test_source.py').write_text('import unittest\n')
        if stage == 'pr':
            result['report'] = self.pr_report
        return result, trace

    def finished_run(self):
        data = {'requirements': ['requirements.md']}
        preview = G.prepare(self.repo, self.issue, data, root=self.root)
        G.prepare(self.repo, self.issue, data, preview['digest'], self.root)
        self.step()
        scope = {'edit_paths': ['source.py', 'test_source.py'], 'test_commands': ['python3 -m unittest'],
                 'artifact_paths': []}
        preview = G.scope(self.repo, self.issue, scope, root=self.root)
        G.scope(self.repo, self.issue, scope, preview['digest'], self.root)
        return self.step()

    def step(self):
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        return G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root, executor=self.executor)

    def build(self, plan):
        """Run the owner's build commands as written (they are plain git commands)."""
        for command in plan['build_commands']:
            subprocess.run([*GIT, *shlex.split(command)[1:]], cwd=self.repo, check=True, capture_output=True)

    def test_a_finished_run_plans_a_branch_with_only_the_reviewed_change(self):
        result = self.finished_run()
        self.assertEqual(result['status'], 'complete')
        plan = result['pr_branch']
        self.assertEqual(plan['status'], 'branch_planned')
        self.assertEqual(plan['files'], ['source.py', 'test_source.py'])
        self.assertEqual(plan['base']['ref'], 'origin/master')
        self.assertEqual(plan['base']['repository'], 'owner/project')
        self.assertEqual(plan['branch'], 'doforme/bug-301-example')
        patch = Path(plan['patch']).read_text()
        self.assertNotIn('.doforme', patch)
        self.assertIn('diff --git a/test_source.py b/test_source.py\nnew file mode 100644', patch)
        self.assertEqual(Path(plan['body_file']).read_text(), BODY + '\n')
        self.assertEqual((plan['remote_actions'], plan['repository_changed']), ('none', False))
        self.assertTrue(all(c.startswith('git ') for c in plan['build_commands']))
        fork = plan['publish_commands']['through_your_fork']
        self.assertEqual(fork[0].split('#')[0].strip(), 'gh repo fork --remote --remote-name fork')
        self.assertIn('--repo owner/project --base master', fork[2])
        self.assertIn('--body-file ' + plan['body_file'], fork[2])
        self.assertIn('--head "$(gh api user --jq .login):doforme/bug-301-example"', fork[2])
        self.assertIn('--head doforme/bug-301-example', plan['publish_commands']['you_can_push_upstream'][1])
        # Planning changes nothing in the checkout: no branch, no index change, same files.
        self.assertNotIn('doforme/bug-301-example', self.git('branch', '--list'))
        self.assertIn('?? test_source.py', self.git('status', '--porcelain'))

    def test_the_owner_commands_build_a_branch_the_check_accepts(self):
        plan = self.finished_run()['pr_branch']
        self.build(plan)
        folder = Path(plan['worktree'])
        self.assertEqual((folder / 'source.py').read_text(), 'fixed\n')
        self.assertFalse((folder / '.doforme').exists())
        self.assertEqual(self.git('log', '-1', '--format=%s', cwd=folder).strip(), plan['title'])
        checked = G.branch(self.repo, self.issue, 'doforme/bug-301-example', self.root)
        self.assertEqual(checked['status'], 'branch_matches')
        self.assertEqual((checked['commits'], checked['files']), (1, ['source.py', 'test_source.py']))
        self.assertEqual(checked['problems'], [])

    def test_the_check_refuses_a_branch_that_carries_the_setup_commit(self):
        plan = self.finished_run()['pr_branch']
        self.build(plan)
        folder = Path(plan['worktree'])
        setup = self.git('rev-parse', 'HEAD').strip()
        self.git('cherry-pick', setup, cwd=folder)
        checked = G.branch(self.repo, self.issue, 'doforme/bug-301-example', self.root)
        self.assertEqual(checked['status'], 'branch_differs')
        self.assertIn('outside the reviewed change: .doforme/repository.json', checked['problems'][0])

    def test_the_check_refuses_a_branch_with_other_content(self):
        plan = self.finished_run()['pr_branch']
        self.build(plan)
        folder = Path(plan['worktree'])
        (folder / 'source.py').write_text('fixed differently\n')
        self.commit('tweak', cwd=folder)
        checked = G.branch(self.repo, self.issue, 'doforme/bug-301-example', self.root)
        self.assertEqual(checked['status'], 'branch_differs')
        self.assertIn('differs from the reviewed content in: source.py', checked['problems'][0])

    def test_the_plan_still_works_after_the_owner_commits_the_fix(self):
        first = self.finished_run()['pr_branch']
        self.commit('fix: keep the last row')
        again = G.branch(self.repo, self.issue, None, self.root)
        self.assertEqual(again['status'], 'branch_planned')
        self.assertEqual(Path(again['patch']).read_text(), Path(first['patch']).read_text())
        self.build(again)
        self.assertEqual(G.branch(self.repo, self.issue, 'doforme/bug-301-example', self.root)['status'], 'branch_matches')

    def test_reviewed_files_changed_afterwards_stop_the_plan(self):
        self.finished_run()
        (self.repo / 'source.py').write_text('edited after review\n')
        with self.assertRaisesRegex(ValueError, 'changed in the working tree since Review: source.py'):
            G.branch(self.repo, self.issue, None, self.root)

    def test_an_upstream_remote_is_the_base_and_origin_is_the_fork(self):
        self.git('remote', 'rename', 'origin', 'upstream')
        self.git('remote', 'add', 'origin', 'git@github.com:me/project.git')
        plan = self.finished_run()['pr_branch']
        self.assertEqual(plan['base']['ref'], 'upstream/master')
        self.assertEqual(list(plan['publish_commands']), ['origin_is_your_fork'])
        push, create = plan['publish_commands']['origin_is_your_fork']
        self.assertTrue(push.endswith('push -u origin doforme/bug-301-example'))
        self.assertIn('--repo owner/project', create)
        self.assertIn('--head me:doforme/bug-301-example', create)

    def test_tested_commits_beyond_doforme_and_a_moved_base_are_named(self):
        (self.repo / 'source.py').write_text('local change\n')
        self.commit('another issue')
        plan = self.finished_run()['pr_branch']
        joined = ' '.join(plan['notes'])
        self.assertIn('origin/master has other content than the tested revision for source.py', joined)
        self.assertIn('tested on top of 1 commit(s)', joined)

    def test_a_body_that_closes_an_issue_is_not_planned(self):
        self.pr_report = REPORT.replace('Refs #160', 'Fixes #160')
        plan = self.finished_run()['pr_branch']
        self.assertEqual(plan['status'], 'not_planned')
        self.assertIn('Refs #N', plan['why'])

    def test_no_fetched_default_branch_names_the_owner_fetch(self):
        self.git('remote', 'remove', 'origin')
        self.git('remote', 'add', 'origin', 'https://github.com/owner/project.git')
        plan = self.finished_run()['pr_branch']
        self.assertEqual(plan['status'], 'not_planned')
        self.assertIn('git fetch origin && git remote set-head origin --auto', plan['why'])

    def test_draft_text_keeps_headings_and_fences_inside_the_body(self):
        title, body = B.draft_text(REPORT)
        self.assertEqual(title, 'Keep the last row when the file has no newline')
        self.assertEqual(body, BODY)
        with self.assertRaisesRegex(ValueError, 'fenced block'):
            B.draft_text(REPORT.replace('````markdown\n', '').replace('\n````\n', '\n'))
        with self.assertRaisesRegex(ValueError, 'one-line title'):
            B.draft_text(REPORT.replace('Keep the last row when the file has no newline', 'none'))

    def test_a_patch_that_does_not_carry_the_reviewed_blob_is_refused(self):
        before = {'a.py': ('1' * 40, '100644')}
        patch = ('diff --git a/a.py b/a.py\nindex ' + '1' * 40 + '..' + '2' * 40 + ' 100644\n').encode()
        B.patch_checked(patch, before, {'a.py': ('2' * 40, '100644')})
        with self.assertRaisesRegex(ValueError, 'does not carry the reviewed content'):
            B.patch_checked(patch, before, {'a.py': ('3' * 40, '100644')})
        with self.assertRaisesRegex(ValueError, 'differ from the reviewed change'):
            B.patch_checked(patch, before, {'a.py': ('2' * 40, '100644'), 'b.py': ('4' * 40, '100644')})

    def test_branch_names_come_from_the_issue(self):
        self.assertEqual(B.slug('github:owner/project#160'), 'issue-160')
        self.assertEqual(B.slug('docs/bugs/BUG-301-example.md'), 'bug-301-example')
        self.assertEqual(B.slug(''), 'change')


if __name__ == '__main__':
    unittest.main()
