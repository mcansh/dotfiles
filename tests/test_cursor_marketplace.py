import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


spec = importlib.util.spec_from_file_location(
    "marketplace", Path(__file__).resolve().parents[1] / "scripts/sync-cursor-marketplace.py"
)
marketplace = importlib.util.module_from_spec(spec)
spec.loader.exec_module(marketplace)


class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def skill(self, folder, metadata):
        path = self.root / marketplace.SKILLS / folder / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\n{metadata}\n---\n# Instructions\n")
        return path

    def sync(self, check=False):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return marketplace.sync(self.root, check=check)

    def catalog(self):
        return json.loads((self.root / marketplace.MARKETPLACE).read_text())

    def test_real_yaml_root_skill_and_bundled_resources(self):
        skill = self.skill("sample", 'name: sample\ndescription: >-\n  A multiline description:\n  with "quotes" and Unicode café.')
        reference = skill.parent / "references/example.md"
        reference.parent.mkdir()
        reference.write_text("reference content")
        self.assertFalse(self.sync(check=True))
        self.assertFalse((self.root / marketplace.MARKETPLACE).exists())
        self.sync()
        entry = self.catalog()["plugins"][0]
        self.assertEqual(entry["description"], 'A multiline description: with "quotes" and Unicode café.')
        self.assertEqual(self.root / entry["source"], skill.parent)
        manifest = skill.parent / ".cursor-plugin/plugin.json"
        self.assertEqual(json.loads(manifest.read_text())["name"], "sample")
        self.assertNotIn("skills", json.loads(manifest.read_text()))
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.sync()
        self.assertTrue(self.sync(check=True))
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})

    def test_skip_local_emil_skills_with_or_without_aliases(self):
        self.skill("emil-design-eng", "name: emil-design-eng\ndescription: Visible")
        private = self.skill("emil-private", "name: emil-private\ndescription: Private")
        for use_aliases in [False, True]:
            if use_aliases:
                aliases = self.root / "agents/.agents/skills"
                aliases.mkdir(parents=True)
                for name in ["emil-design-eng", "emil-private"]:
                    (aliases / name).symlink_to("../../skills/" + name)
            self.sync()
            self.assertEqual([p["name"] for p in self.catalog()["plugins"]], ["emil-design-eng"])
            self.assertFalse((private.parent / ".cursor-plugin").exists())

    def test_add_edit_rename_and_remove(self):
        first = self.skill("a", "name: a\ndescription: First")
        self.sync()
        self.skill("b", "name: b\ndescription: Second")
        self.sync()
        self.assertEqual([p["name"] for p in self.catalog()["plugins"]], ["a", "b"])
        self.skill("a", "name: renamed\ndescription: Updated")
        self.assertFalse(self.sync(check=True))
        self.sync()
        self.assertEqual(self.catalog()["plugins"][0]["name"], "renamed")
        first.unlink()
        self.assertFalse(self.sync(check=True))
        self.sync()
        self.assertEqual([p["name"] for p in self.catalog()["plugins"]], ["b"])
        self.assertFalse((first.parent / ".cursor-plugin/plugin.json").exists())

    def test_invalid_input_never_partially_updates_metadata(self):
        self.skill("a", "name: a\ndescription: Valid")
        self.sync()
        before = (self.root / marketplace.MARKETPLACE).read_bytes()
        for metadata in ["name: a\ndescription: Duplicate", "name: bad_name\ndescription: Invalid",
                         "name: b\ndescription: []", "[not, a, mapping]", "name: ["]:
            with self.subTest(metadata=metadata):
                self.skill("b", metadata)
                with self.assertRaises(ValueError):
                    self.sync()
                self.assertEqual(before, (self.root / marketplace.MARKETPLACE).read_bytes())
                self.assertFalse((self.root / marketplace.SKILLS / "b/.cursor-plugin").exists())

    def test_missing_source_does_not_create_empty_catalog(self):
        with self.assertRaises(ValueError):
            self.sync()
        self.assertFalse((self.root / marketplace.MARKETPLACE).exists())

    def test_unavailable_external_skill_is_omitted(self):
        self.skill("sample", "name: sample\ndescription: Available")
        external = self.root / marketplace.SKILLS / "external/SKILL.md"
        external.parent.mkdir()
        external.symlink_to(self.root / "missing-app/SKILL.md")
        self.sync()
        self.assertEqual([p["name"] for p in self.catalog()["plugins"]], ["sample"])
        self.assertEqual(self.catalog()["plugins"][0]["source"], "agents/skills/sample")
        self.assertTrue(self.sync(check=True))

    def test_alias_catalog_publishes_real_directory_and_keeps_the_symlink(self):
        skill = self.skill("sample", "name: sample\ndescription: Available")
        hidden = self.skill("hidden-copy", "name: hidden-copy\ndescription: Not a plugin")
        alias_root = self.root / "agents/.agents/skills"
        alias_root.mkdir(parents=True)
        alias = alias_root / "sample"
        alias.symlink_to(Path("../../skills/sample"), target_is_directory=True)
        broken = alias_root / "missing"
        broken.symlink_to(Path("../../skills/missing"), target_is_directory=True)
        self.sync()
        self.assertEqual(
            [(plugin["name"], plugin["source"]) for plugin in self.catalog()["plugins"]],
            [("sample", "agents/skills/sample")],
        )
        self.assertEqual(alias.readlink().as_posix(), "../../skills/sample")
        self.assertFalse(skill.parent.is_symlink())
        self.assertTrue((skill.parent / ".cursor-plugin/plugin.json").is_file())
        self.assertFalse((hidden.parent / ".cursor-plugin").exists())
        self.assertTrue(self.sync(check=True))

    def test_symlink_skill_directory_is_rejected(self):
        outside = self.root / "elsewhere/sample"
        outside.mkdir(parents=True)
        (outside / "SKILL.md").write_text("---\nname: sample\ndescription: Outside\n---\n")
        link = self.root / marketplace.SKILLS / "sample"
        link.parent.mkdir(parents=True)
        link.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "real directory, not a symlink"):
            self.sync()
        self.assertFalse((self.root / marketplace.MARKETPLACE).exists())
        self.assertTrue(link.is_symlink())

    def test_real_directory_in_the_alias_catalog_is_rejected(self):
        skill = self.skill("sample", "name: sample\ndescription: Available")
        alias_root = self.root / "agents/.agents/skills"
        alias_root.mkdir(parents=True)
        alias = alias_root / "sample"
        alias.mkdir()
        (alias / "SKILL.md").write_text("---\nname: sample\ndescription: Available\n---\n")
        with self.assertRaisesRegex(ValueError, "must be a symlink"):
            self.sync()
        self.assertFalse((self.root / marketplace.MARKETPLACE).exists())
        self.assertTrue(alias.is_dir())
        self.assertFalse(alias.is_symlink())
        self.assertTrue(skill.is_file())

    def test_cone_sparse_checkout_accepts_real_source_and_rejects_symlink(self):
        self.skill("sample", "name: sample\ndescription: Available")
        alias_root = self.root / "agents/.agents/skills"
        alias_root.mkdir(parents=True)
        (alias_root / "sample").symlink_to(Path("../../skills/sample"), target_is_directory=True)
        self.sync()
        self.commit_repo()
        self.assertEqual(marketplace.verify_sparse_checkout(self.root), ["agents/skills/sample"])
        denied = self.sparse_checkout("agents/.agents/skills/sample")
        self.assertNotEqual(denied.returncode, 0)
        self.assertIn("is not a directory", denied.stderr)
        accepted = self.sparse_checkout("agents/skills/sample")
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        catalog = self.catalog()
        catalog["plugins"][0]["source"] = "agents/.agents/skills/sample"
        (self.root / marketplace.MARKETPLACE).write_text(marketplace.render(catalog))
        with self.assertRaisesRegex(ValueError, "agents/.agents/skills/sample"):
            marketplace.verify_sparse_checkout(self.root)

    def test_repository_sources_pass_cone_sparse_checkout(self):
        repo = Path(__file__).resolve().parents[1]
        sources = marketplace.verify_sparse_checkout(repo)
        self.assertGreaterEqual(len(sources), 1)
        aliases = repo / "agents/.agents/skills"
        for alias in aliases.iterdir():
            if alias.name.startswith(".") or not alias.exists():
                continue
            self.assertTrue(alias.is_symlink(), alias)
            self.assertEqual(alias.resolve(), (repo / "agents/skills" / alias.name).resolve())

    def test_workflow_verifies_sparse_checkout(self):
        workflow = Path(__file__).resolve().parents[1] / ".github/workflows/cursor-marketplace.yml"
        text = workflow.read_text(encoding="utf-8")
        self.assertEqual(text.count("--verify-sparse-checkout"), 2)
        self.assertIn("agents/skills/*/.cursor-plugin/plugin.json", text)

    def commit_repo(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        subprocess.run(["git", "add", "--", "."], cwd=self.root, check=True)
        subprocess.run(
            [
                "git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                "-c", "commit.gpgsign=false", "commit", "-qm", "init",
            ],
            cwd=self.root, check=True,
        )

    def sparse_checkout(self, source):
        with tempfile.TemporaryDirectory(prefix="cone-") as temp:
            clone = Path(temp) / "clone"
            subprocess.run(
                ["git", "clone", "--local", "--no-checkout", "--quiet", str(self.root), str(clone)],
                check=True,
            )
            subprocess.run(["git", "read-tree", "HEAD"], cwd=clone, check=True)
            return subprocess.run(
                ["git", "sparse-checkout", "set", "--cone", "--", ".cursor-plugin", ".claude-plugin", source],
                cwd=clone, capture_output=True, text=True,
            )


if __name__ == "__main__":
    unittest.main()
