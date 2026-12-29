#!/usr/bin/env python3
"""Generate Cursor metadata; skill directories remain the source of truth.

Marketplace sources are the real directories in ``agents/skills/<name>``.
``agents/.agents/skills/<name>`` stays a symlink for local agent discovery.
Cursor installs each plugin with ``git sparse-checkout set --cone``, which
rejects a symlink path (``fatal: '...' is not a directory``).
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import yaml
except ModuleNotFoundError:
    yaml = None


CANONICAL_SKILLS = Path("agents/skills")
ALIAS_SKILLS = Path("agents/.agents/skills")
# Real skill directories. Tests and update-skills create skills here.
SKILLS = CANONICAL_SKILLS
MARKETPLACE = Path(".cursor-plugin/marketplace.json")
IDENTIFIER = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SPARSE_CHECKOUT_PREFIXES = (".cursor-plugin", ".claude-plugin")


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


def skill_sources(root):
    """SKILL.md files whose parent directory is safe to publish.

    When the local alias catalog exists, only skills linked from it are
    plugins. Agent-specific copies under ``agents/skills`` (for example
    ``name--claude``) stay out of the marketplace. The alias symlinks
    themselves are never rewritten. Without that catalog, every real skill
    directory is published so a fixture tree does not need alias links.
    """
    canonical = root / CANONICAL_SKILLS
    aliases = root / ALIAS_SKILLS
    if aliases.is_dir():
        return alias_sources(aliases, canonical)
    return canonical_sources(canonical)


def private_skill(name):
    return name.startswith("emil-") and name != "emil-design-eng"


def canonical_sources(canonical):
    if not canonical.is_dir():
        return []
    sources = []
    directories = sorted(
        (path for path in canonical.iterdir() if not path.name.startswith(".") and not private_skill(path.name)),
        key=lambda path: path.name,
    )
    for directory in directories:
        markdown = directory / "SKILL.md"
        if directory.is_symlink():
            if not directory.exists():
                continue
            raise ValueError(f"{directory}: marketplace source must be a real directory, not a symlink")
        if markdown.is_symlink() and not markdown.exists():
            continue
        if not markdown.is_file():
            continue
        sources.append(markdown)
    return sources


def alias_sources(aliases, canonical):
    sources = []
    entries = sorted(
        (path for path in aliases.iterdir() if not path.name.startswith(".") and not private_skill(path.name)),
        key=lambda path: path.name,
    )
    for alias in entries:
        # A broken link, or a skill whose files live outside this machine, is not a plugin.
        if not alias.is_dir() or not (alias / "SKILL.md").exists():
            continue
        real = canonical / alias.name
        if not alias.is_symlink() or alias.resolve() != real.resolve():
            raise ValueError(f"{alias}: must be a symlink to {real}")
        if real.is_symlink() or not real.is_dir():
            raise ValueError(f"{real}: marketplace source must be a real directory")
        sources.append(real / "SKILL.md")
    return sources


def file_matches(root, path, content):
    target = root / path
    if target.is_symlink() or not target.is_file():
        return False
    return target.read_text(encoding="utf-8") == content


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
    entries = []
    expected = {}
    names = set()
    for source in skill_sources(root):
        plugin = plugin_metadata(source)
        name = plugin["name"]
        if name in names:
            raise ValueError(f"{source}: duplicate skill name {name}")
        names.add(name)
        # Cursor discovers a root SKILL.md as a single-skill plugin. Keeping
        # the plugin root here also preserves scripts and relative references.
        # The source is the real directory, never the agents/.agents alias symlink.
        path = source.parent.relative_to(root)
        if path.parts[:2] != CANONICAL_SKILLS.parts or source.parent.is_symlink():
            raise ValueError(f"{path.as_posix()}: marketplace source must be a real directory under {CANONICAL_SKILLS}")
        expected[path / ".cursor-plugin/plugin.json"] = render(plugin)
        entries.append({**plugin, "source": path.as_posix()})

    if not entries:
        raise ValueError(f"{root / CANONICAL_SKILLS}: no skills found; refusing to empty the marketplace")
    expected[MARKETPLACE] = render({
        "name": "mcansh-dotfiles",
        "owner": {"name": "Logan McAnsh"},
        "metadata": {"description": "Agent skills from mcansh/dotfiles"},
        "plugins": entries,
    })
    existing = {
        path.relative_to(root)
        for path in (root / CANONICAL_SKILLS).glob("*/.cursor-plugin/plugin.json")
        if not private_skill(path.parent.parent.name) and (path.is_file() or path.is_symlink())
    }
    stale = existing - expected.keys()
    changed = [path for path, content in expected.items() if not file_matches(root, path, content)]
    if check:
        for path in sorted(set(changed) | stale, key=str):
            print(f"Out of sync: {path}", file=sys.stderr)
        return not (changed or stale)
    for path in changed:
        target = root / path
        if target.is_symlink():
            target.unlink()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(expected[path], encoding="utf-8")
    for path in stale:
        target = root / path
        if target.is_symlink() or target.is_file():
            target.unlink()
        parent = target.parent
        if parent.is_dir() and not parent.is_symlink() and not any(parent.iterdir()):
            parent.rmdir()
    print(f"Synced {len(entries)} Cursor plugins ({len(changed)} updated, {len(stale)} removed).")
    return True


def marketplace_sources(root):
    """Return plugin source paths, or a list of problems with that catalog."""
    catalog = json.loads((root / MARKETPLACE).read_text(encoding="utf-8"))
    plugins = catalog.get("plugins")
    if not isinstance(plugins, list) or not plugins:
        return [], ["marketplace has no plugins"]
    sources = []
    problems = []
    prefix = f"{CANONICAL_SKILLS.as_posix()}/"
    for plugin in plugins:
        source = plugin.get("source") if isinstance(plugin, dict) else None
        if not isinstance(source, str) or not source:
            problems.append(f"{plugin}: marketplace source must be a relative path")
            continue
        path = Path(source)
        if path.is_absolute() or ".." in path.parts or not source.startswith(prefix):
            problems.append(f"{source}: marketplace source must be a relative path under {CANONICAL_SKILLS}")
            continue
        target = root / path
        if target.is_symlink():
            problems.append(f"{source}: marketplace source is a symlink")
            continue
        if not target.is_dir():
            problems.append(f"{source}: marketplace source is not a directory")
            continue
        if not (target / "SKILL.md").is_file():
            problems.append(f"{source}: marketplace source is missing SKILL.md")
            continue
        kind = subprocess.run(
            ["git", "cat-file", "-t", f"HEAD:{source}"],
            cwd=root, capture_output=True, text=True,
        )
        if kind.returncode or kind.stdout.strip() != "tree":
            detail = (kind.stdout or kind.stderr).strip() or "missing"
            problems.append(f"{source}: expected a git tree, got {detail}")
            continue
        sources.append(source)
    return sources, problems


def verify_sparse_checkout(root):
    """Fail unless every source is a real git directory and cone mode accepts it.

    Cursor runs ``git sparse-checkout set --cone -- .cursor-plugin .claude-plugin <source>``
    for one plugin at a time. The check uses the git index, so a symlink stored
    as mode 120000 fails even when it points at a real directory.
    """
    sources, problems = marketplace_sources(root)
    if problems:
        raise ValueError("\n".join(problems))
    with tempfile.TemporaryDirectory(prefix="cursor-sparse-checkout-") as temp:
        clone = Path(temp) / "clone"
        cloned = subprocess.run(
            ["git", "clone", "--local", "--no-checkout", "--quiet", str(root.resolve()), str(clone)],
            capture_output=True, text=True,
        )
        if cloned.returncode:
            raise ValueError(cloned.stderr.strip() or "git clone failed")
        indexed = subprocess.run(["git", "read-tree", "HEAD"], cwd=clone, capture_output=True, text=True)
        if indexed.returncode:
            raise ValueError(indexed.stderr.strip() or "git read-tree failed")
        for source in sources:
            result = subprocess.run(
                ["git", "sparse-checkout", "set", "--cone", "--", *SPARSE_CHECKOUT_PREFIXES, source],
                cwd=clone, capture_output=True, text=True,
            )
            if result.returncode:
                problems.append(f"{source}: {result.stderr.strip() or 'git sparse-checkout failed'}")
    if problems:
        raise ValueError("\n".join(problems))
    print(f"Cone sparse-checkout accepted {len(sources)} marketplace sources.")
    return sources


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Report drift without writing files")
    parser.add_argument(
        "--verify-sparse-checkout",
        action="store_true",
        help="Check every marketplace source with git sparse-checkout set --cone",
    )
    args = parser.parse_args()
    if args.check and args.verify_sparse_checkout:
        parser.error("--check and --verify-sparse-checkout are separate commands")
    root = Path(__file__).resolve().parent.parent
    try:
        if args.verify_sparse_checkout:
            verify_sparse_checkout(root)
            ok = True
        else:
            ok = sync(root, check=args.check)
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if ok else 1)
