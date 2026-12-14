# Source quality

> A citation is only as good as the source behind it. Rank the source before you repeat its claim; a confident tone is not evidence.

---

## 1. Primary vs secondary

- **Primary:** the thing itself — official docs, a spec or RFC, a changelog, the source code, the issue thread where it was decided, the release notes.
- **Secondary:** someone describing the primary — a blog post, a tutorial, a Stack Overflow answer, an aggregated "best of" page.

Prefer primary. Use secondary to learn the vocabulary and to find the primary; cite the primary when you can reach it.

---

## 2. Credibility signals

| Strong | Weak |
|---|---|
| First-party (the project or its owner) | Third-party rewrite of the first-party |
| Dated, versioned, authored | Undated, unversioned, anonymous |
| Links to its own sources | Asserts without links |
| Specific (a commit, a line, a number) | Vague ("some users report") |

A single anonymous snippet is a lead, not a fact.

---

## 3. Aggregator bias

Search results, "top 10" posts and Q&A aggregators optimize for clicks and recency, not accuracy. They:

- restate an older primary source, sometimes wrong or stale;
- drop the version and date the primary carried;
- launder a forum guess into confident prose.

Treat them as pointers. Follow the link to the primary before you cite.

---

## 4. Date and version

- A version-sensitive claim (an API, a flag, a behavior) must match the version in play.
- Check that the source is *about* that version, not merely published near it.
- "Latest" in a 2019 post is not latest today.

---

## 5. When a source may be stale

Flag and down-rank when: the doc is undated; it predates the version you use; the project has since shipped a major version; the behavior lives in a fast-moving area (security, cloud APIs, browsers). Re-query for a newer primary; if none exists, say the evidence is old and lower your confidence.

---

## 6. Independence

Two sources are independent when neither derives from the other. A changelog and a blog quoting that changelog are one source, not two. For a load-bearing claim, find the second party: a different author, a different project, or a reproduction you can run.
