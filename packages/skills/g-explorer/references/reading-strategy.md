# Reading strategy

> You are mapping, not memorizing. Read the few files that explain how the repo runs, where the code enters, and how it is tested — then stop.

---

## 1. The order

Read top-down. Each layer tells you where the next one lives.

1. **README / root manifest.** What is this, what language, how is it built and run?
2. **Build and dependency files.** `pyproject.toml`, `package.json`, `go.mod`, `Makefile`, `Cargo.toml`. Dependencies hint at the architecture (a web framework, an ORM, a CLI library).
3. **CI config.** `.github/workflows/`, `.gitlab-ci.yml`, `Makefile` targets. CI is the executable truth of how the project is checked.
4. **Test layout.** Where tests live, how they run, what fixtures exist — the fastest evidence of intended behavior.
5. **Entry points.** Console scripts, `main()`, routers, handlers, `bin/`. Trace inward from the one the task touches.

Stop after the layer that answers the question. A build or infra question may stop at step 3; a behavior question needs step 5.

---

## 2. Finding entry points

- **Declared first:** the `[project.scripts]` / `console_scripts` block, `"bin"` in `package.json`, a `main.go`, a `__main__.py`.
- **Framework-shaped next:** a router file, a `handlers`/`routes` directory, an app factory.
- **Called-in last:** grep for the symbol or phrase in the task; the caller is your door.

```
grep -rn "def main\|console_scripts\|create_app\|app.route" .
```

---

## 3. Trace inward

From an entry point, follow calls and imports one hop at a time, noting the file and line at each hop. You are building a path, not a map.

- A question "how does X reach Y" is answered by the chain, not by every module Y depends on.
- When a hop leaves the repo (a library), stop — that is the edge of what you can cite.
- Keep the path verbatim in your notes: `entry.py:12 -> service.py:40 -> repo.py:88`.

---

## 4. When to stop

Stop when the flow that answers the task is fully traced and every claim in your outline has a `path:line`.

- **Over-read signals:** you are reading modules the path never touches; you still have no task-facing answer.
- **Under-read signals:** a claim rests on a name that "looks like" it does the job, with no line to back it.

---

## 5. Preview without pulling it all in

When you need context but not depth, read a file's public surface: class and function signatures, the module docstring, its imports. Skim headers before bodies. Reserve full reads for files on the traced path — everything else costs attention without answering the question.
