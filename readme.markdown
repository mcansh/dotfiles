# Dotfiles

my macbooks dotfiles

## Global skills

Edit managed skills in `agents/skills/`. The global links under
`~/.agents/skills/` resolve to these files.

Import missing skills from one or more repositories with `update-skills --add`.
The import skips existing skills and updates the global links, source lock, and
Cursor catalog. Add `--skill NAME` for each skill you want from a single source.

```bash
update-skills --add https://github.com/addyosmani/agent-skills --skill accessibility-engineering
update-skills --add https://github.com/mattpocock/skills --add https://github.com/cloudflare/skills
```

Imports use PyYAML when installed and fall back to Ruby's standard YAML parser
on macOS.

Run `update-skills` to fetch updates for all managed skills or pass skill names
to update a subset. Fish's `update-all` also runs this command. Use it for
global updates because running `npx skills update --global` directly replaces
the links with copies.

Run `update-skills --link` to restore the global links without fetching updates.
It saves matching installed directories in a backup under `~/.agents/` and
reports any conflicting local content.

### Licensed AI for UI skills

`./scripts/stow.sh install` with the agents package and a full `update-skills`
run install the licensed skills for Codex, Claude, Cursor, Factory,
and OpenCode. Grok Build reads the Claude skills by default.
`update-all` runs the same update. Enable 1Password desktop integration for
the CLI and save the installer token in the `credential` field of `AI for UI`.

To repair existing links offline, use `update-skills --link`.
To retry only the licensed install, run `python3 scripts/install-emil-skills.py`.
The installer uses the token through `AIFORUI_TOKEN`. The public GitHub
skill keeps the name `emil-design-eng`. The course version installs as
`emil-design-eng-paid`. Git and the Cursor marketplace exclude the course
skills and their aliases.

## Cursor skills marketplace

Each managed skill is a real directory at `agents/skills/<name>/`.
`agents/.agents/skills/<name>` stays a symlink to that directory so local agents
can discover the same files. The root `.cursor-plugin/marketplace.json` indexes
`agents/skills/<name>`, never the symlink. Cursor installs a plugin with
`git sparse-checkout set --cone`, and cone mode rejects a symlink path. Each
generated `.cursor-plugin/plugin.json` lives in the real skill directory and
uses Cursor's root `SKILL.md` discovery. Instructions, scripts, and references
stay in their original folders.

Import `https://github.com/mcansh/dotfiles` from **Dashboard → Plugins & MCPs →
Team Marketplaces → Add Marketplace → Import from Repo**. Enable **Auto Refresh**
to pick up repository changes, then install skills from **Customize**. Team
marketplaces require a Cursor Teams or Enterprise plan and the Cursor GitHub App
for Auto Refresh. See [Cursor's plugin docs](https://cursor.com/docs/plugins).

For a local preview, copy `agents/skills/<skill-name>/` (including its generated
`.cursor-plugin/` directory) into `~/.cursor/plugins/local/<skill-name>/`, reload
Cursor, and check **Customize**. Local plugin imports must be allowed by your
organization.

### Keeping the catalog in sync

Edit skills normally. The **Cursor marketplace** GitHub Action validates skill
frontmatter on pull requests and commits regenerated metadata directly to PR
branches in this repository. It also syncs after changes reach `main` and supports
manual runs on `main`. Fork PRs and Dependabot-triggered runs receive validation
only; regenerate locally and commit the metadata when needed. Skill additions, metadata
edits, renames, and deletions are picked up automatically. The generated files
are owned by the sync script; edit `SKILL.md`, not the generated JSON.

To regenerate or check locally (Python 3.12+):

```bash
python3 -m pip install -r scripts/requirements-cursor-marketplace.txt
python3 scripts/sync-cursor-marketplace.py
python3 scripts/sync-cursor-marketplace.py --check
python3 scripts/sync-cursor-marketplace.py --verify-sparse-checkout
python3 -m unittest discover -s tests -p 'test_cursor_marketplace.py'
```

The sync job needs permission to push to the PR branch or `main`; branch rules
must allow the Actions bot to commit generated metadata. It uses a normal push
and fails if the branch advances during generation; rerun the workflow to sync
from the latest branch tip. Cursor's Auto Refresh handles pulling
those commits into Cursor. This does not submit plugins to Cursor's public
marketplace or update skills from their upstream repositories.

install script based on nullbrx's
[dotfiles](https://github.com/nullbrx/dotfiles)

## Clone

```bash
git clone https://github.com/mcansh/dotfiles.git $HOME/.dotfiles
```

## Install Script

```bash
$ sh $HOME/.dotfiles/.macos
```

## GNU Stow Workflow

Prerequisite:

```bash
brew install stow
```

From the repo root:

```bash
# preview changes only
./scripts/stow.sh dry-run

# create/update symlinks
./scripts/stow.sh install

# recreate links after moving files around
./scripts/stow.sh restow

# first-time migration: pull existing files into repo + link
./scripts/stow.sh adopt

# remove managed symlinks
./scripts/stow.sh unstow

# verify managed files resolve back to dotfiles
./scripts/verify-stow.sh
```
