"""After a doforme update, recover still puts back what a stopped Fix left half changed.

In a real run Fix stopped with three files edited, the owner updated doforme to get a fix for
the stop, and then `status` and `recover` both answered "Plugin changed; prepare a fresh run".
The run could not go on, which is right, but the edited files could not be put back either, so
the owner had to stash them by hand before a new run. Now status says what happened and offers
recover, and recover puts the files back and ends the session.
"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import guided_workflow as G
import test_guided_workflow as guided

UPDATED = patch('guided_workflow.policy_digest', return_value='a-newer-doforme')


class RecoverAfterUpdateTests(unittest.TestCase):
    # The guided fixture without its own tests, so they do not run twice.
    executor = guided.GuidedTests.executor
    setUp = guided.GuidedTests.setUp
    commit = guided.GuidedTests.commit
    prepare = guided.GuidedTests.prepare
    step = guided.GuidedTests.step

    def stop_fix_with_files(self):
        self.prepare(); self.step('endtoend')
        data = {'edit_paths': ['source.py', 'test_new.py'], 'test_commands': ['python3 -m unittest'], 'artifact_paths': []}
        p = G.scope(self.repo, self.issue, data, root=self.root)
        G.scope(self.repo, self.issue, data, p['digest'], self.root)
        def out_of_budget(stage, repo, prompt, config):
            if stage == 'fix':
                (repo / 'source.py').write_text('half done\n')
                (repo / 'test_new.py').write_text('half test\n')
                raise ValueError('Model stage stopped: cost cap reached; no automatic retry')
            return self.executor(stage, repo, prompt, config)
        proposal = G.run(self.repo, self.issue, 'endtoend', root=self.root)
        self.assertEqual(G.run(self.repo, self.issue, 'endtoend', proposal['digest'], self.root,
                               executor=out_of_budget)['status'], 'failed')

    def test_status_says_the_plugin_changed_and_offers_recover(self):
        self.stop_fix_with_files()
        with UPDATED:
            shown = G.show(self.repo, self.issue, self.root)
            with self.assertRaisesRegex(ValueError, 'Plugin changed'):
                G.run(self.repo, self.issue, 'endtoend', root=self.root)
        self.assertTrue(shown['plugin_changed'])
        self.assertIn('--new', shown['next_action'])
        self.assertIn('recover preview', shown['next_action'])
        self.assertTrue(shown['summary']['requires_manual_recovery'])

    def test_recover_puts_the_files_back_and_ends_the_session(self):
        self.stop_fix_with_files()
        with UPDATED:
            with self.assertRaisesRegex(ValueError, 'takes no limits'):
                G.recover(self.repo, self.issue, {'max_budget_usd': 3}, root=self.root)
            preview = G.recover(self.repo, self.issue, {}, root=self.root)
            self.assertTrue(preview['plugin_changed'])
            self.assertIn('this session ends', preview['ends_session'])
            self.assertEqual((preview['restore_from_head'], preview['delete_new_files']), (['source.py'], ['test_new.py']))
            done = G.recover(self.repo, self.issue, {}, preview['digest'], self.root)
            self.assertEqual(done['status'], 'recovered_session_ended')
            self.assertIn('--new', done['next_action'])
            self.assertEqual((self.repo / 'source.py').read_text(), 'original\n')
            self.assertFalse((self.repo / 'test_new.py').exists())
            with self.assertRaisesRegex(ValueError, 'half-changed files'):
                G.recover(self.repo, self.issue, {}, root=self.root)
            shown = G.show(self.repo, self.issue, self.root)
            self.assertFalse(shown['summary']['requires_manual_recovery'])
            self.assertIn('keeps its reports', shown['next_action'])
            with self.assertRaisesRegex(ValueError, 'Plugin changed'):
                G.run(self.repo, self.issue, 'endtoend', root=self.root)

    def test_recover_still_refuses_files_outside_the_scope(self):
        self.stop_fix_with_files()
        (self.repo / 'stray.txt').write_text('stray\n')
        with UPDATED, self.assertRaisesRegex(ValueError, 'outside the approved scope.*stray.txt'):
            G.recover(self.repo, self.issue, {}, root=self.root)

    def test_without_an_update_recover_reruns_in_the_same_session_as_before(self):
        self.stop_fix_with_files()
        preview = G.recover(self.repo, self.issue, {}, root=self.root)
        self.assertNotIn('plugin_changed', preview)
        self.assertIn('endtoend runs Fix again', G.recover(self.repo, self.issue, {}, preview['digest'], self.root)['next_action'])


if __name__ == '__main__':
    unittest.main()
