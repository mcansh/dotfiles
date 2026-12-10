---
name: weekly-commit-review
description: >-
  Use when asked to review the past week's commits across one or more GitHub
  repos and fix real bugs.
---
# Steps
1. List repos with commits on the default branch in the last 7 days; skip repos with none (don't launch anything for quiet repos).
2. For each active repo, launch one cloud agent: review this week's commits for real bugs/regressions, run the tests, and open a single fix PR only if something is actually wrong. No style nits.
3. Stay quiet while agents run. Note each result as it lands (repo, PR link or 'nothing to fix').
4. When all are back, send ONE combined message: fix PRs first (one sentence each with link), then a single line listing clean repos.
5. Unwatch finished agents to avoid duplicate wakes.
