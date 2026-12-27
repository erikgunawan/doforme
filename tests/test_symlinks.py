"""Tracked symlinks that stay inside the repository pass the snapshot; every other symlink stops it."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import publish_pr as PUB
import repo_policy as P
import test_workflow as fixtures

WF = fixtures.WF


def commit(repo, message='links'):
    subprocess.run(['git', 'add', '-A'], cwd=repo, check=True)
    subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                    'commit', '-qm', message], cwd=repo, check=True)


class TrackedSymlinkTests(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor
    run_pipeline = fixtures.WorkflowTests.run_pipeline

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)

    def link(self, target, name, track=True):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.symlink(target, path, target_is_directory=(path.parent / target).is_dir())
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        if track:
            commit(self.repo)
        return path

    def index_blob(self, name):
        return WF.git(self.repo, 'ls-files', '-s', '--', name).split()[1]

    def test_a_tracked_link_to_a_file_is_recorded_by_its_target(self):
        (self.repo / 'CLAUDE.md').write_text('rules\n')
        self.link('CLAUDE.md', 'AGENTS.md')
        files = WF.snapshot(self.repo)
        self.assertTrue(files['AGENTS.md']['symlink'])
        self.assertEqual(files['AGENTS.md']['git_blob_sha1'], self.index_blob('AGENTS.md'))
        self.assertEqual(files['CLAUDE.md']['git_blob_sha1'], self.index_blob('CLAUDE.md'))
        self.assertNotIn('symlink', files['CLAUDE.md'])

    def test_links_in_subfolders_upward_and_to_folders_are_recorded_and_not_walked(self):
        (self.repo / 'shared/docs').mkdir(parents=True)
        (self.repo / 'shared/docs/guide.md').write_text('guide\n')
        self.link('../shared/docs', 'app/docs')
        self.link('../../source.py', 'app/nested/source.py')
        files = WF.snapshot(self.repo)
        self.assertTrue(files['app/docs']['symlink'])
        self.assertTrue(files['app/nested/source.py']['symlink'])
        self.assertIn('shared/docs/guide.md', files)
        self.assertNotIn('app/docs/guide.md', files)

    def test_a_chain_of_tracked_links_inside_the_repository_passes(self):
        (self.repo / 'CLAUDE.md').write_text('rules\n')
        self.link('CLAUDE.md', 'AGENTS.md', track=False)
        self.link('AGENTS.md', 'GEMINI.md')
        self.assertTrue(WF.snapshot(self.repo)['GEMINI.md']['symlink'])

    def test_a_dangling_tracked_link_inside_the_repository_passes(self):
        self.link('build/latest.txt', 'latest.txt')
        self.assertTrue(WF.snapshot(self.repo)['latest.txt']['symlink'])

    def test_an_untracked_link_is_still_refused(self):
        self.link('source.py', 'alias.py', track=False)
        with self.assertRaisesRegex(ValueError, 'Symlink in target: alias.py; use an isolated regular-file checkout'):
            WF.snapshot(self.repo)

    def test_a_link_that_is_tracked_as_a_file_is_refused(self):
        (self.repo / 'notes.md').write_text('notes\n')
        commit(self.repo)
        (self.repo / 'notes.md').unlink()
        self.link('source.py', 'notes.md', track=False)
        with self.assertRaisesRegex(ValueError, 'Symlink in target: notes.md'):
            WF.snapshot(self.repo)

    def test_absolute_targets_are_refused_even_inside_the_repository(self):
        self.link(str(self.repo / 'source.py'), 'alias.py')
        with self.assertRaisesRegex(ValueError, 'points to an absolute path: alias.py -> '):
            WF.snapshot(self.repo)

    def test_targets_outside_the_repository_are_refused(self):
        (self.base / 'outside.txt').write_text('secret\n')
        (self.base / 'outside').mkdir()
        for target, name in (('../outside.txt', 'up.txt'), ('sub/../../outside.txt', 'hidden.txt'),
                             ('../outside', 'folder')):
            with self.subTest(target=target):
                path = self.link(target, name)
                with self.assertRaisesRegex(ValueError, 'points outside the repository: ' + name):
                    WF.snapshot(self.repo)
                path.unlink()
                commit(self.repo, 'drop ' + name)

    def test_a_link_through_an_escaping_link_is_refused(self):
        (self.base / 'outside').mkdir()
        (self.base / 'outside/file.txt').write_text('secret\n')
        self.link('../outside', 'away', track=False)
        self.link('away/file.txt', 'inner.txt')
        with self.assertRaisesRegex(ValueError, 'points outside the repository'):
            WF.snapshot(self.repo)

    def test_links_to_the_root_git_metadata_or_credentials_are_refused(self):
        (self.repo / '.env').write_text('TOKEN=x\n')
        commit(self.repo)
        for target, name, message in (('.', 'self', 'repository root'),
                                      ('.git/config', 'config', 'Git metadata or a credential'),
                                      ('.git', 'meta', 'Git metadata or a credential'),
                                      ('.env', 'settings', 'Git metadata or a credential')):
            with self.subTest(target=target):
                path = self.link(target, name)
                with self.assertRaisesRegex(ValueError, message):
                    WF.snapshot(self.repo)
                path.unlink()
                commit(self.repo, 'drop ' + name)

    def test_retargeting_a_link_is_a_change(self):
        (self.repo / 'CLAUDE.md').write_text('rules\n')
        path = self.link('CLAUDE.md', 'AGENTS.md')
        before = WF.snapshot(self.repo)
        path.unlink()
        os.symlink('source.py', path)
        self.assertEqual(WF.changed(before, WF.snapshot(self.repo)), {'AGENTS.md'})

    def test_a_run_passes_with_a_tracked_link_and_stops_when_a_stage_retargets_it(self):
        (self.repo / 'CLAUDE.md').write_text('rules\n')
        path = self.link('CLAUDE.md', 'AGENTS.md')
        self.assertEqual(self.run_pipeline(allow_fix=True, allow_execution=True)['status'], 'complete')

        def retarget(stage, repo, prompt, config):
            if stage == 'fix':
                path.unlink()
                os.symlink('requirements.md', path)
            return self.executor(stage, repo, prompt, config)
        self.base.joinpath('output').rename(self.base / 'first-output')
        result = self.run_pipeline(retarget, allow_fix=True, allow_execution=True)
        self.assertEqual((result['status'], result['stopped_stage']), ('failed', 'fix'))
        self.assertIn('AGENTS.md', result['reason'])

    def test_edit_scope_still_refuses_a_path_through_a_link(self):
        (self.repo / 'CLAUDE.md').write_text('rules\n')
        self.link('CLAUDE.md', 'AGENTS.md')
        with self.assertRaisesRegex(ValueError, 'Symlink path: AGENTS.md'):
            P.safe_path(self.repo, 'AGENTS.md')

    def test_publication_compares_a_link_as_git_records_it(self):
        (self.repo / 'CLAUDE.md').write_text('rules\n')
        self.link('CLAUDE.md', 'AGENTS.md')
        tree = {}
        for line in WF.git(self.repo, 'ls-tree', '-r', '-z', 'HEAD').split('\0'):
            if line:
                metadata, name = line.split('\t', 1)
                mode, _, sha = metadata.split()
                tree[name] = {'sha': sha, 'mode': mode}
        self.assertEqual(tree['AGENTS.md']['mode'], '120000')
        self.assertEqual(PUB.tested_workspace({'workspace': WF.snapshot(self.repo)}), tree)

        class Client:
            def request(self, method, endpoint):
                return {'truncated': False, 'tree': [{'path': name, 'type': 'blob', **entry}
                                                     for name, entry in tree.items()]}
        self.assertEqual(PUB.remote_tree(Client(), 'example/project', 'a' * 40), tree)


if __name__ == '__main__':
    unittest.main()
