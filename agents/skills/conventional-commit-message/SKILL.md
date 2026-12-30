---
name: conventional-commit-message
description: Create logical commits and draft Conventional Commit messages. Use when the user asks to commit changes, says "commit", provides a change summary, or asks for a commit subject or body.
---

# Conventional Commit Message

## Goal

Group changes into independently reviewable commits and write a concise Conventional Commit message for each.

## Workflow

1. Identify the source of truth.
   - If the user provided a summary, use it directly.
   - If the user asks about current repo changes, inspect `git status --short` and the relevant diff.
   - Prefer staged changes with `git diff --staged` when the user says "commit message" and staged changes exist.
   - Use `git diff` for unstaged changes only when nothing is staged or the user explicitly asks for all current changes.

2. Split independent changes into logical commits by default.
   - A plain "commit" authorizes multiple commits within the requested scope. Honor explicit grouping instructions, including requests for a single commit.
   - Group changes by purpose, even when staged together. Keep each change with its tests and any fixes required to keep that commit working.
   - Review each staged diff before committing. Preserve unrelated staged and unstaged work.

3. Choose the Conventional Commit type.
   - `feat`: user-facing feature or capability
   - `fix`: bug fix
   - `docs`: documentation only
   - `style`: formatting only, no behavior change
   - `refactor`: restructuring without feature or bug fix
   - `perf`: performance improvement
   - `test`: tests only or test coverage changes
   - `build`: build system, dependencies, packaging
   - `ci`: CI configuration or pipeline changes
   - `chore`: maintenance that does not fit another type
   - `revert`: revert a previous commit

4. Write the message.
   - Format: `<type>[optional scope][!]: <description>`
   - Use imperative mood: "add", "fix", "remove", "rename".
   - Keep the subject concise, normally 72 characters or fewer.
   - Use lowercase for the description unless a proper noun requires capitalization.
   - Do not end the subject with a period.
   - Add a body for any non-trivial change where the subject alone would not explain the intent, scope, risk, verification, or review context.
   - Make commit bodies substantive: summarize what changed and why in one or two short paragraphs, and include concrete verification or coverage impact when known.
   - For test or coverage commits, include the major scenarios covered and any measured coverage change if available.
   - For breaking changes, add `!` after the type or scope and include a `BREAKING CHANGE:` footer.
   - Include issue footers only when the user or repo context provides an issue key.

5. Follow the requested action.
   - For a message request, show each proposed message in its own fenced `text` block and leave Git unchanged.
   - For a commit request, create each commit with `git commit --signoff` and report its short hash and subject.

## Output Patterns

Single commit:

```text
fix(auth): reject expired magic links

Prevents stale login links from creating new sessions after their expiry window.
```

Split commits:

```text
feat(settings): add notification preferences
```

```text
fix(auth): clear expired sessions on sign-out
```

Breaking change:

```text
feat(api)!: require explicit pagination limits

BREAKING CHANGE: list endpoints now reject requests without a limit parameter.
```
