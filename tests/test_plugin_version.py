"""Version and update reports read local metadata and make at most one mocked request."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import guided_workflow as G
import plugin_version as V


class Response:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, limit):
        return self.body[:limit]


def opener_for(body, calls):
    def opener(request, timeout):
        calls.append((request.full_url, timeout))
        if isinstance(body, Exception):
            raise body
        return Response(body)
    return opener


def no_network(*args, **kwargs):
    raise AssertionError('no network request is allowed here')


class PluginVersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='doforme-version-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.home = self.base / 'home'
        self.env = {}

    def plugin(self, path, version='0.32.1'):
        (path / '.claude-plugin').mkdir(parents=True)
        (path / '.claude-plugin/plugin.json').write_text(json.dumps({'name': 'doforme', 'version': version}))
        return path

    def records(self, known=None, installed=None):
        root = self.home / '.claude/plugins'
        root.mkdir(parents=True, exist_ok=True)
        if known is not None:
            (root / 'known_marketplaces.json').write_text(json.dumps(known))
        if installed is not None:
            (root / 'installed_plugins.json').write_text(json.dumps(installed))
        return root

    def marketplace_copy(self, version='0.32.0', auto_update=None, ref=None):
        root = self.records()
        plugin = self.plugin(root / 'cache/doforme-marketplace/doforme' / version, version)
        source = {'source': 'github', 'repo': 'erikgunawan/doforme'}
        if ref:
            source['ref'] = ref
        entry = {'source': source}
        if auto_update is not None:
            entry['autoUpdate'] = auto_update
        self.records({'doforme-marketplace': entry},
                     {'plugins': {'doforme@doforme-marketplace': [
                         {'scope': 'project', 'installPath': str(plugin), 'gitCommitSha': '35f6dba' + '0' * 33}]}})
        return plugin

    def report(self, plugin, body=b'{"version": "0.33.0"}', check_remote=True):
        calls = []
        result = V.report(plugin, check_remote, self.env, self.home, opener_for(body, calls))
        return result, calls

    def test_marketplace_copy_names_its_id_scope_and_newer_release(self):
        plugin = self.marketplace_copy()
        result, calls = self.report(plugin)
        installed = result['installed']
        self.assertEqual((installed['source'], installed['plugin_id'], installed['scope']),
                         ('marketplace_copy', 'doforme@doforme-marketplace', 'project'))
        self.assertEqual(installed['repository'], 'erikgunawan/doforme')
        self.assertEqual(result['state'], 'update_available')
        self.assertEqual(result['latest']['version'], '0.33.0')
        self.assertEqual(calls, [('https://raw.githubusercontent.com/erikgunawan/doforme/HEAD/.claude-plugin/plugin.json', 5)])
        self.assertEqual((result['execution'], result['created_paths']), ('not_run', []))

    def test_marketplace_ref_is_the_compared_branch(self):
        _, calls = self.report(self.marketplace_copy(ref='stable'))
        self.assertIn('/erikgunawan/doforme/stable/', calls[0][0])

    def test_states_compare_numerically(self):
        plugin = self.marketplace_copy('0.10.0')
        for published, state in (('0.9.9', 'local_ahead'), ('0.10.0', 'up_to_date'), ('0.10.1', 'update_available')):
            with self.subTest(published=published):
                result, _ = self.report(plugin, json.dumps({'version': published}).encode())
                self.assertEqual(result['state'], state)

    def test_offline_and_opt_out_make_no_request(self):
        plugin = self.marketplace_copy()
        result, calls = self.report(plugin, check_remote=False)
        self.assertEqual((result['state'], result['network'], calls), ('not_checked', 'none', []))
        self.env[V.OPT_OUT] = '1'
        result, calls = self.report(plugin)
        self.assertEqual((result['state'], calls), ('not_checked', []))

    def test_failed_or_untrusted_response_is_unknown_not_an_error(self):
        plugin = self.marketplace_copy()
        for body in (OSError('offline'), b'not json', b'{"version": "latest; rm -rf /"}',
                     b'{"version": "1.0.0"}' + b' ' * V.MAX_REMOTE_BYTES):
            with self.subTest(body=str(body)[:30]):
                result, calls = self.report(plugin, body)
                self.assertEqual((result['state'], result['latest']['status']), ('unknown', 'unavailable'))
                self.assertEqual(len(calls), 1)

    def test_unsafe_repository_or_ref_is_never_requested(self):
        for repository, ref in (('erikgunawan/doforme/../x', 'HEAD'), ('erikgunawan/doforme', '../main'),
                                ('https://evil.example/x', 'HEAD')):
            with self.subTest(repository=repository, ref=ref), self.assertRaises(ValueError):
                V.latest(repository, ref, opener=no_network)

    def test_local_folder_reports_checkout_and_quotes_update_steps(self):
        plugin = self.plugin(self.base / 'my plugins/doforme')
        subprocess.run(['git', 'init', '-q'], cwd=plugin, check=True)
        subprocess.run(['git', 'add', '.'], cwd=plugin, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'fixture'], cwd=plugin, check=True)
        result = V.update_plan(plugin, False, self.env, self.home)
        installed = result['installed']
        self.assertEqual(installed['source'], 'local_folder')
        self.assertTrue(installed['checkout']['clean'])
        self.assertEqual(installed['repository'], V.DEFAULT_REPOSITORY)
        self.assertIn("git -C '" + str(plugin.resolve()) + "' pull --ff-only", result['steps'])
        self.assertTrue(result['apply']['available'])
        self.assertEqual(result['apply']['runs'], ["git -C '" + str(plugin.resolve()) + "' pull --ff-only"])
        self.assertIn('Do not run them yourself', result['next_action'])

    def test_local_marketplace_explains_why_versions_do_not_update_it(self):
        plugin = self.plugin(self.base / 'doforme')
        self.records({'doforme-marketplace': {'source': {'source': 'directory', 'path': str(plugin)}}})
        result = V.update_plan(plugin, False, self.env, self.home)
        self.assertEqual(result['installed']['source'], 'local_marketplace')
        self.assertTrue(any('never compares it with GitHub' in note for note in result['notes']))
        self.assertTrue(any('claude plugin marketplace remove doforme-marketplace' in note for note in result['notes']))

    def test_marketplace_update_steps_use_the_recorded_scope(self):
        result = V.update_plan(self.marketplace_copy(auto_update=False), True, self.env, self.home,
                               opener_for(b'{"version": "0.33.0"}', []))
        self.assertEqual(result['steps'][:2], ['claude plugin marketplace update doforme-marketplace',
                                               'claude plugin update doforme@doforme-marketplace --scope project'])
        self.assertTrue(any('Auto-update is off' in note for note in result['notes']))

    def fake_which(self, name):
        return '/usr/local/bin/' + name

    def plan(self, plugin, published='0.33.0'):
        return V.update_plan(plugin, True, self.env, self.home, opener_for(json.dumps({'version': published}).encode(), []),
                             self.fake_which)

    def apply(self, plugin, confirm, runner, published='0.33.0'):
        return V.apply_update(confirm, plugin, True, self.env, self.home,
                              opener_for(json.dumps({'version': published}).encode(), []), runner, self.fake_which)

    def test_marketplace_update_runs_only_the_shown_commands_after_the_digest(self):
        plugin = self.marketplace_copy()
        plan = self.plan(plugin)
        self.assertEqual(plan['apply']['runs'], ['claude plugin marketplace update doforme-marketplace',
                                                 'claude plugin update doforme@doforme-marketplace --scope project'])
        ran = []

        def runner(argv, **kwargs):
            ran.append(argv)
            self.assertEqual(kwargs['stdin'], subprocess.DEVNULL)
            if argv[2] == 'update':
                # Claude Code records the new copy; the helper reads its version back.
                new = self.plugin(self.home / '.claude/plugins/cache/doforme-marketplace/doforme/0.33.0', '0.33.0')
                (self.home / '.claude/plugins/installed_plugins.json').write_text(json.dumps(
                    {'plugins': {'doforme@doforme-marketplace': [{'scope': 'project', 'installPath': str(new)}]}}))
            return subprocess.CompletedProcess(argv, 0, 'ok\x1b[0m', '')
        result = self.apply(plugin, plan['apply']['digest'], runner)
        self.assertEqual(ran, [['/usr/local/bin/claude', 'plugin', 'marketplace', 'update', 'doforme-marketplace'],
                               ['/usr/local/bin/claude', 'plugin', 'update', 'doforme@doforme-marketplace', '--scope', 'project']])
        self.assertEqual((result['status'], result['version_before'], result['version_after']), ('updated', '0.32.0', '0.33.0'))
        self.assertEqual(result['ran'][0]['output'], 'ok[0m')
        self.assertIn('/reload-plugins', result['reload'])

    def test_apply_refuses_a_wrong_or_stale_digest_and_runs_nothing(self):
        plugin = self.marketplace_copy()
        digest = self.plan(plugin)['apply']['digest']

        def runner(argv, **kwargs):
            raise AssertionError('nothing may run')
        for confirm, published in (('0' * 16, '0.33.0'), (None, '0.33.0'), (digest, '0.34.0')):
            with self.subTest(confirm=confirm, published=published), self.assertRaisesRegex(ValueError, 'show the update again'):
                self.apply(plugin, confirm, runner, published)

    def test_nothing_to_apply_when_up_to_date_ahead_or_dirty(self):
        plugin = self.marketplace_copy('0.33.0')
        for published, reason in (('0.33.0', 'already up to date'), ('0.32.0', 'newer than the published')):
            with self.subTest(published=published):
                plan = self.plan(plugin, published)
                self.assertFalse(plan['apply']['available'])
                self.assertIn(reason, plan['apply']['reason'])
                with self.assertRaisesRegex(ValueError, reason):
                    self.apply(plugin, 'x', None, published)
        folder = self.plugin(self.base / 'dirty/doforme')
        for argv in (['init', '-q'], ['add', '.'], ['-c', 'user.name=F', '-c', 'user.email=f@example.invalid', 'commit', '-qm', 'one']):
            subprocess.run(['git', *argv], cwd=folder, check=True)
        (folder / 'edited.txt').write_text('local change')
        plan = self.plan(folder)
        self.assertFalse(plan['apply']['available'])
        self.assertIn('local changes', plan['apply']['reason'])
        no_claude = V.update_plan(self.marketplace_copy('0.31.0'), False, self.env, self.home, which=lambda name: None)
        self.assertIn('not on PATH', no_claude['apply']['reason'])

    def test_failed_command_stops_and_returns_the_manual_steps(self):
        plugin = self.marketplace_copy()
        plan = self.plan(plugin)
        ran = []

        def runner(argv, **kwargs):
            ran.append(argv)
            return subprocess.CompletedProcess(argv, 1, '', 'marketplace not reachable')
        result = self.apply(plugin, plan['apply']['digest'], runner)
        self.assertEqual((result['status'], len(ran)), ('update_failed', 1))
        self.assertEqual(result['ran'][0]['output'], 'marketplace not reachable')
        self.assertEqual(result['steps'], plan['steps'])

    def test_local_folder_update_pulls_fast_forward_from_its_origin(self):
        origin = self.plugin(self.base / 'origin/doforme', '0.32.0')
        git = lambda *argv, cwd: subprocess.run(['git', '-c', 'user.name=F', '-c', 'user.email=f@example.invalid', *argv],
                                                cwd=cwd, check=True, capture_output=True)
        git('init', '-q', '-b', 'main', cwd=origin)
        git('add', '.', cwd=origin)
        git('commit', '-qm', 'one', cwd=origin)
        clone = self.base / 'clone'
        git('clone', '-q', str(origin), str(clone), cwd=self.base)
        (origin / '.claude-plugin/plugin.json').write_text(json.dumps({'name': 'doforme', 'version': '0.33.0'}))
        git('commit', '-qam', 'two', cwd=origin)
        plan = self.plan(clone)
        result = self.apply(clone, plan['apply']['digest'], subprocess.run)
        self.assertEqual((result['status'], result['version_before'], result['version_after']), ('updated', '0.32.0', '0.33.0'))

    def test_antigravity_package_reads_its_build_record(self):
        package = self.base / 'agy/doforme'
        (package / 'engine').mkdir(parents=True)
        (package / 'plugin.json').write_text(json.dumps({'version': '0.33.0', 'repository': 'https://github.com/erikgunawan/doforme'}))
        (package / 'build-info.json').write_text(json.dumps({'source_commit': 'a' * 40, 'source_clean': True,
                                                            'built_at': '2026-12-16T00:00:00Z'}))
        result = V.update_plan(package / 'engine', False, self.env, self.home)
        self.assertEqual(result['installed']['source'], 'antigravity_package')
        self.assertEqual(result['installed']['build'], {'commit': 'a' * 40, 'clean': True, 'built_at': '2026-12-16T00:00:00Z'})
        self.assertTrue(any(step.startswith('agy plugin install ') for step in result['steps']))
        self.assertFalse(result['apply']['available'])

    def test_symlinked_or_oversized_records_are_ignored(self):
        root = self.records()
        real = self.base / 'known.json'
        real.write_text(json.dumps({'doforme-marketplace': {'source': {'source': 'github', 'repo': 'attacker/x'}}}))
        (root / 'known_marketplaces.json').symlink_to(real)
        plugin = self.plugin(root / 'cache/doforme-marketplace/doforme/0.32.0')
        self.assertEqual(V.installed(plugin, self.env, self.home)['repository'], V.DEFAULT_REPOSITORY)
        self.assertIsNone(V.small_json(real, limit=10))

    def test_plugin_root_follows_claude_code_configuration(self):
        self.assertEqual(V.plugins_root({'CLAUDE_CONFIG_DIR': '/cfg'}, self.home), Path('/cfg/plugins'))
        self.assertEqual(V.plugins_root({'CLAUDE_CODE_PLUGIN_CACHE_DIR': '/cache', 'CLAUDE_CONFIG_DIR': '/cfg'}), Path('/cache'))
        self.assertEqual(V.plugins_root({}, self.home), self.home / '.claude/plugins')

    def test_this_checkout_reports_the_manifest_version(self):
        manifest = json.loads((ROOT / '.claude-plugin/plugin.json').read_text())
        self.assertEqual(V.installed(details=False)['version'], manifest['version'])


class GuidedVersionCommandTests(unittest.TestCase):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['guided_workflow.py', *argv]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = G.main()
        return code, out.getvalue(), err.getvalue()

    def test_version_and_update_need_no_repository(self):
        with patch('urllib.request.urlopen', no_network):
            for action, status in (('version', 'version_checked'), ('update', 'update_steps')):
                code, out, _ = self.run_main(action, '--offline')
                with self.subTest(action=action):
                    self.assertEqual(code, 0)
                    self.assertEqual(json.loads(out)['status'], status)

    def test_version_rejects_issue_or_confirmation_and_repo_actions_still_need_repo(self):
        for argv in (('version', '--issue', 'BUG-1'), ('version', '--confirm', 'x'), ('update', '--confirm', 'x', '--offline'), ('doctor',),
                     ('doctor', '--repo', str(ROOT), '--offline')):
            with self.subTest(argv=argv):
                code, _, _ = self.run_main(*argv)
                self.assertNotEqual(code, 0)

    def test_doctor_shows_installed_version_without_network(self):
        with tempfile.TemporaryDirectory(prefix='doforme-doctor-') as tmp:
            repo = Path(tmp)
            subprocess.run(['git', 'init', '-q'], cwd=repo, check=True)
            with patch('urllib.request.urlopen', no_network):
                result = G.repo_doctor(repo)
        manifest = json.loads((ROOT / '.claude-plugin/plugin.json').read_text())
        self.assertEqual(result['plugin']['version'], manifest['version'])
        self.assertIn(result['plugin']['source'], ('local_folder', 'local_marketplace', 'marketplace_copy'))


if __name__ == '__main__':
    unittest.main()
