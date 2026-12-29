#!/usr/bin/env python3
"""Stage licensed skills separately from the shared skill catalog."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def install_token():
    item = json.loads(subprocess.check_output(
        ["op", "item", "get", "AI for UI", "--format", "json"],
        env=dict(os.environ, OP_BIOMETRIC_UNLOCK_ENABLED="true"),
    ))
    tokens = [field["value"].strip() for field in item["fields"]
              if field.get("label", "").lower() in {"token", "install token", "api token", "credential"}
              and field.get("value")]
    if len(tokens) != 1 or not tokens[0] or "\n" in tokens[0]:
        raise ValueError("Expected one install token in the AI for UI 1Password item")
    return tokens[0]


def link(target, source):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() and target.resolve() == source.resolve():
        return
    target.symlink_to(os.path.relpath(source, target.parent))


def link_skills(repo, home):
    agents = repo / "agents"
    for source in sorted((agents / "skills").glob("emil-*")):
        if source.name.endswith("--claude") or not (source / "SKILL.md").is_file():
            continue
        generic = source.with_name(source.name + "--claude")
        for app in (".codex", ".claude", ".cursor", ".factory", ".config/opencode"):
            alias = agents / app / "skills" / source.name
            target = generic if app != ".codex" and generic.is_dir() else source
            link(alias, target)
            link(home / app / "skills" / source.name, alias)


def separate_public_name(staging, names):
    public = "emil-design-eng"
    if public not in names:
        return
    paid = public + "-paid"
    if paid in names:
        raise ValueError(f"Duplicate installer skill: {paid}")
    for app in (".codex", ".claude"):
        directory = staging / app / "skills" / public
        markdown = directory / "SKILL.md"
        text = markdown.read_text()
        if not text.startswith(f"---\nname: {public}\n"):
            raise ValueError("Unexpected AI for UI skill header")
        markdown.write_text(text.replace(f"name: {public}", f"name: {paid}", 1))
        if app == ".codex":
            metadata = directory / "agents/openai.yaml"
            metadata.write_text(metadata.read_text().replace('display_name: "', 'display_name: "Paid · ', 1))
        directory.rename(directory.with_name(paid))
    names.remove(public)
    names.add(paid)


def install(repo, home):
    central = repo / "agents/skills"
    with tempfile.TemporaryDirectory() as directory:
        staging = Path(directory).resolve()
        for app in (".codex", ".claude"):
            (staging / app).mkdir()
        token = install_token()
        # Resolve Nub and npm before changing HOME. Only the installer gets the token.
        node = subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip()
        cli = subprocess.check_output(
            ["npx", "--yes", "--package=@aiforui/install@latest", "-c", "command -v aiforui-installer"],
            cwd=staging, text=True,
        ).strip()
        env = {key: os.environ[key] for key in ("PATH", "NODE_EXTRA_CA_CERTS") if key in os.environ}
        subprocess.run(
            [node, cli, "--yes", "--global", "--keep-free"], cwd=staging, check=True,
            env=dict(env, HOME=str(staging), AIFORUI_TOKEN=token),
        )
        names = {p.parent.name for p in staging.glob(".codex/skills/emil-*/SKILL.md")}
        if not names or names != {p.parent.name for p in staging.glob(".claude/skills/emil-*/SKILL.md")}:
            raise ValueError("Incomplete AI for UI download")
        separate_public_name(staging, names)
        for name in sorted(names):
            for app, suffix in ((".codex", ""), (".claude", "--claude")):
                target = central / (name + suffix)
                if suffix and not target.exists() and (repo / "agents/.claude/skills" / name).is_symlink():
                    continue
                if target.is_symlink():
                    raise ValueError(f"Unexpected skill symlink at {target}")
                shutil.copytree(staging / app / "skills" / name, target, dirs_exist_ok=True)
        link_skills(repo, home)
        print(f"Installed {len(names)} AI for UI skills")


if __name__ == "__main__":
    try:
        install(Path(__file__).resolve().parents[1], Path.home())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"AI for UI install failed: {error}") from None
