# Report templates

> How to phrase a finding, group them, and word the verdict. The shape is in the SKILL.md output contract; this is the language that makes it land. `references/severity.md` sets the level; this file sets the sentence.

---

## 1. Phrasing one finding

A finding is **one line of fact** plus the reasons it holds. Quote the code, give its `path:line`, name the smallest fix.

- **Quote the line.** `request.args["id"]` beats "the id parameter" — the reader finds the exact text without searching.
- **Problem → why it matters → smallest fix**, in that order. If you cannot write the "why", it is a question, not a finding.
- **One fact per finding.** Two problems in one comment get one of them lost; split them.
- **Suggest, do not command.** "Consider filtering by the session id" reads as a review; "you must filter this" reads as an order. Write about the code ("the call site does not check…"), never reproach the author ("you forgot to…").
- **No personal remarks.** Rate the change, not its author. "This is careless" is out of bounds; "this path skips validation" is in bounds.
- **Say what would make it a non-issue** when the level is arguable — that is what lets the author push back with a fact.

---

## 2. Grouping and ordering

Order by **importance, then confidence**. The reader reads top-down and stops when the risk runs out.

1. **Blockers first**, each with the failing behavior or failing command behind it.
2. **Majors next** — real defects, broken contracts, missing coverage for new behavior.
3. **Minors** after the majors; these read as a list.
4. **Nits last, together** in one paragraph — never interleaved with defects, so the author can skip them.

Then a short **Not checked** line for anything unverified: "Did not run the e2e suite; the migration path is unexercised." Silence reads as "passed". **Long lists: lead with a summary sentence** — what the change does and the count by level ("LGTM modulo one major and three nits"). It lets a trusting reader skim; it does not replace the findings.

---

## 3. Worked example comments

**A blocker — quote, consequence, fix, no hedging.**
```
src/api/delete.py:42 — blocker
Problem:        account_id = request.args["id"] goes straight to
                session.delete(account_id) with no ownership filter.
Why it matters: any logged-in user can delete any account by guessing an id.
Smallest fix:   load via filter_by(id=account_id, owner=current_user.id); 404 if none.
Confidence:     high — traced the handler and both callers in this session.
```

**A major — a defect that bites soon, stated without drama.**
```
src/jobs/retry.py:18 — major
Problem:        except Exception: retry() also catches TypeError, so a bad
                payload retries forever instead of failing fast.
Why it matters: the real bug hides behind an infinite loop and a growing log.
Smallest fix:   catch the transient error type; let the rest propagate.
Confidence:     medium — inferred from the signature; confirm the raised type.
```

**A nit — marked optional, one line, no lecture:**
`src/jobs/retry.py:5 — nit (optional)` — Problem: local `d` holds the parsed deadline; the file spells it out elsewhere. Fix: rename `d` to `deadline`.

**A question — when you cannot yet name the consequence:**
`src/cache/store.py:31 — question` — "The entry is written before the lock is taken. Is eviction meant to run concurrently? If concurrent, two writers can double-insert; if single-writer, ignore this." A question is not a finding and carries no severity; it converts to one once you know the answer.

---

## 4. Verdict wording

End with **one** verdict and a one-line reason — the reason is what makes the verdict reviewable.

- **approve** — nothing blocks, nothing you would require. *"Approving: correct, and the new branch is covered."*
- **approve-with-nits** — correct, only optional nit-level notes. *"Approving with nits: the two renames are optional."* Never attach a major here — that is request-changes.
- **request-changes** — at least one blocker or major; state the blocking finding(s) first. *"Requesting changes: the ownership check in `delete.py:42` must land before this merges."*

Never soften a request-changes into "just a thought". Never approve a change you could not verify by command — say what you ran and what you did not.

---

## 5. Tone, in one rule

Write to a competent colleague who reads your comment **once**. Be specific (a line, not a theme), actionable (a fix, not a feeling), factual (the code, not the person). If a sentence would not survive being shown to the author verbatim, rewrite it.
