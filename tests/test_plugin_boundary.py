"""Ensure the checker rejects privilege broadening and broken packaged resources."""
import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_plugin", ROOT / "scripts/check_plugin.py")
CHECKER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECKER)


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "plugin"
        shutil.copytree(ROOT, self.root, ignore=shutil.ignore_patterns(".git", "__pycache__"))

    def replace(self, path, before, after):
        target = self.root / path
        target.write_text(target.read_text().replace(before, after))

    def test_current_plugin(self):
        CHECKER.check(self.root)

    def test_antigravity_cannot_add_shell_to_worker(self):
        self.replace('integrations/antigravity/agents/doforme-reader.md', '  - list_dir', '  - run_command')
        with self.assertRaisesRegex(ValueError, 'read/search-only'):
            CHECKER.check(self.root)

    def test_antigravity_cannot_skip_guard_or_disable_its_inheritance(self):
        self.replace('integrations/antigravity/agents/doforme-reader.md',
                     'inheritCustomizations: true', 'inheritCustomizations: false')
        with self.assertRaisesRegex(ValueError, 'guard inheritance'):
            CHECKER.check(self.root)

    def test_shell_capability_rejected(self):
        self.replace("agents/investigator.md", "Read, Glob, Grep", "Read, Glob, Grep, Bash")
        with self.assertRaisesRegex(ValueError, "only Read"):
            CHECKER.check(self.root)

    def test_coordinator_cannot_preapprove_shell(self):
        self.replace("commands/analyze.md", "Read, Glob, Grep, AskUserQuestion", "Read, Glob, Grep, AskUserQuestion, Bash")
        with self.assertRaisesRegex(ValueError, "guided coordinator"):
            CHECKER.check(self.root)

    def test_missing_report_resource_rejected(self):
        (self.root / "skills/bug-resolution/references/report-template.md").unlink()
        with self.assertRaisesRegex(ValueError, "missing or escaping"):
            CHECKER.check(self.root)

    def test_shell_injection_in_command_rejected(self):
        with (self.root / "commands/analyze.md").open("a") as target:
            target.write("\n!`echo unexpected`\n")
        with self.assertRaisesRegex(ValueError, "dynamic shell"):
            CHECKER.check(self.root)

    def test_planner_write_capability_rejected(self):
        self.replace("agents/planner.md", "Read, Glob, Grep", "Read, Glob, Grep, Write")
        with self.assertRaisesRegex(ValueError, "only Read"):
            CHECKER.check(self.root)

    def graph(self):
        return json.loads((self.root / "skills/bug-resolution/references/workflow.json").read_text())

    def test_graph_cycle_rejected(self):
        graph = self.graph()
        graph["nodes"]["analyze"]["requires"] = ["plan"]
        with self.assertRaisesRegex(ValueError, "cycle"):
            CHECKER.check_graph(graph)

    def test_unknown_prerequisite_rejected(self):
        graph = self.graph()
        graph["nodes"]["plan"]["requires"] = ["missing"]
        with self.assertRaisesRegex(ValueError, "Unknown prerequisite"):
            CHECKER.check_graph(graph)

    def test_automatic_transition_rejected(self):
        graph = self.graph()
        graph["automatic_transitions"] = True
        with self.assertRaisesRegex(ValueError, "automatic transitions"):
            CHECKER.check_graph(graph)

    def test_plan_cannot_skip_analysis(self):
        graph = self.graph()
        graph["nodes"]["plan"]["requires"] = []
        with self.assertRaisesRegex(ValueError, "analyze-to-plan"):
            CHECKER.check_graph(graph)

    def test_legacy_result_contract_rejected(self):
        graph = self.graph()
        graph["nodes"]["analyze"]["result_contract"] = "analysis_v1"
        with self.assertRaisesRegex(ValueError, "v2 result contracts"):
            CHECKER.check_graph(graph)

    def test_fix_cannot_skip_plan(self):
        graph = self.graph()
        graph["nodes"]["fix"]["requires"] = ["analyze"]
        with self.assertRaisesRegex(ValueError, "plan-to-fix"):
            CHECKER.check_graph(graph)

    def test_analyze_cannot_be_mutating(self):
        graph = self.graph()
        graph["nodes"]["analyze"]["effect"] = "mutation"
        with self.assertRaisesRegex(ValueError, "Unexpected effect"):
            CHECKER.check_graph(graph)

    def test_fixer_cannot_delegate(self):
        self.replace("agents/fixer.md", "Read, Glob, Grep, Edit, Write, Bash",
                     "Read, Glob, Grep, Edit, Write, Bash, Agent")
        with self.assertRaisesRegex(ValueError, "fixer must have only"):
            CHECKER.check(self.root)

    def test_tester_cannot_edit(self):
        self.replace("agents/tester.md", "Read, Glob, Grep, Bash", "Read, Glob, Grep, Bash, Edit")
        with self.assertRaisesRegex(ValueError, "tester must have only"):
            CHECKER.check(self.root)

    def test_test_cannot_skip_fix(self):
        graph = self.graph()
        graph["nodes"]["test"]["requires"] = ["plan"]
        with self.assertRaisesRegex(ValueError, "fix-to-test"):
            CHECKER.check_graph(graph)

    def test_reviewer_cannot_edit(self):
        self.replace("agents/reviewer.md", "Read, Glob, Grep, Bash", "Read, Glob, Grep, Bash, Edit")
        with self.assertRaisesRegex(ValueError, "reviewer must have only"):
            CHECKER.check(self.root)

    def test_review_cannot_skip_test(self):
        graph = self.graph()
        graph["nodes"]["review"]["requires"] = ["fix"]
        with self.assertRaisesRegex(ValueError, "test-to-review"):
            CHECKER.check_graph(graph)

    def test_pr_cannot_skip_review(self):
        graph = self.graph()
        graph["nodes"]["pr"]["requires"] = ["test"]
        with self.assertRaisesRegex(ValueError, "review-to-pr"):
            CHECKER.check_graph(graph)

    def test_pr_cannot_publish(self):
        graph = self.graph()
        graph["nodes"]["pr"]["effect"] = "publication"
        with self.assertRaisesRegex(ValueError, "Unexpected effect"):
            CHECKER.check_graph(graph)

    def test_onboarder_cannot_edit_source_directly(self):
        self.replace('agents/repo-onboarder.md', 'Read, Bash', 'Read, Bash, Edit, Write')
        with self.assertRaisesRegex(ValueError, 'repo-onboarder must have only'):
            CHECKER.check(self.root)

    def test_preflight_reader_cannot_edit_source(self):
        self.replace('agents/preflight-reader.md', 'Read, Bash', 'Read, Bash, Edit')
        with self.assertRaisesRegex(ValueError, 'preflight-reader must have only'):
            CHECKER.check(self.root)

    def test_utilities_must_supply_canonical_helper_path(self):
        for command, helper in (('init', 'init_repo.py'), ('doctor', 'doctor.py'),
                                ('status', 'run_workflow.py'), ('endtoend', 'run_workflow.py')):
            path = self.root / f'commands/{command}.md'
            original = path.read_text()
            path.write_text(original.replace('${CLAUDE_PLUGIN_ROOT}/scripts/' + helper, '<guessed-helper>'))
            with self.subTest(command=command), self.assertRaisesRegex(ValueError, 'exact packaged helper'):
                CHECKER.check(self.root)
            path.write_text(original)


    def test_maintenance_commands_stay_read_only_and_bound_to_one_action(self):
        for command in CHECKER.MAINTENANCE:
            path = self.root / f'commands/{command}.md'
            original = path.read_text()
            for text in (original.replace('AskUserQuestion\n', 'AskUserQuestion, Bash\n', 1),
                         original.replace('disable-model-invocation: true', 'disable-model-invocation: true\ncontext: fork', 1),
                         original.replace('action `' + command + '`', 'action `fix`'),
                         original + '\nAlso use `${CLAUDE_PLUGIN_ROOT}/scripts/run_workflow.py`.\n',
                         original.replace(CHECKER.MAINTENANCE_RULES[command].split()[1], 'may')):
                path.write_text(text)
                with self.subTest(command=command, text=text[-60:]), self.assertRaisesRegex(ValueError, command):
                    CHECKER.check(self.root)
            path.write_text(original)

    def test_front_doors_must_name_maintenance_commands(self):
        for path in ('skills/doforme/SKILL.md', 'integrations/antigravity/skills/doforme/SKILL.md'):
            original = (self.root / path).read_text()
            (self.root / path).write_text(original.replace('`update`', 'update'))
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, '(?i)front door'):
                CHECKER.check(self.root)
            (self.root / path).write_text(original)

    def test_front_door_cannot_preapprove_shell_or_add_capabilities(self):
        path = "skills/doforme/SKILL.md"
        original = (self.root / path).read_text()
        for before, after in (("AskUserQuestion\n", "AskUserQuestion, Bash\n"),
                              ("disable-model-invocation: true", "disable-model-invocation: false"),
                              ("disable-model-invocation: true", "disable-model-invocation: true\ncontext: fork")):
            (self.root / path).write_text(original.replace(before, after, 1))
            with self.subTest(after=after), self.assertRaisesRegex(ValueError, "(?i)front door"):
                CHECKER.check(self.root)
        (self.root / path).write_text(original)

    def test_front_door_must_route_through_reviewed_commands(self):
        path = "skills/doforme/SKILL.md"
        original = (self.root / path).read_text()
        for text in (original.replace("${CLAUDE_PLUGIN_ROOT}/commands/<command>.md", "<any file>"),
                     original.replace("${CLAUDE_PLUGIN_ROOT}/scripts/guided_workflow.py", "<guessed-helper>"),
                     original.replace("`review`", "review"),
                     original + "\nAlso forward $ARGUMENTS to a shell.\n"):
            (self.root / path).write_text(text)
            with self.assertRaisesRegex(ValueError, "(?i)front door"):
                CHECKER.check(self.root)
        (self.root / path).write_text(original)

    def test_antigravity_front_door_is_not_an_action(self):
        path = "integrations/antigravity/skills/doforme/SKILL.md"
        original = (self.root / path).read_text()
        for text in (original + "\nRequested action `doforme` runs directly.\n",
                     original.replace("skills/<command>/SKILL.md", "skills/fix/SKILL.md"),
                     original.replace("Do not use shell discovery", "Use shell discovery")):
            (self.root / path).write_text(text)
            with self.assertRaisesRegex(ValueError, "(?i)front door"):
                CHECKER.check(self.root)
        (self.root / path).write_text(original)


if __name__ == "__main__":
    unittest.main()
