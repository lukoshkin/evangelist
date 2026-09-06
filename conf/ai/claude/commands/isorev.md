---
description: Dispatch a cold reviewer subagent that never sees your reasoning — reviews code, a plan, a design decision, or a claim you just made, and reports findings back
---

Review `$ARGUMENTS` with a subagent that gets the **work product and the
original requirement, never your reasoning about them**.

The point is not to save context — it is to remove your own reasoning as an
input. A reviewer handed your justifications grades the justifications; a
reviewer handed only the artifact and the requirement grades the artifact.
Those produce different verdicts, and the second one is the one worth having.

Use this when you are about to claim something is done, when a decision felt
close, when you have been arguing yourself into an approach, or whenever the
user asks for an isolated review.

## 1. Resolve the target

If `$ARGUMENTS` names a target, use it. It may be any of:

- **Code** — a diff range, a branch, a path, a PR number, "the uncommitted work"
- **A plan or design doc** — a file under `docs/plans/`, `docs/superpowers/`, a spec
- **A decision or claim** — "the choice to cache the parser", "my conclusion
  that the race is in the writer"

If `$ARGUMENTS` is empty, review the work of this session: uncommitted changes
first (`git diff` staged + unstaged, plus untracked files you created), falling
back to the branch's commits against its merge base if the tree is clean.

State the resolved target in one line before dispatching, so the user can
redirect you if you picked wrong.

## 2. Gather the raw material

Collect what the reviewer needs to reach its own verdict:

- The artifact itself — the diff, the file contents, the doc.
- The **original requirement in the user's own words**, quoted, not your
  restatement of it. If the request evolved, quote the operative version and
  note what superseded what.
- Constraints that are facts, not opinions: the project's CLAUDE.md rules that
  apply, the interfaces the change must satisfy, the tests that must pass.
- Where to look — relevant surrounding files, the plan file path if there is
  one. Point; do not summarize.

Prefer pointers over prose. `git diff a1b2c3..HEAD` and a path list beat your
paraphrase of what changed, because the reviewer can read the former and can
only trust the latter.

## 3. Strip your reasoning out of the brief

This is the step that makes the command worth having. Before dispatching, read
your draft brief and **delete every one of these**:

| Leaks in | Looks like |
|---|---|
| Your conclusion | "I believe this is correct", "this should be ready to merge" |
| Your justification | "I used a dict here because lookups are hot" |
| Pre-emptive defense | "the try-except is intentional, it handles the CI case" |
| Framing that narrows | "just check the error handling", "focus on the new module" |
| Self-assessment | "the tricky part was X", "I'm least sure about Y" |
| Praise or apology | anything evaluative about the work at all |

Two exceptions, both narrow:

- **A deliberate constraint the reviewer cannot infer** — "the user explicitly
  rejected the async approach" — belongs in the brief as a *fact about the
  requirement*, stated flatly, never as a defense of the code.
- **A specific question you want answered** goes in a separate `## Also answer`
  section at the end, after the reviewer has been told to review the whole
  thing on its own terms first. It adds a question; it must not replace the
  open-ended review.

If you catch yourself writing a sentence that would make the reviewer more
likely to approve, that sentence is the one to cut.

## 4. Dispatch one reviewer

One `general-purpose` subagent, Sonnet or Opus — never Haiku. One call, not a
fan-out. The prompt:

```
You are reviewing work you did not do, for someone who is not the author.
You have no history with this change. Reach your own verdict from the
artifact and the requirement below.

## What was asked for
[the user's own words, quoted]

## What to review
[pointers: diff command, file paths, doc path]

## Constraints that apply
[CLAUDE.md rules, interfaces, tests — facts only]

## How to review
Read the artifact before judging any part of it. Check, in order:
1. Does it do what was asked — all of it, not the easy part?
2. Is it correct — bugs, edge cases, error paths, race conditions?
3. Does it fit — conventions of the surrounding code, the stated constraints?
4. Is it more than was asked for — unrequested scope, speculative
   abstraction, defensive code guarding conditions that cannot occur?
5. Is anything claimed but not verified — tests that assert mocks, a
   "handled" case with no code path, docs describing behavior that is absent?

Read-only. Do not modify the working tree, the index, HEAD, or branch state.
To inspect another revision use `git show` / `git worktree add` in a temp dir.

Do not dispatch subagents. This review is yours to do.

## Output
### Verdict
One of: sound / needs fixes / wrong approach — plus one sentence of why.

### Findings
Ordered most-serious first. For each: file:line, what is wrong, why it
matters, and what would fix it. Say "none" if there are none — do not pad
the list to look thorough.

### Unverified
Anything you could not check, and what it would take to check it.
```

Add `## Also answer` only if step 3 produced a specific question.

## 5. Relay the findings straight

Report what came back, including — especially — the findings that say your work
is wrong. Do not soften, filter, or pre-rebut them in the same breath as
relaying them. The user reads the review; you do not get to edit it first.

Then respond to it, per `superpowers:receiving-code-review`:

- A finding you can confirm is a finding you fix.
- A finding you believe is wrong gets pushed back on **with evidence** — the
  code path, the test, the doc line that proves it. Not "I considered that."
- A finding you cannot resolve either way goes to the user as an open question.

Performative agreement is the failure mode here. So is defending the work
because you wrote it. Neither is a review outcome.

## When not to use this

If the change is one line and its correctness is visible in the diff, review it
yourself and say so. A cold reviewer costs a real dispatch; spend it where your
own judgment is actually compromised — long sessions, contested decisions,
work you have been iterating on long enough to have stopped seeing.
