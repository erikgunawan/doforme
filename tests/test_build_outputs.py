"""Build output folders (Gradle, SwiftPM, Xcode) are skipped only when the committed profile names them."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import guided_workflow as G
import init_repo
import repo_policy as P
import repo_profile as RP
import test_workflow as fixtures

WF = fixtures.WF


class BuildOutputPolicyTests(unittest.TestCase):
    def test_names_and_relative_paths_are_accepted(self):
        entries = ['build', '.gradle', '.kotlin', '.build', '.swiftpm', 'DerivedData', 'app/build', 'target']
        self.assertEqual(P.build_outputs_checked(entries), entries)

    def test_escaping_glob_protected_and_secret_entries_are_refused(self):
        for entry in ('', '.', '..', '../build', '/tmp/build', 'build/', 'a//b', '**/build', 'bu*ld',
                      '.git', 'app/.git', '.doforme', '.DOFORME', '.env', '.ssh', 'BUILD~1', 'out put', 3):
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, 'Invalid build output folder'):
                P.build_outputs_checked([entry])
        for value in ('build', ['build', 'build'], ['f%d' % n for n in range(21)]):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'at most 20 distinct'):
                P.build_outputs_checked(value)

    def test_a_name_matches_at_any_depth_and_a_path_matches_only_itself(self):
        self.assertTrue(P.build_output_match('build', ['build']))
        self.assertTrue(P.build_output_match('library/build', ['build']))
        self.assertFalse(P.build_output_match('buildSrc', ['build']))
        self.assertTrue(P.build_output_match('app/build', ['app/build']))
        self.assertFalse(P.build_output_match('lib/build', ['app/build']))
        self.assertFalse(P.build_output_match('build', ['app/build']))


class Fixture(unittest.TestCase):
    executor = fixtures.WorkflowTests.executor
    run_pipeline = fixtures.WorkflowTests.run_pipeline

    def setUp(self):
        fixtures.WorkflowTests.setUp(self)


class BuildOutputWorkflowTests(Fixture):
    def commit_profile(self, entries):
        folder = self.repo / '.doforme'
        folder.mkdir(exist_ok=True)
        (folder / 'repository.json').write_text(json.dumps({'profile_version': 1, 'build_output_dirs': entries}))
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'profile'], cwd=self.repo, check=True)

    def building_executor(self, *paths):
        def executor(stage, repo, prompt, config):
            if stage in ('fix', 'test'):
                for name in paths:
                    path = Path(repo) / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(stage + ' output\n')
            return self.executor(stage, repo, prompt, config)
        return executor

    def run_build(self, *paths):
        return self.run_pipeline(self.building_executor(*paths), allow_fix=True, allow_execution=True)

    def test_build_files_stop_fix_without_a_committed_profile(self):
        result = self.run_build('library/build/test-results/report.xml')
        self.assertEqual((result['status'], result['stopped_stage']), ('failed', 'fix'))

    def test_gradle_and_swiftpm_outputs_pass_when_the_committed_profile_names_them(self):
        self.commit_profile(['build', '.gradle', '.build'])
        result = self.run_build('library/build/test-results/report.xml', 'build/tmp/x.bin',
                                '.gradle/8.10/checksums.lock', '.build/debug/Tests.swiftmodule')
        self.assertEqual(result['status'], 'complete')

    def test_source_changes_are_still_caught_beside_build_outputs(self):
        self.commit_profile(['build'])
        result = self.run_build('build/out.txt', 'other.py')
        self.assertEqual((result['status'], result['stopped_stage']), ('failed', 'fix'))

    def test_a_profile_only_in_the_working_tree_skips_nothing(self):
        self.commit_profile([])
        (self.repo / '.doforme/repository.json').write_text(json.dumps({'profile_version': 1, 'build_output_dirs': ['build']}))
        self.assertIn('.doforme/repository.json', WF.snapshot(self.repo))
        (self.repo / 'build').mkdir()
        (self.repo / 'build/out.txt').write_text('x')
        self.assertIn('build/out.txt', WF.snapshot(self.repo))

    def test_a_named_folder_with_tracked_files_is_refused(self):
        (self.repo / 'src/build').mkdir(parents=True)
        (self.repo / 'src/build/Builder.kt').write_text('class Builder\n')
        self.commit_profile(['build'])
        with self.assertRaisesRegex(ValueError, 'tracked files: src/build'):
            WF.snapshot(self.repo)

    def test_a_symlinked_build_folder_is_still_refused(self):
        self.commit_profile(['build'])
        try:
            os.symlink(self.base, self.repo / 'build')
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        with self.assertRaisesRegex(ValueError, 'Symlink in target'):
            WF.snapshot(self.repo)

    def test_a_symlink_in_an_unlisted_build_folder_names_the_path_and_the_fix(self):
        with open(self.repo / '.git/info/exclude', 'a') as stream:
            stream.write('.build/\n')
        (self.repo / '.build/arm64').mkdir(parents=True)
        try:
            os.symlink('arm64', self.repo / '.build/debug')
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        with self.assertRaisesRegex(ValueError, r'Symlink in target: \.build/debug; \.build looks like build output: '
                                                r'add "\.build" to build_output_dirs'):
            WF.snapshot(self.repo)
        (self.repo / '.doforme').mkdir(exist_ok=True)
        (self.repo / '.doforme/repository.json').write_text(json.dumps({'profile_version': 1,
                                                                        'build_output_dirs': ['.build']}))
        with self.assertRaisesRegex(ValueError, 'is in build_output_dirs .* but that file is not committed yet'):
            WF.snapshot(self.repo)
        self.commit_profile(['.build'])
        self.assertNotIn('.build/arm64', WF.snapshot(self.repo))

    def test_a_symlink_outside_build_folders_keeps_the_isolated_checkout_advice(self):
        try:
            os.symlink('other.py', self.repo / 'alias.py')
        except (OSError, NotImplementedError):
            self.skipTest('symlinks unavailable')
        with self.assertRaisesRegex(ValueError, 'Symlink in target: alias.py; use an isolated regular-file checkout'):
            WF.snapshot(self.repo)

    def test_a_full_snapshot_names_its_largest_folders(self):
        (self.repo / 'node_modules/pkg').mkdir(parents=True)
        for number in range(30):
            (self.repo / 'node_modules/pkg' / ('f%d.js' % number)).write_text('x')
        message = WF.size_message(self.repo, ['node_modules/pkg/f1.js', 'node_modules/pkg/f2.js', 'a.py'],
                                  {'node_modules': 2_500_000, '.': 10}, [])
        self.assertIn('largest folders so far: node_modules (2 files, 2 MB), . (1 files, 0 MB)', message)
        self.assertIn('add "node_modules" to build_output_dirs', message)

    def test_an_invalid_committed_entry_stops_with_a_clear_reason(self):
        self.commit_profile(['../outside'])
        with self.assertRaisesRegex(ValueError, 'Invalid build output folder'):
            WF.snapshot(self.repo)


class BuildOutputProfileTests(Fixture):
    def test_profile_accepts_reviewed_folders_and_refuses_bad_ones(self):
        profile = {'profile_version': 1, 'requirements': ['requirements.md'], 'build_output_dirs': ['build']}
        self.assertNotIn('build_output_dirs', RP.profile_checked(self.repo, profile))
        with self.assertRaisesRegex(ValueError, 'Invalid build output folder'):
            RP.profile_checked(self.repo, {**profile, 'build_output_dirs': ['.git']})

    def test_setup_preview_carries_build_output_folders(self):
        data = {'requirements_text': 'R1 synthetic', 'test_commands': ['./gradlew test --offline --no-daemon'],
                'test_runners': ['./gradlew'], 'build_output_dirs': ['build', '.gradle', '.kotlin']}
        with self.assertRaisesRegex(ValueError, 'needs --rerun right after the test task'):
            G.setup(self.repo, data)
        data['test_commands'] = ['./gradlew test --rerun --offline --no-daemon']
        proposal = G.setup(self.repo, data)
        self.assertEqual(proposal['profile']['build_output_dirs'], ['build', '.gradle', '.kotlin'])
        self.assertNotIn('notes', proposal)
        with self.assertRaisesRegex(ValueError, 'Invalid build output folder'):
            G.setup(self.repo, {**data, 'build_output_dirs': ['src/../..']})

    def test_inspection_suggests_runners_and_folders_for_mobile_builds(self):
        (self.repo / 'settings.gradle.kts').write_text('rootProject.name = "lib"\n')
        (self.repo / 'gradlew').write_text('#!/bin/sh\n')
        (self.repo / 'Package.swift').write_text('// swift-tools-version:5.9\n')
        (self.repo / 'Demo.xcodeproj').mkdir()
        hints = {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}
        self.assertEqual(hints['gradle']['runners'], ['./gradlew'])
        self.assertIn('.gradle', hints['gradle']['build_output_dirs'])
        self.assertEqual(hints['swift']['build_output_dirs'], ['.build', '.swiftpm'])
        self.assertIn('-derivedDataPath DerivedData', hints['xcode']['example'])
        for hint in hints.values():
            P.build_outputs_checked(hint['build_output_dirs'])
            for runner in hint['runners']:
                P.runner_checked(runner)

    def test_inspection_suggests_the_api_check_when_dumps_are_tracked(self):
        (self.repo / 'settings.gradle.kts').write_text('rootProject.name = "lib"\n')
        (self.repo / 'gradlew').write_text('#!/bin/sh\n')
        for name in ('lib/api/lib.klib.api', 'lib/api/android/lib.api'):
            (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / name).write_text('public final class Lib\n')
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'dumps'], cwd=self.repo, check=True, capture_output=True)
        hint = {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}['gradle']
        self.assertEqual(hint['api_dumps'], ['lib/api/android/lib.api', 'lib/api/lib.klib.api'])
        self.assertEqual(hint['api_check'], './gradlew :lib:apiCheck --rerun --offline --no-daemon')
        # Offline commands fail on an empty cache, so the hint names the online run that fills it first.
        self.assertEqual(hint['warm_up'], ['./gradlew test --rerun --no-daemon', './gradlew :lib:apiCheck --rerun --no-daemon'])
        self.assertIn('Run each warm_up command once with network access', hint['notes'][-1])
        self.assertEqual(hint['max_budget_usd'], 3.0)
        P.rerun_checked([hint['api_check']])

    def test_inspection_leaves_out_a_suggested_folder_that_holds_tracked_files(self):
        (self.repo / 'Package.swift').write_text('// swift-tools-version:6.0\n')
        workspace = self.repo / '.swiftpm' / 'xcode'
        workspace.mkdir(parents=True)
        (workspace / 'contents.xcworkspacedata').write_text('<Workspace/>\n')
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'package'], cwd=self.repo, check=True, capture_output=True)
        hints = {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}
        self.assertEqual(hints['swift']['build_output_dirs'], ['.build'])
        self.assertEqual(hints['swift']['tracked_dirs_left_out'], ['.swiftpm'])

    def test_inspection_suggests_runners_and_folders_for_other_stacks(self):
        (self.repo / 'go.mod').write_text('module example.com/lib\n\ngo 1.21\n')
        (self.repo / 'pyproject.toml').write_text('[project]\nname = "lib"\n')
        (self.repo / '.venv/bin').mkdir(parents=True)
        (self.repo / '.venv/bin/python').write_text('')
        (self.repo / 'package.json').write_text('{"devDependencies": {"vitest": "^3"}}\n')
        (self.repo / 'pubspec.yaml').write_text('name: app\ndependencies:\n  flutter:\n    sdk: flutter\n')
        hints = {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}
        self.assertEqual((hints['go']['runners'], hints['go']['build_output_dirs']), (['go test'], []))
        self.assertEqual(hints['python']['build_output_dirs'], ['__pycache__', '.pytest_cache', '.venv'])
        self.assertEqual(hints['python']['runners'], ['.venv/bin/python -m pytest'])
        self.assertEqual(hints['node']['runners'], ['./node_modules/.bin/vitest'])
        self.assertIn('node_modules', hints['node']['build_output_dirs'])
        self.assertIn('npx are refused', hints['node']['notes'][0])
        self.assertEqual(hints['flutter']['build_output_dirs'], ['.dart_tool', 'build'])
        self.assertEqual(hints['flutter']['max_budget_usd'], 3.0)
        self.assertNotIn('max_budget_usd', hints['python'])
        for hint in hints.values():
            P.build_outputs_checked(hint['build_output_dirs'])
            for runner in hint['runners']:
                P.runner_checked(runner)
            P.test_command_checked(hint['example'], hint['runners'])
        (self.repo / 'pubspec.yaml').write_text('name: pkg\ndev_dependencies:\n  test: any\n')
        hints = {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}
        self.assertEqual((hints['dart']['runners'], 'flutter' in hints), (['dart test'], False))

    def test_compiled_builds_suggest_a_longer_stage_time(self):
        (self.repo / 'Package.swift').write_text('// swift-tools-version:6.0\n')
        (self.repo / 'pyproject.toml').write_text('[project]\nname = "lib"\n')
        hints = {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}
        self.assertEqual((hints['swift']['timeout_seconds'], hints['swift']['max_budget_usd']), (600, 3.0))
        self.assertNotIn('timeout_seconds', hints['python'])
        P.config_checked(self.repo, {'issue_ref': 'x', 'issue_text': 'x', 'timeout_seconds': 600})

    def test_a_multi_module_gradle_build_suggests_more_stage_time(self):
        def gradle_hint(settings, name='settings.gradle.kts'):
            for old in ('settings.gradle.kts', 'settings.gradle'):
                (self.repo / old).unlink(missing_ok=True)
            (self.repo / name).write_text(settings)
            hints = {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}
            return hints['gradle']
        many = gradle_hint('rootProject.name = "editor"\ninclude(\n    ":core",\n    ":sample:android",\n)\n'
                           'includeBuild("convention")\n')
        self.assertEqual(many['timeout_seconds'], init_repo.GRADLE_MULTI_MODULE_SECONDS)
        self.assertIn('several projects', many['notes'][0])
        self.assertEqual(gradle_hint("include ':app', ':lib'\n", 'settings.gradle')['timeout_seconds'], 1200)
        self.assertEqual(gradle_hint('include(":app")\ninclude(":app")\n')['timeout_seconds'], 600)
        one = gradle_hint('include(":app")\n// include(":old")\n/* include(":gone", ":too") */\nincludeBuild("x")\n')
        self.assertEqual(one['timeout_seconds'], 600)
        self.assertFalse(any('several projects' in note for note in one.get('notes', [])))
        self.assertLessEqual(init_repo.GRADLE_MULTI_MODULE_SECONDS, P.STAGE_SECONDS_MAX)
        self.assertEqual(init_repo.gradle_projects(self.repo / 'missing'), 0)

    def test_a_stage_may_take_up_to_thirty_minutes(self):
        self.assertEqual(P.STAGE_SECONDS_MAX, 1800)
        P.config_checked(self.repo, {'issue_ref': 'x', 'issue_text': 'x', 'timeout_seconds': 1800})
        for value in (1801, 9, 1200.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                P.config_checked(self.repo, {'issue_ref': 'x', 'issue_text': 'x', 'timeout_seconds': value})

    def test_setup_fills_in_the_multi_module_stage_time(self):
        (self.repo / 'settings.gradle.kts').write_text('include(":core", ":app")\n')
        (self.repo / 'gradlew').write_text('#!/bin/sh\n')
        data = {'requirements_text': 'R1 synthetic', 'test_commands': ['./gradlew :core:test --rerun --offline']}
        proposal = G.setup(self.repo, data)
        self.assertEqual(proposal['from_build_suggestions']['timeout_seconds'], 1200)
        self.assertEqual(proposal['profile']['timeout_seconds'], 1200)

    def test_setup_fills_in_the_suggestions_for_the_reviewed_command(self):
        (self.repo / 'Package.swift').write_text('// swift-tools-version:6.0\n')
        data = {'requirements_text': 'R1 synthetic', 'test_commands': ['swift test --filter ParserTests']}
        proposal = G.setup(self.repo, data)
        self.assertEqual(proposal['from_build_suggestions'],
                         {'test_runners': [*P.DEFAULT_TEST_RUNNERS, 'swift test'],
                          'build_output_dirs': ['.build', '.swiftpm'], 'timeout_seconds': 600, 'max_budget_usd': 3.0})
        self.assertEqual(proposal['profile']['timeout_seconds'], 600)
        self.assertIn('swift test', proposal['profile']['test_runners'])
        given = G.setup(self.repo, {**data, 'test_runners': ['swift test'], 'build_output_dirs': ['.build'],
                                    'timeout_seconds': 300, 'max_budget_usd': 2.0})
        self.assertNotIn('from_build_suggestions', given)
        self.assertEqual((given['profile']['test_runners'], given['profile']['timeout_seconds']), (['swift test'], 300))
        plain = G.setup(self.repo, {'requirements_text': 'R1 synthetic', 'test_commands': ['python3 -m unittest']})
        self.assertNotIn('from_build_suggestions', plain)

    def test_a_swift_package_with_remote_dependencies_suggests_more_stage_time(self):
        package = self.repo / 'Package.swift'
        def swift_hint(text):
            package.write_text(text)
            return {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}['swift']
        plain = swift_hint('// swift-tools-version:5.9\nlet package = Package(name: "Lib", dependencies: [\n'
                           '    // .package(url: "https://example.invalid/old", from: "1.0.0"),\n'
                           '    .package(path: "../Local"),\n])\n')
        self.assertEqual(plain['timeout_seconds'], 600)
        self.assertIn('--filter', plain['notes'][0])
        self.assertFalse(any('remote dependencies' in note for note in plain['notes']))
        # Every SwiftPM test command gets its build-only run as warm-up.
        self.assertEqual(plain['warm_up'], ['swift build --build-tests'])
        self.assertIn('fetches and compiles the dependencies', plain['notes'][-1])
        remote = swift_hint('let package = Package(name: "Lib", dependencies: [\n'
                            '    .package(url: "https://example.invalid/dep.git", from: "1.0.0"),\n])\n')
        self.assertEqual(remote['timeout_seconds'], init_repo.SWIFT_DEPENDENCY_SECONDS)
        self.assertTrue(any('remote dependencies' in note for note in remote['notes']))
        self.assertTrue(any('commit Package.resolved' in note for note in remote['notes']))
        self.assertEqual(swift_hint('dependencies: [.package(id: "scope.name", from: "1.0.0")]\n')['timeout_seconds'], 1200)
        self.assertEqual(swift_hint('dependencies: [.package(name: "Dep", url: "https://example.invalid/d", '
                                    'from: "1.0.0")]\n')['timeout_seconds'], 1200)
        (self.repo / 'Package.resolved').write_text('{"pins": [], "version": 2}\n')
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'resolved'], cwd=self.repo, check=True, capture_output=True)
        committed = swift_hint('dependencies: [.package(url: "https://example.invalid/d", from: "1.0.0")]\n')
        self.assertFalse(any('Package.resolved' in note for note in committed['notes']))
        self.assertLessEqual(init_repo.SWIFT_DEPENDENCY_SECONDS, P.STAGE_SECONDS_MAX)

    def test_an_xcode_build_names_its_container_and_shared_scheme(self):
        def xcode_hint():
            return {item['tool']: item for item in init_repo.inspection(self.repo)['build_tool_suggestions']}['xcode']
        schemes = self.repo / 'Demo.xcodeproj' / 'xcshareddata' / 'xcschemes'
        schemes.mkdir(parents=True)
        bare = xcode_hint()
        self.assertEqual(bare['timeout_seconds'], init_repo.XCODE_SECONDS)
        self.assertIn('-project Demo.xcodeproj -scheme \'<Scheme>\'', bare['example'])
        self.assertEqual(bare['schemes'], [])
        self.assertTrue(any('No shared scheme' in note for note in bare['notes']))
        (schemes / 'Demo App.xcscheme').write_text('<Scheme/>\n')
        one = xcode_hint()
        self.assertEqual(one['example'], "xcodebuild test -project Demo.xcodeproj -scheme 'Demo App' -destination "
                                         "'platform=iOS Simulator,name=<device>' -derivedDataPath DerivedData")
        self.assertNotIn('schemes', one)
        self.assertEqual(one['warm_up'], [one['example'].replace(' test ', ' build-for-testing ', 1)])
        P.test_command_checked(one['example'].replace('<device>', 'iPhone 16'), one['runners'])
        # A CocoaPods workspace beside the project is the container; the project's shared schemes still count.
        (self.repo / 'Demo.xcworkspace').mkdir()
        (schemes / 'DemoTests.xcscheme').write_text('<Scheme/>\n')
        pods = xcode_hint()
        self.assertIn('-workspace Demo.xcworkspace -scheme \'<Scheme>\'', pods['example'])
        self.assertEqual(pods['schemes'], ['Demo App', 'DemoTests'])
        (self.repo / 'Other.xcworkspace').mkdir()
        several = xcode_hint()
        self.assertNotIn('-workspace', several['example'])
        self.assertEqual(several['containers'], ['Demo.xcodeproj', 'Demo.xcworkspace', 'Other.xcworkspace'])
        self.assertLessEqual(init_repo.XCODE_SECONDS, P.STAGE_SECONDS_MAX)

    def test_setup_names_the_build_warm_up_for_swift_and_xcode_commands(self):
        (self.repo / 'Package.swift').write_text('dependencies: [.package(url: "https://example.invalid/d", from: "1.0.0")]\n')
        data = {'requirements_text': 'R1 synthetic', 'test_commands': ['swift test --filter ParserTests']}
        proposal = G.setup(self.repo, data)
        self.assertEqual(proposal['warm_up_first'], ['swift build --build-tests'])
        self.assertEqual(proposal['from_build_suggestions']['timeout_seconds'], 1200)

    def test_suggested_example_commands_pass_their_own_runner_allowlist(self):
        for hint in init_repo.BUILD_HINTS.values():
            command = hint['example'].replace('<Scheme>', 'Lib').replace('<device>', 'iPhone 16')
            with self.subTest(command=command):
                P.test_command_checked(command, hint['runners'])


if __name__ == '__main__':
    unittest.main()
