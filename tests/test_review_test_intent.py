"""A suggested or planned test asserts intended behaviour and never pins known-wrong output."""
import importlib.util
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_antigravity as B  # noqa: E402
import run_workflow as WF  # noqa: E402

SPEC = importlib.util.spec_from_file_location('check_plugin', ROOT / 'scripts/check_plugin.py')
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


def flat(path):
    return ' '.join(path.read_text().split())


class ReviewMethodTests(unittest.TestCase):
    def test_review_never_proposes_an_assertion_for_behaviour_it_calls_wrong(self):
        text = flat(ROOT / 'skills/bug-review/SKILL.md')
        self.assertIn('never the current output', text)
        self.assertIn('Never propose an assertion (exact output, snapshot, count) for an input whose current '
                      'behaviour you call wrong', text)
        self.assertIn('list it under `known_wrong_out_of_scope`', text)
        self.assertIn('propose no test for it', text)
        self.assertIn('ask the owner instead of proposing an expected value', text)

    def test_review_flags_a_new_test_that_pins_a_defect(self):
        text = flat(ROOT / 'skills/bug-review/SKILL.md')
        self.assertIn('pins that defect: report it as a P2 finding', text)

    def test_review_report_has_a_place_for_known_wrong_behaviour(self):
        text = (ROOT / 'skills/bug-review/references/review-template.md').read_text()
        section = text.split('## Review evidence and limitations', 1)[1].split('## State and handoff', 1)[0]
        self.assertIn('- known_wrong_out_of_scope: none |', section)
        self.assertIn('no assertion proposed', ' '.join(section.split()))

    def test_review_steps_stay_numbered_in_order(self):
        text = (ROOT / 'skills/bug-review/SKILL.md').read_text()
        numbers = [line.split('.', 1)[0] for line in text.splitlines() if line[:1].isdigit() and '. ' in line[:4]]
        self.assertEqual(numbers, ['1', '2', '3', '4', '5', '6'])


class DownstreamTests(unittest.TestCase):
    def test_plan_fix_and_pr_do_not_turn_known_wrong_behaviour_into_a_test(self):
        self.assertIn('never current output that an input report (analysis, earlier review, earlier rounds) '
                      'calls wrong', flat(ROOT / 'skills/bug-planning/SKILL.md'))
        self.assertIn('even when an earlier Review suggested a test for it', flat(ROOT / 'skills/bug-planning/SKILL.md'))
        self.assertIn('never write an assertion that pins output the plan or an input report calls wrong',
                      flat(ROOT / 'skills/bug-fixing/SKILL.md'))
        self.assertIn('as a known limitation that is still wrong, never as expected behaviour',
                      flat(ROOT / 'skills/pr-preparation/SKILL.md'))

    def test_carried_review_and_earlier_rounds_say_it_in_the_prompt(self):
        for name in ('EARLIER_REVIEW', 'EARLIER_ROUNDS'):
            with self.subTest(prompt=name):
                text = getattr(WF, name)
                self.assertIn('known_wrong_out_of_scope', text)
                self.assertIn('a test asserts intended behaviour, never current output a report calls wrong', text)

    def test_antigravity_package_carries_the_rule(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'bundle'
            B.build(output)
            self.assertIn('Suggested tests assert intended behaviour.', flat(output / 'engine/skills/bug-review/SKILL.md'))
            self.assertIn('known_wrong_out_of_scope',
                          (output / 'engine/skills/bug-review/references/review-template.md').read_text())


class ContractCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'plugin'
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns('.git', '__pycache__'))

    def drop(self, path, phrase):
        target = self.root / path
        # A phrase can wrap across lines in the file; match any whitespace between its words.
        pattern = r'\s+'.join(re.escape(word) for word in phrase.split())
        text, count = re.subn(pattern, '', target.read_text())
        self.assertEqual(count, 1)
        target.write_text(text)

    def test_current_plugin_passes(self):
        CHECKER.check(self.root)

    def test_dropping_the_rule_anywhere_fails_the_check(self):
        for path, phrases in CHECKER.TEST_INTENT_RULES.items():
            for phrase in phrases:
                with self.subTest(path=path, phrase=phrase):
                    original = (self.root / path).read_text()
                    try:
                        self.drop(path, phrase)
                        with self.assertRaisesRegex(ValueError, 'tests assert intended behaviour'):
                            CHECKER.check(self.root)
                    finally:
                        (self.root / path).write_text(original)


if __name__ == '__main__':
    unittest.main()
