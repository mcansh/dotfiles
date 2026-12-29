import importlib.machinery
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("update_skills", str(ROOT / "bin/.local/bin/update-skills"))
spec = importlib.util.spec_from_loader(loader.name, loader)
updater = importlib.util.module_from_spec(spec)
loader.exec_module(updater)


def download(home, action, upstream, *options):
    name = upstream.rsplit("/", 1)[-1]
    skill = home / ".agents/skills" / name
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(f"---\nname: {name}\ndescription: >-\n  Example skill.\n---\n")
    (skill / "reference.md").write_text("Bundled resource")
    (home / ".agents/.skill-lock.json").write_text(json.dumps({"skills": {name: {"source": upstream}}}))


class SkillImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.repo = root / "repo"
        self.home = root / "home"
        self.home.mkdir()
        self.central = self.repo / "agents/skills"
        self.aliases = self.repo / "agents/.agents/skills"
        self.global_dir = self.home / ".agents/skills"
        for directory in (self.central, self.aliases, self.repo / ".cursor-plugin", self.repo / "scripts"):
            directory.mkdir(parents=True)
        self.lock = self.aliases.parent / ".skill-lock.json"
        self.lock.write_text('{"version": 3, "skills": {}}\n')
        self.market = self.repo / ".cursor-plugin/marketplace.json"
        self.market.write_text('{"plugins": []}\n')
        (self.repo / "agents/.stow-local-ignore").touch()
        shutil.copy2(ROOT / "scripts/sync-cursor-marketplace.py", self.repo / "scripts")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def test_add_skips_existing_skills_and_links_new_untracked_aliases(self):
        self.global_dir.mkdir(parents=True)
        existing = self.global_dir / "existing"
        existing.mkdir()
        (existing / "SKILL.md").write_text("Existing local skill")
        with patch.object(updater, "run_skills", download):
            updater.add_skills(self.repo, self.home, ["org/existing", "org/emil-private", "org/new-skill"], [])
            before = (self.lock.read_bytes(), self.market.read_bytes())
            updater.add_skills(self.repo, self.home, ["org/new-skill"], [])
        self.assertEqual(before, (self.lock.read_bytes(), self.market.read_bytes()))
        self.assertEqual((existing / "SKILL.md").read_text(), "Existing local skill")
        self.assertEqual(list(json.loads(self.lock.read_text())["skills"]), ["new-skill"])
        plugin = json.loads(self.market.read_text())["plugins"][0]
        self.assertEqual(plugin["name"], "new-skill")
        self.assertEqual(plugin["source"], "agents/skills/new-skill")
        self.assertFalse((self.central / "new-skill").is_symlink())
        self.assertTrue((self.aliases / "new-skill").is_symlink())
        installed = self.global_dir / "new-skill"
        self.assertTrue(installed.is_symlink())
        self.assertEqual((installed / "reference.md").read_text(), "Bundled resource")
        installed.unlink()
        updater.link_skills(self.home, updater.managed_skills(self.repo))
        self.assertEqual(installed.resolve(), self.central / "new-skill")

    def test_failed_marketplace_write_rolls_back_import(self):
        before = (self.lock.read_bytes(), self.market.read_bytes())
        replace_file = updater.replace_file

        def fail_marketplace(target, source):
            if target == self.market:
                raise OSError("Marketplace write failed")
            replace_file(target, source)

        with patch.object(updater, "run_skills", download), patch.object(updater, "replace_file", fail_marketplace):
            with self.assertRaisesRegex(OSError, "Marketplace write failed"):
                updater.add_skills(self.repo, self.home, ["org/new-skill"], [])
        self.assertEqual(before, (self.lock.read_bytes(), self.market.read_bytes()))
        for directory in (self.central, self.aliases, self.global_dir):
            self.assertEqual(list(directory.iterdir()), [])
