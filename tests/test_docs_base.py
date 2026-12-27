"""The documentation check compares history with the right revision for each event."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / '.github' / 'scripts' / 'docs_base.py'
SPEC = importlib.util.spec_from_file_location('docs_base', SCRIPT)
B = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(B)
ZERO = '0' * 40


class DocsBaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = self.tmp.name
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.invalid',
                   GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.invalid')
        self.env = env
        self.git('init', '-q', '-b', 'master')
        self.fork = self.commit('first')
        self.git('checkout', '-q', '-b', 'feature')
        self.feature = self.commit('feature')
        self.git('checkout', '-q', 'master')
        self.master = self.commit('newer master')
        self.git('update-ref', 'refs/remotes/origin/master', 'master')
        self.git('checkout', '-q', 'feature')

    def git(self, *args):
        return subprocess.run(['git', '-C', self.repo, *args], check=True, env=self.env,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, message):
        self.git('commit', '-q', '--allow-empty', '-m', message)
        return self.git('rev-parse', 'HEAD')

    def base(self, event, ref='refs/heads/feature', before='', pr_base=''):
        return B.base(self.repo, event, ref, 'master', before, pr_base)

    def test_pull_request_uses_its_base(self):
        self.assertEqual(self.base('pull_request', pr_base=self.master), self.master)

    def test_push_to_default_branch_uses_the_commit_it_replaced(self):
        self.assertEqual(self.base('push', 'refs/heads/master', before=self.fork), self.fork)

    def test_push_to_other_branch_uses_the_merge_base_not_its_old_head(self):
        self.assertEqual(self.base('push', before=self.fork), self.fork)
        self.git('merge', '-q', '--no-ff', '-m', 'merge master', 'master')
        self.assertEqual(self.base('push', before=self.feature), self.master)

    def test_new_branch_push_uses_the_merge_base(self):
        self.assertEqual(self.base('push', before=ZERO), self.fork)

    def test_branch_without_shared_history_falls_back_to_old_head(self):
        self.git('checkout', '-q', '--orphan', 'lonely')
        self.commit('unrelated')
        self.assertEqual(self.base('push', 'refs/heads/lonely', before=self.feature), self.feature)

    def test_manual_run_checks_generated_documents_only(self):
        self.assertEqual(self.base('workflow_dispatch'), '')

    def test_main_prints_the_revision(self):
        self.git('merge', '-q', '--no-ff', '-m', 'merge master', 'master')
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), '--root', self.repo, '--event', 'push',
                                 '--ref', 'refs/heads/feature', '--default-branch', 'master',
                                 '--before', self.feature], check=True, capture_output=True, text=True,
                                env=self.env)
        self.assertEqual(result.stdout.strip(), self.master)


if __name__ == '__main__':
    unittest.main()
