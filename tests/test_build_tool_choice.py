"""With more than one build tool that can run the tests, setup asks which one.

In a real run on a repository with both a Swift package and an Xcode project, inspect suggested
both, and setup proposed `swift test` without asking. That runs the tests on the Mac, while the
owner wanted them on an iOS Simulator with xcodebuild. inspect now returns build_tool_choice
when it suggests more than one tool, and the setup preview names the tools no reviewed command uses.
"""
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import guided_workflow as G
import init_repo
import test_workflow as fixtures

XCODE = ("xcodebuild test -project Demo.xcodeproj -scheme Demo -destination "
         "'platform=iOS Simulator,name=iPhone 17' -derivedDataPath DerivedData")


class ChoiceTests(unittest.TestCase):
    def setUp(self):
        fixtures.WorkflowTests.setUp(self)

    def add_swift_and_xcode(self):
        (self.repo / 'Package.swift').write_text('// swift-tools-version:5.9\n')
        schemes = self.repo / 'Demo.xcodeproj' / 'xcshareddata' / 'xcschemes'
        schemes.mkdir(parents=True)
        (schemes / 'Demo.xcscheme').write_text('<Scheme/>\n')
        subprocess.run(['git', 'add', '.'], cwd=self.repo, check=True, capture_output=True)
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm',
                        'tools'], cwd=self.repo, check=True, capture_output=True)

    def test_one_build_tool_needs_no_choice(self):
        (self.repo / 'Package.swift').write_text('// swift-tools-version:5.9\n')
        self.assertNotIn('build_tool_choice', init_repo.inspection(self.repo))

    def test_swift_and_xcode_ask_which_one_runs_the_tests(self):
        self.add_swift_and_xcode()
        report = init_repo.inspection(self.repo)
        choice = report['build_tool_choice']
        self.assertEqual(choice['tools'], ['swift', 'xcode'])
        self.assertEqual(choice['examples']['swift'], 'swift test')
        self.assertIn('-scheme Demo', choice['examples']['xcode'])
        self.assertIn('Ask the owner which one runs the tests', choice['message'])
        self.assertIn('iOS Simulator', choice['message'])
        self.assertEqual(G.discover(self.repo)['onboarding']['build_tool_choice'], choice)

    def test_the_setup_preview_names_the_tool_left_out(self):
        self.add_swift_and_xcode()
        swift = G.setup(self.repo, {'requirements_text': 'R1 synthetic', 'test_commands': ['swift test']})
        self.assertEqual([item['tool'] for item in swift['other_build_tools']], ['xcode'])
        self.assertIn('None of the test commands uses xcode', swift['other_build_tools'][0]['note'])
        self.assertIn('not swift', swift['other_build_tools'][0]['note'])
        xcode = G.setup(self.repo, {'requirements_text': 'R1 synthetic', 'test_commands': [XCODE]})
        self.assertEqual([item['tool'] for item in xcode['other_build_tools']], ['swift'])
        both = G.setup(self.repo, {'requirements_text': 'R1 synthetic', 'test_commands': ['swift test', XCODE]})
        self.assertNotIn('other_build_tools', both)

    def test_a_command_no_suggestion_covers_adds_no_note(self):
        self.add_swift_and_xcode()
        proposal = G.setup(self.repo, {'requirements_text': 'R1 synthetic', 'test_commands': ['python3 -m unittest']})
        self.assertNotIn('other_build_tools', proposal)

    def test_the_coordinators_are_told_to_ask(self):
        root = Path(__file__).resolve().parents[1]
        skill = (root / 'skills/guided-workflow/SKILL.md').read_text()
        self.assertIn('onboarding.build_tool_choice', skill)
        self.assertIn('Never pick the first suggestion on your own', skill)
        coordinator = (root / 'integrations/antigravity/references/coordinator.md').read_text()
        self.assertIn('onboarding.build_tool_choice', coordinator)


if __name__ == '__main__':
    unittest.main()
