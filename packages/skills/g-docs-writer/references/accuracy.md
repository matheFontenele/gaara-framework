# Accuracy

> A doc that lies is worse than no doc: it costs the reader trust and the time to find the truth. Every claim is checked against the code or a command you ran.

---

## 1. Anchor every claim to the code

- Before writing a sentence, find the code, CLI help or config that makes it true.
- Point non-obvious claims at the source: a flag's default at `config.py:31`, a behavior at `cli.py:88`.
- Read the source of truth, not a summary of it: the function body over the docstring, the schema over the README that cites it.

---

## 2. Validate examples by running them

- Run the command you document and paste its real output, trimmed of noise.
- Copy-paste the example into a clean shell; an example that only works with your shell history is broken.
- Pin the versions the example depends on; an unpinned example rots.
- If you cannot run it, mark it unverified rather than guessing the output.

---

## 3. Do not document what does not exist

- No feature that is "planned" written as if present, unless clearly labelled roadmap.
- No flag, endpoint or option you did not see in the code or the CLI.
- Match the exact names: a typo'd flag name is a support ticket.
- When the code and the old docs disagree, the code wins — fix the doc.

---

## 4. Honest changelog

- One entry per user-visible change; skip internal refactors unless they change behavior.
- Say what changed, not "various improvements".
- Mark breaking changes and the migration path explicitly.
- Date the release and link the diff or the PR for readers who want the detail.

---

## 5. Stale text

- When you touch a doc, fix or delete the text the code now contradicts — do not leave old and new side by side.
- A renamed symbol leaves a wake of stale references; grep the name and fix them.
- Commented-out or "was" text belongs in version-control history, not in the page.

---

## 6. What you could not verify

State it plainly: the command you could not run, the environment you lacked, the behavior you inferred from the code but did not execute. An unverified section is a known gap the reader can weigh; a guessed one is a trap.
