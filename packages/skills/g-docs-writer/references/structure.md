# Structure

> The reader arrives with a need, not a document in mind. Pick the need, then the document that fits it — a tutorial that drifts into reference helps no one.

---

## 1. Diátaxis: four needs, four documents

| Doc | Answers | Shape | Reader |
|---|---|---|---|
| Tutorial | "teach me by doing" | a guided path to one result | learning |
| How-to | "how do I do X?" | steps to a goal, no teaching | has a task |
| Reference | "what exactly is X?" | complete, structured, factual | at the keyboard |
| Explanation | "why is it like this?" | discussion and tradeoffs | understanding |

Do not blend two in one document. A how-to that stops to explain the design loses the reader mid-task; move the explanation to its own page and link it.

---

## 2. One doc, one purpose

- State the purpose in the first sentence: "This guide shows how to deploy the service."
- If you cannot name the single purpose in one line, it is two documents.
- Keep the audience constant; a page for beginners and a page for maintainers are two pages.

---

## 3. Anatomy of a README

The README is the front door. The common order:

1. **Name** and a one-line what-it-is.
2. **Why** — the problem it solves, in a sentence.
3. **Install** — the shortest command that works.
4. **Quickstart** — the smallest runnable example, copy-paste, with its output.
5. **Common tasks** — links to the how-tos.
6. **Where to go next** — docs, examples, contributing.
7. **License** and status, if relevant.

Put the value and the quickstart above the fold; push architecture and history to the end or to an explanation page.

---

## 4. Order within a page

- Lead with the answer, then the detail: the code block first, the caveats after.
- One idea per section; a heading that does not help the reader scan is noise.
- Progressive disclosure: simplest correct form first, then the options and edge cases.
- Cross-link the sibling document rather than duplicating a paragraph of it.

---

## 5. Choosing when it is unclear

Ask what the reader is doing: *learning*, *performing a task*, *looking up a fact*, or *understanding a why*? That answer picks the Diátaxis quadrant, and the quadrant picks the structure. When a page straddles two, split it and link the halves.
