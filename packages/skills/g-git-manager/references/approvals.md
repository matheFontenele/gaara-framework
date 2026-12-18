# Approvals

Not every git operation needs the same level of authorization.

## Read-only (no approval)

`git status`, `git log`, `git diff`, `git branch`, `git show`, `git tag -l`, `git stash
list`. These never change the repository.

## Local, mutating (confirmation)

`git add`, `git commit`, `git checkout -b`, `git merge` (fast-forward or normal), `git
cherry-pick`, `git rebase` (non-interactive, non-destructive), `git tag`. Present the
plan and the exact commands; get a clear go-ahead.

## Remote or destructive (separate, specific authorization for each)

- `git push`, `git push --force`, `git push --delete`
- `git reset --hard`
- `git clean -fd`
- destructive `git rebase` / `git rebase --force-rebase`
- `git branch -D`

General approval is never permission for these. Each command is proposed separately,
with its risk and rollback, and authorized on its own. A remote action always needs its
own authorization even when an earlier action in the same flow was approved.

## Anti-pattern

Treating a single "go ahead" as covering force-push, hard reset, or a remote publish, or
starting a destructive command before stating what would be lost and how to roll back.
