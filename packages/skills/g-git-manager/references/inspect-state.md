# Inspecting Repository State

Check before you plan any git operation.

## What to read

- `git status --short`: the working tree and index, untracked files included.
- `git log --oneline -n`: the shape of recent history you will build on.
- `git branch -vv`: the current branch, its upstream, and divergence.
- `git diff`: what is actually staged vs unstaged.
- `git stash list`, `git tag` when they are in play.

## What to look for

- Uncommitted work that is unrelated to the task.
- Untracked files that look like secrets, builds, or editor noise — they must not end
  up in a commit.
- A branch that has diverged from its upstream (a merge or rebase may be needed).
- A dirty working tree before a destructive command — the plan must cover it.

## Anti-pattern

Planning a commit, merge, or release from memory or from a stale status line, then being
surprised by what the command actually touches.
