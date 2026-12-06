import tempfile
import unittest
from pathlib import Path

from convert.instructions import MARKER, assemble, install, load_profile, module_names


class TestInstructions(unittest.TestCase):
    def _src(self, root: Path) -> Path:
        src = root / "instructions"
        (src / "inactive").mkdir(parents=True)
        for name in ("core", "alpha", "living-docs", "docs-solo", "docs-jira"):
            (src / f"{name}.md").write_text(f"## {name}\n")
        (src / "inactive" / "extra.md").write_text("## extra\n")
        return src

    def test_profile_parsing_ignores_comments_and_junk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ai-profile"
            path.write_text("tier=lean   # cheap box\n\nnot a pair\nmodules= core extra \n")
            self.assertEqual(load_profile(path), {"tier": "lean", "modules": "core extra"})
            self.assertEqual(load_profile(Path(tmp) / "missing"), {})

    def test_module_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = self._src(Path(tmp))
            self.assertEqual(module_names(src, {}), ["core", "alpha", "living-docs", "docs-solo"])
            self.assertEqual(module_names(src, {"docs": "jira"}), ["core", "alpha", "living-docs", "docs-jira"])
            self.assertEqual(module_names(src, {"docs": "solo jira"}), ["core", "alpha", "living-docs", "docs-solo", "docs-jira"])
            self.assertEqual(module_names(src, {"tier": "lean"}), ["core", "living-docs", "docs-solo"])
            self.assertEqual(module_names(src, {"tier": "lean", "docs": "jira"}), ["core", "living-docs", "docs-jira"])
            self.assertEqual(module_names(src, {"tier": "lean", "modules": "extra core"}), ["extra", "core"])

    def test_assemble_orders_modules_and_appends_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = self._src(Path(tmp))
            local = Path(tmp) / "ai-local.md"
            local.write_text("## local\n")
            text = assemble(src, {"modules": "core extra"}, local)
            self.assertTrue(text.startswith(MARKER))
            self.assertLess(text.index("## core"), text.index("## extra"))
            self.assertLess(text.index("## extra"), text.index("## local"))
            self.assertNotIn("## alpha", text)
            with self.assertRaises(SystemExit):
                assemble(src, {"modules": "nope"}, None)

    def test_install_keeps_hand_adapted_copy_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "CLAUDE.md"
            target.write_text("hand trimmed\n")
            self.assertIn("kept", install(target, f"{MARKER} new\n"))
            self.assertEqual(target.read_text(), "hand trimmed\n")

            target.write_text(f"{MARKER} old\n")
            install(target, f"{MARKER} new\n")
            self.assertEqual(target.read_text(), f"{MARKER} new\n")

            target.unlink()
            (root / "repo.md").write_text("repo\n")
            target.symlink_to(root / "repo.md")
            install(target, f"{MARKER} new\n")
            self.assertFalse(target.is_symlink())
            self.assertEqual((root / "repo.md").read_text(), "repo\n")


if __name__ == "__main__":
    unittest.main()
