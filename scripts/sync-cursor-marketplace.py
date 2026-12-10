#!/usr/bin/env python3
"""Generate Cursor metadata; skill directories remain the source of truth."""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

try:
    import yaml
except ModuleNotFoundError:
    yaml = None


SKILLS = Path("agents/.agents/skills")
MARKETPLACE = Path(".cursor-plugin/marketplace.json")
IDENTIFIER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def render(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def load_frontmatter(text):
    if yaml is not None:
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as error:
            raise ValueError(str(error)) from error
    ruby = shutil.which("ruby")
    if not ruby:
        raise ValueError("Install PyYAML from scripts/requirements-cursor-marketplace.txt or make Ruby available")
    result = subprocess.run(
        [ruby, "-rpsych", "-rjson", "-e", "puts JSON.generate(Psych.safe_load(STDIN.read))"],
        input=text, text=True, capture_output=True,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip())
    return json.loads(result.stdout)


def plugin_metadata(source):
    lines = source.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise ValueError(f"{source}: missing YAML frontmatter")
    try:
        metadata = load_frontmatter("\n".join(lines[1:lines.index("---", 1)]))
    except ValueError as error:
        raise ValueError(f"{source}: {error}") from error
    if not isinstance(metadata, dict):
        raise ValueError(f"{source}: frontmatter must be a mapping")
    name = metadata.get("name")
    description = metadata.get("description")
    if not isinstance(name, str) or not IDENTIFIER.fullmatch(name):
        raise ValueError(f"{source}: name must be lowercase kebab-case")
    if not isinstance(description, str) or not description.strip():
        raise ValueError(f"{source}: description must be a nonempty string")
    return {"name": name, "description": description.strip()}


def sync(root, check=False):
    """Validate all skills before changing any generated files."""
    skills = root / SKILLS
    entries = []
    expected = {}
    names = set()
    for source in sorted(skills.glob("*/SKILL.md")):
        if source.is_symlink() and not source.exists():
            continue
        plugin = plugin_metadata(source)
        name = plugin["name"]
        if name in names:
            raise ValueError(f"{source}: duplicate skill name {name}")
        names.add(name)
        # Cursor discovers a root SKILL.md as a single-skill plugin. Keeping
        # the plugin root here also preserves scripts and relative references.
        path = source.parent.relative_to(root)
        expected[path / ".cursor-plugin/plugin.json"] = render(plugin)
        entries.append({**plugin, "source": path.as_posix()})

    if not entries:
        raise ValueError(f"{skills}: no skills found; refusing to empty the marketplace")
    expected[MARKETPLACE] = render({
        "name": "mcansh-dotfiles",
        "owner": {"name": "Logan McAnsh"},
        "metadata": {"description": "Agent skills from mcansh/dotfiles"},
        "plugins": entries,
    })
    existing = {p.relative_to(root) for p in skills.glob("*/.cursor-plugin/plugin.json")}
    stale = existing - expected.keys()
    changed = [path for path, content in expected.items()
               if not (root / path).is_file()
               or (root / path).read_text(encoding="utf-8") != content]
    if check:
        for path in sorted(set(changed) | stale):
            print(f"Out of sync: {path}", file=sys.stderr)
        return not (changed or stale)
    for path in changed:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(expected[path], encoding="utf-8")
    for path in stale:
        (root / path).unlink()
        if not any((root / path).parent.iterdir()):
            (root / path).parent.rmdir()
    print(f"Synced {len(entries)} Cursor plugins ({len(changed)} updated, {len(stale)} removed).")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Report drift without writing files")
    args = parser.parse_args()
    try:
        ok = sync(Path(__file__).resolve().parent.parent, check=args.check)
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if ok else 1)
