"""The release tag names the plugin version on master and the merge that brought it."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('release_tag', ROOT / '.github' / 'scripts' / 'release_tag.py')
T = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(T)


class ReleaseTagTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.invalid',
                   GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.invalid')
        self.env = env
        self.git('init', '-q', '-b', 'master')
        self.write_version('0.1.0')
        self.commit('first')

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(['git', '-C', self.repo, *args], check=True, env=self.env,
                              capture_output=True, text=True).stdout.strip()

    def write_version(self, version, description='plugin'):
        path = Path(self.repo, '.claude-plugin', 'plugin.json')
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps({'name': 'x', 'version': version, 'description': description}))

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)
        return self.git('rev-parse', 'HEAD')

    def merge(self, branch, change):
        self.git('checkout', '-q', '-b', branch)
        change()
        self.commit(branch)
        self.git('checkout', '-q', 'master')
        self.git('merge', '-q', '--no-ff', '-m', 'merge ' + branch, branch)
        return self.git('rev-parse', 'HEAD')

    def release(self):
        return T.release(self.repo, 'HEAD')

    def test_tags_the_merge_that_raised_the_version(self):
        bump = self.merge('bump', lambda: self.write_version('0.2.0'))
        self.assertEqual(self.release(), ('v0.2.0', bump))

    def test_later_merges_that_keep_the_version_do_not_move_the_tag(self):
        bump = self.merge('bump', lambda: self.write_version('0.2.0'))
        self.merge('docs', lambda: Path(self.repo, 'README.md').write_text('docs'))
        self.merge('wording', lambda: self.write_version('0.2.0', 'new wording'))
        self.assertEqual(self.release(), ('v0.2.0', bump))

    def test_commits_on_a_merged_branch_are_not_chosen(self):
        self.git('checkout', '-q', '-b', 'feature')
        self.write_version('0.2.0')
        self.commit('raise on branch')
        Path(self.repo, 'README.md').write_text('more')
        self.commit('more on branch')
        self.git('checkout', '-q', 'master')
        self.git('merge', '-q', '--no-ff', '-m', 'merge feature', 'feature')
        self.assertEqual(self.release(), ('v0.2.0', self.git('rev-parse', 'HEAD')))

    def test_a_version_that_returns_starts_again_after_the_change(self):
        self.merge('up', lambda: self.write_version('0.2.0'))
        back = self.merge('back', lambda: self.write_version('0.1.0'))
        self.assertEqual(self.release(), ('v0.1.0', back))

    def test_a_version_that_is_not_x_y_z_is_refused(self):
        self.merge('odd', lambda: self.write_version('0.2'))
        with self.assertRaises(ValueError):
            self.release()
        with patch('sys.stderr'):
            self.assertEqual(T.main(['--root', self.repo]), 1)

    def test_main_prints_lines_for_github_output(self):
        bump = self.merge('bump', lambda: self.write_version('0.2.0'))
        result = subprocess.run([sys.executable, '-B', str(ROOT / '.github' / 'scripts' / 'release_tag.py'),
                                 '--root', self.repo], check=True, capture_output=True, text=True,
                                env=self.env)
        self.assertEqual(result.stdout.splitlines(), ['tag=v0.2.0', f'sha={bump}'])


if __name__ == '__main__':
    unittest.main()
