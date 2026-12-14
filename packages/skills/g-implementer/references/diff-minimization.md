# Diff minimization

> Every line in the diff is a line someone must review, test and maintain. Add the lines the task needs; delete the rest before it ships.

---

## 1. First rung: does it need to exist?

Before writing code, stop at the first rung that holds:

1. **Does this need to exist at all?** The behavior may already be covered by a flag, a config, or an existing path. Do not build the unused.
2. **Does the standard library do it?** Use it over a hand-rolled version.
3. **Does the platform cover it?** A CSS rule over a JS layout; a DB constraint over app-side checking.
4. **Does an installed dependency do it?** Use it; do not add a new one for a few lines.
5. **Can it be one line?** One line.
6. **Only then:** the minimum code that works.

A lower rung is a smaller diff by construction.

---

## 2. Edit, do not add

- Change the existing function over creating a sibling that almost matches.
- Grow a helper by one parameter over a second copy of it.
- No interface with one implementation, no factory for one product, no config for a value that never changes.

**Example.** Need an "active only" filter: add a branch to the existing `query(active=...)` rather than a new `query_active()` that duplicates the SQL.

---

## 3. Match, do not import

Read two nearby files before writing one. Copy the local idiom — naming, error shape, log format, import order — even if you prefer another. The codebase's consistency beats your taste.

---

## 4. Out of scope stays out

Notice a nearby bug, a stale name, a missing test? Note it; do not fix it in this diff. One concern per change keeps the change reviewable and revertible in isolation. Report the find so it can become its own task.

---

## 5. Deletion over addition

When the change lets you remove code — a flag no longer read, a branch now unreachable — remove it in the same diff. Dead code left behind is a diff that lies about what the system does.

---

## 6. Mark the shortcut

If you knowingly take a ceiling to keep the diff small, name it in a short comment: what it does not handle and the upgrade path. A marked shortcut is a decision; an unmarked one is a bug waiting for a reviewer.

```python
# ponytail: ASCII only; switch to unicode-aware casing when input can be non-ASCII.
```
