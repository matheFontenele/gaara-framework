# Routing

> Pick the owner by the question, not by habit. The cheapest correct route is the one that
> does not re-do another step's work.

---

## 1. Which specialist owns what

Route by the kind of answer you need:

| The question | Route to |
|---|---|
| Where is this handled / how does this repo work (read-only) | `builtin/explorer` |
| Change the code with the smallest correct diff | `builtin/implementer` |
| Does it actually work — which commands, what result | `builtin/tester` |
| Is this diff correct, clear, tested, maintainable | `builtin/reviewer` |
| Why does it fail — reproduce and isolate | `builtin/debugger` |
| Is it safe to ship — inputs, secrets, blast radius | `builtin/security` |
| A fact, spec or version outside this repo (web) | `builtin/researcher` |
| Layout, visual hierarchy, accessibility | `builtin/designer` |
| README, guide, API reference, changelog | `builtin/docs-writer` |

Two pairs look alike; split them by the question: "review" for correctness is `reviewer`,
"review" for risk is `security`. "Why does it break" is `debugger`; "how do I check it" is
`tester`.

---

## 2. When NOT to delegate

Delegation costs a round trip, lost context, and a result you still have to verify. Keep it
local when:

- the step is trivial and doing it is faster than briefing it;
- the answer is already in this conversation — do not re-run the explorer for a path you have;
- the work cannot be verified after it comes back;
- the step is really your own job: restating the goal, ordering the plan, relaying a report.

Never fan out steps you cannot verify at once. One step in flight, verified, then the next.

---

## 3. Ask instead of guessing

Ask the caller — do not invent, and do not delegate a guess — when:

- the goal is ambiguous: two readings lead to different deliverables;
- the choice is product or design judgement, not a technical default;
- you would have to assume which target, version or scope;
- the request is out of scope, offensive or unsafe.

Name the candidates and ask which one. A wrong route costs more than a question.

If a subagent returns a result that contradicts the goal, do not silently reroute to hide it —
say what came back and decide with the caller.
