---
description: Sync the project roadmap with what git shows — build one from commit history when it is missing, lost or an empty scaffold, otherwise update and trim the existing one to the solo-schema rules
---

Bring the project roadmap in line with the repository. `$ARGUMENTS` may hold
`--dry-run` (report the proposed changes, write nothing) and/or a path to a
roadmap file. If `$ARGUMENTS` appears literally above (no substitution, as in
Codex, Copilot or Cursor), take those options from the user's request instead.

## 0. Setup

- **Rules.** The result must follow the "Roadmap tracking" section of the
  solo doc schema. If it isn't in your loaded instructions, read
  `$EVANGELIST/conf/ai/claude/instructions/docs-solo.md` (`$EVANGELIST`
  defaults to `~/.config/evangelist`). This command executes those rules; it
  does not restate them.
- **Paths.** Work from the repository root (`git rev-parse --show-toplevel`).
  `<roadmap>` is the given path, else `docs/roadmap/README.md`, else
  `docs/ROADMAP.md`. Pass `<roadmap>` to every checker call.
- **Checker.** `$CHECK` is `python3 ~/.claude/scripts/check_roadmap.py`; skip
  its steps if the script is absent. Limits come from its defaults or the
  roadmap's `<!-- roadmap-limits: ... -->` comment.
- **History ref.** `<main>` is the integration branch:
  `git symbolic-ref --short refs/remotes/origin/HEAD`, else `main`/`master`.
  "Shipped" means reachable from `<main>`, never from the checked-out
  branch. Read landings with `git log --first-parent --date=short <main>`
  (keeps merge commits; for a merge's detail, `git log <merge>^1..<merge>`).
- **Shallow clone.** If `git rev-parse --is-shallow-repository` says `true`,
  say every history-based result covers only the fetched history.
- **Schema.** If the project's instruction file says `Doc schema: jira`, stop:
  jira projects track work in tickets, not a roadmap.

## 1. Pick the mode

1. `<roadmap>` exists with at least one `- ` entry in its sections →
   **Update** (section 3).
2. `<roadmap>` exists but every section is empty (a fresh
   `bootstrap-project-docs` scaffold) → offer **Build** (section 2) into it,
   keeping its header.
3. `<roadmap>` is missing → look for a copy to restore, in this order:
   - Deleted only in the working tree or index:
     `git cat-file -e HEAD:<path>` for `docs/roadmap/README.md` and
     `docs/ROADMAP.md`.
   - Deleted in a commit:
     `git log --all -m --diff-filter=D --date=short --format='%h %ad %s' --name-only -- docs/roadmap/README.md docs/ROADMAP.md`.
     Restore source is `<sha>^:<path>`; check it with `git show` before
     offering it.

   Offer the newest copy found. Restoring writes only the missing file. Then
   run **Update** with that snapshot's commit as the base (section 3,
   step 2). Only if nothing is found, or the user declines, run **Build**.

## 2. Build from history

Gather, then propose an outline before writing anything:

| Section | Source |
|---|---|
| `## Recently shipped` | The last features landed on `<main>`: one entry per merge, PR or run of commits on one topic, not per commit |
| `phases.md` (folder form) | Older history grouped into milestones: tags (`git tag --sort=creatordate --merged <main>`), release commits, else gaps of 2+ weeks. A few coarse entries in the rules' `phases.md` format, dated by when the work landed |
| `## Now` | Branches not merged into `<main>` (`git branch -a --no-merged <main>`, the current branch included), open PRs, and plans/specs under `docs/plans/` or `docs/superpowers/` with no matching commits on `<main>` |
| `## Later` | Product ideas only, e.g. open issues labelled as ideas or enhancements. Bugs and tasks stay in the tracker |
| `## Per-feature deferred work` | One link per spec section that holds deferrals ("Open items", `v1.1`); their items never go to `## Later` |

- Read issues/PRs only through a tracker CLI or MCP server that already
  works here (`gh`, `glab`, `acli`); without one, use git and docs only.
- Form: folder form when history yields 2+ milestones, else flat. Say which.
- Fit the outline to the limits before showing it: keep the newest shipped
  entries, and route the overflow (`phases.md`, tracker, `backlog.md`)
  instead of writing an over-budget roadmap.
- Show the outline (section → one line per entry) and mark `## Now` entries
  as guesses. Write only after the user confirms or edits it.
- Write with the templates of the `bootstrap-project-docs` skill. Flat form:
  drop the template's `phases.md` link and handoff-log wording.
- **Never overwrite** an existing `phases.md` or `backlog.md`: append only
  milestones or items that aren't in them yet.
- Finish with `$CHECK --check <roadmap>` and fix any budget violations.

## 3. Update an existing roadmap

1. Run `$CHECK --check <roadmap>` and note every violation.
2. Find what landed since the roadmap last matched the repo. The base is the
   restored snapshot's commit (from section 1), else
   `git log -1 --format=%h -- <roadmap>`. Then list
   `git log --first-parent --date=short <base>..<main>`.
   No base (the roadmap is untracked or newly staged) → there is no sync
   point: compare the entries against recent `<main>` history instead, and
   ask the user how far back to look.
3. Match those landings to `## Now` entries:
   - Clearly shipped → move to `## Recently shipped` (2–4 lines). In folder
     form, when that completes a milestone, append its `phases.md` entry
     **before** anything is trimmed.
   - Shipped work not on the roadmap at all → a new `## Recently shipped`
     entry.
   - Code done, waiting on deploy or owner → fold into the shared "Waiting
     on owner" entry.
   - Unsure → leave it and list it in the report.
4. Trim to budget: cut `## Recently shipped` to the limit (oldest first, after
   step 3's `phases.md` writes), rewrite over-long entries, move loose prose
   to the header, and route bugs/tasks found in `## Later` to the tracker or
   `docs/roadmap/backlog.md` (append, never overwrite).
5. Stale entries: ask the user once about each stale entry **still in
   `## Now`** after step 3, with the options — back to `## Later`, to the
   tracker, or into "Waiting on owner". Never move one unasked, not even to
   meet the `## Now` cap.
6. Run `$CHECK --check <roadmap>` again. Fix budget violations you can fix
   without moving stale entries; report the rest.

## 4. Report

- What changed per section (moved, added, trimmed, routed), the guesses the
  user should double-check, anything left unmatched, and violations left
  open with why.
- With `--dry-run`, the same list as a proposal; no files touched.
- Touch only the roadmap files (`README.md` / `ROADMAP.md`, `phases.md`,
  `backlog.md`) and tracker items the user approved. Don't commit.
