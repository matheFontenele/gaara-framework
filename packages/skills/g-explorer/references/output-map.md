# Output map

> The recon report is a contract: another agent should be able to start the task from it without re-reading the repo. Six components, in order.

---

## 1. The components

**1. What the repo is** — one or two sentences: language, purpose, how it runs. Backed by the README or manifest, not memory.

**2. Where the relevant code lives** — the directories and modules the task touches, from the top-level down to the specific files. Not the whole tree.

**3. The reading route** — the ordered path an implementer should follow: `entry.py:12 -> service.py:40 -> repo.py:88`. This is the chain from tracing, not a directory listing.

**4. Key symbols** — the classes, functions and constants the change will use or must not break, each with `path:line`.

**5. Conventions** — naming, error handling, logging, import order, test style. Point at one existing example of each: "errors raise `DomainError`, see `repo.py:31`".

**6. Open questions** — what the code does not answer: a missing capability, an ambiguous requirement, a path you could not trace.

Optionally a seventh: **risks or traps** — a global, a side effect, a shared mutable default the implementer must know about.

---

## 2. Evidence rules

- Every behavior claim carries `path:line` — a line range (`service.py:40-58`) for a flow, a single line for a fact.
- A convention claim points at one concrete example: "tests use `pytest.mark.parametrize`, see `test_parse.py:9`".
- No evidence, no claim: if you cannot cite it, it belongs under open questions.

---

## 3. Shape of the report

```
1. What it is:    <one line>
2. Code map:      <dir/module -> role>
3. Reading route: entry.py:12 -> service.py:40 -> repo.py:88
4. Key symbols:   name (path:line) — role
5. Conventions:   <rule> (example path:line)
6. Open questions: <list or "none">
```

Keep it an outline. The reader is an implementer about to edit; they need the path and the traps, not a tutorial.

---

## 4. Keep it bounded

Omit code bodies, whole-file pastes, and anything the reader can open with the `path:line` you gave. A component is one to three lines; the route is the chain, not every caller. When the map is missing something the reader asked for, name it under open questions instead of padding the sections you have.
