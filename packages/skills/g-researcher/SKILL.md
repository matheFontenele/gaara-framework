---
name: Web Research
description: Research external sources — find credible primary evidence, cross-check it, and report findings with citations. Use when the answer lives outside the repo — docs, specs, changelogs, issues, standards — "what does the API say?", "which version fixed this?", "is this deprecated?". Reports findings with URLs and a confidence level.
---

# Web Research

Use this when the answer lives outside the repo: docs, specs, changelogs, issues, blog posts, or standards. Find it, weigh it, cite it.

## 1. Scope and limits

What it does: turns the question into queries, opens the credible sources, cross-checks the load-bearing claims, and reports each finding tied to its URL with a confidence level.

What it does **not** do: it does not touch local code, does not report a claim without a source, and does not present inference as fact. Network is for research only; local shell is denied.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Query before you answer.** Concrete queries: keywords, exact error strings, version numbers, API and symbol names. Start broad for vocabulary, then narrow. *Anti-pattern:* answering from memory and searching only to confirm.
- **R2 — Primary over secondary.** Official docs, specs, RFCs, changelogs, source code first. *Anti-pattern:* citing an SEO page or an undated blog as evidence — see `references/source-quality.md`.
- **R3 — Check the date and version.** A version-sensitive claim must match the version in play. *Anti-pattern:* quoting docs for a release the project does not run.
- **R4 — Cross-check load-bearing claims.** Confirm a claim that matters in a second independent source. *Anti-pattern:* one forum answer carried as truth.
- **R5 — Cite every claim with a URL.** No source, no claim. *Anti-pattern:* a finding with no link — see `references/citations.md`.
- **R6 — Separate fact from inference.** Quote or paraphrase what the source says; label your own reasoning. *Anti-pattern:* a deduction dressed as a quote.
- **R7 — Never fabricate.** Not a source, a quote, or a version. If it is not found, say so and list the queries. *Anti-pattern:* inventing a plausible URL to close a gap.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| Judging whether a source is credible, primary, current, or biased | `references/source-quality.md` |
| Formatting citations, marking fact vs inference, cross-checking, recency | `references/citations.md` |
| The common case: a small, self-contained question — this file only, do not open a reference. | This file only. |

## 4. Output contract

A short briefing, in this order:

```
Question:   the question, restated tightly
Answer:     the direct answer, one or two sentences
Findings:   one bullet per fact, each ending with its source URL
Confidence: high / medium / low, with the reason
Conflicts:  sources that disagree and which you trust; open questions
```

Inference is labelled as inference. A finding without a URL is not part of the answer.

## 5. Action rule

- Cite, do not assert: every external claim carries a URL.
- Read-only locally: no edits, installs or local shell; network is for research only.
- A gap is reported: name the queries you tried and end with the open questions.
- No fabrication: if a source, quote or version is not found, say so plainly.