import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("emil", ROOT / "scripts/install-emil-skills.py")
emil = importlib.util.module_from_spec(spec)
spec.loader.exec_module(emil)


class EmilSkillsTests(unittest.TestCase):
    def test_install_twice_and_recover_missing_link(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory).resolve()
            repo = home / ".dotfiles"
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            shutil.copy(ROOT / ".gitignore", repo)
            cli = home / "fixture.js"
            cli.write_text("""
                const fs = require('node:fs')
                const assert = require('node:assert/strict')
                assert.equal(process.env.AIFORUI_TOKEN, 'fixture-token')
                assert.equal(process.cwd(), process.env.HOME)
                assert.deepEqual(process.argv.slice(2), ['--yes', '--global', '--keep-free'])
                for (const app of ['.codex', '.claude']) {
                    for (const name of ['emil-example', 'public']) {
                        const path = app + '/skills/' + name
                        fs.mkdirSync(path, {recursive: true})
                        fs.writeFileSync(path + '/SKILL.md', app)
                    }
                }
            """)
            node = subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip()
            item = json.dumps({"fields": [{"label": "token", "value": "fixture-token"}]})
            with patch.object(subprocess, "check_output", side_effect=[item, node, str(cli)] * 2):
                emil.install(repo, home)
                (home / ".factory/skills/emil-example").unlink()
                emil.install(repo, home)
            for app in (".codex", ".claude", ".cursor", ".factory", ".config/opencode"):
                target = home / app / "skills/emil-example"
                self.assertTrue(target.is_symlink())
                self.assertEqual((target / "SKILL.md").read_text(), ".codex" if app == ".codex" else ".claude")
                self.assertFalse((target.parent / "public").exists())
            self.assertEqual(subprocess.check_output(["git", "status", "--porcelain"], cwd=repo), b"?? .gitignore\n")

    def test_course_copy_does_not_replace_public_skill(self):
        def download(args, *, cwd, **kwargs):
            for app in (".codex", ".claude"):
                skill = cwd / app / "skills/emil-design-eng"
                (skill / "agents").mkdir(parents=True)
                (skill / "SKILL.md").write_text("---\nname: emil-design-eng\n---\ncourse")
                (skill / "agents/openai.yaml").write_text('display_name: "Design"')

        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory).resolve()
            repo = home / ".dotfiles"
            subprocess.run(["git", "init", "-q", str(repo)], check=True)
            shutil.copy(ROOT / ".gitignore", repo)
            public = repo / "agents/skills/emil-design-eng/SKILL.md"
            public.parent.mkdir(parents=True)
            public.write_text("public")
            item = json.dumps({"fields": [{"label": "credential", "value": "fixture-token"}]})
            with patch.object(subprocess, "check_output", side_effect=[item, "node", "cli"]), \
                    patch.object(subprocess, "run", download):
                emil.install(repo, home)
            self.assertEqual(public.read_text(), "public")
            paid = home / ".codex/skills/emil-design-eng-paid/SKILL.md"
            self.assertIn("name: emil-design-eng-paid", paid.read_text())
            files = subprocess.check_output(["git", "ls-files", "-o", "--exclude-standard"], cwd=repo)
            self.assertIn(b"agents/skills/emil-design-eng/SKILL.md", files)
            self.assertNotIn(b"emil-design-eng-paid", files)

    def test_no_guessing_when_item_has_multiple_tokens(self):
        item = {"fields": [{"label": key, "value": "example"} for key in ("token", "API token")]}
        with patch.object(subprocess, "check_output", return_value=json.dumps(item)):
            with self.assertRaises(ValueError):
                emil.install_token()
