"""Public commands must locate reviewed helpers without home-directory searches."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from check_plugin import check_antigravity


class NativeEntrypointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='doforme-entrypoints-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(ROOT / 'integrations/antigravity', self.root / 'integrations/antigravity')
        self.entry = self.root / 'integrations/antigravity/skills/doctor/SKILL.md'

    def test_default_install_paths_do_not_embed_the_build_machine(self):
        check_antigravity(self.root)
        for path in (self.root / 'integrations/antigravity/skills').glob('*/SKILL.md'):
            text = path.read_text()
            self.assertNotIn('/home/', text)
            self.assertNotIn('${PLUGIN_ROOT}', text)
            self.assertNotIn('${CLAUDE_PLUGIN_ROOT}', text)
            self.assertIn('If the known guide/helper is missing, stop', text)

    def test_project_relative_or_missing_locator_is_rejected(self):
        original = self.entry.read_text()
        for value in ('../../scripts/antigravity_workflow.py', 'scripts/antigravity_workflow.py'):
            self.entry.write_text(original.replace('~/.gemini/config/plugins/doforme/scripts/antigravity_workflow.py', value))
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'installation paths'):
                check_antigravity(self.root)

    def test_wrong_action_or_removed_discovery_boundary_is_rejected(self):
        original = self.entry.read_text()
        for text in (original.replace('action `doctor`', 'action `fix`'),
                     original.replace('Do not use shell discovery', 'Use shell discovery')):
            self.entry.write_text(text)
            with self.assertRaisesRegex(ValueError, 'without shell discovery'):
                check_antigravity(self.root)
