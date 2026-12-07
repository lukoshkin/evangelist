## Solo doc schema

Applies to projects whose instruction file says `Doc schema: solo`: work is
tracked in a roadmap, usually by a single maintainer (an issue tracker is
optional). Living app docs, if any, follow "Living app docs".

### Roadmap tracking

When a project maintains a roadmap, keep it current as you work.
Two shapes are supported — pick by project size:

- **Folder form (recommended once a project has phase history).**
  `docs/roadmap/README.md` is the scannable forward-looking front
  page (the four `##` sections below). `docs/roadmap/phases.md`
  is the long-form, phase-by-phase technical narrative — the
  cold-resume handoff log: what each phase built, where the code
  lives, the decisions made along the way. Distinct from
  `## Recently shipped` (curated trim of ~10) and `git log` (raw
  commit history): `phases.md` is the curated story.
- **Flat form (small or brand-new projects).** A single
  `docs/ROADMAP.md` carrying just the four `##` sections. Promote
  to the folder form once the phase-by-phase narrative would start
  bloating the trailing-10 trim.

Rules (apply to either shape):

- **Starting a feature:** move the entry into `## Now`.
- **Finishing a feature:** move it to `## Recently shipped` and trim
  that tail to ~10 entries; older entries fall off into `git log` /
  `changelog.md`. **Folder form:** when a milestone fully ships,
  append a narrative summary to `phases.md` before letting the
  trim drop the entry, so the deep context survives.
- **Route deferred work by what it is — `## Later` is for ideas only.**
  Surfacing mid-discussion ("that's a v1.2 thing", "we'll do that
  later"), append silently and list the additions in the end-of-turn
  summary so the user can prune:
  - *Product idea / direction* → `## Later`, one line (≤3 wrapped
    lines) plus a link to the source.
  - *Concrete bug or task* (has a code location, a repro, a fix) →
    the project's issue tracker; `## Later` gets at most a one-line
    pointer, usually nothing.
  - *Deferral within a spec's scope* → that spec's `v1.1` / `Open
    items` section. `## Per-feature deferred work` indexes those
    sections, never duplicates them.
- **Issue tracker access varies by machine.** Use whatever the repo's
  tracker (GitHub, Bitbucket, Jira, GitLab) is reachable through on
  this machine: a CLI (`gh`, `glab`, `acli`), an MCP server, or an
  existing helper script. Don't install tools, ask for tokens or
  hand-roll API calls just to file an item. If nothing works, add it
  to `docs/roadmap/backlog.md` (committed; `# Backlog` then one
  `## <title>` per item: a few lines of context and links) and say so
  in the summary. The backlog stands in for the tracker until a
  machine with access moves the items over and deletes them; a repo
  with no tracker at all keeps its backlog there for good.
- **Budget, checked by `~/.claude/scripts/check_roadmap.py`** (runs as
  a hook after every roadmap edit and at session start): file ≤ 250
  lines, `## Now` ≤ 8 entries, `## Recently shipped` ≤ 10,
  `## Later` ≤ 30. A repo may override in its roadmap with
  `<!-- roadmap-limits: now=8 later=30 lines=250 stale_days=14 -->`.
  When the hook reports overage, prune in the same change; don't
  postpone (on a `tier=lean` machine the hook only notes it, and pruning
  waits for a dedicated cleanup with `/roadmap-sync`). Delete shipped/obsolete entries; move the rest per the
  routing rule above.
- **Staleness.** A `## Now` entry untouched for 14+ days (by
  `git blame`) is stale. The session-start hook lists them; raise them
  with the user once and ask: back to `## Later`, to the tracker, or
  into the shared waiting entry. Don't move them unasked.
- **Entry length.** A `## Now` entry is at most ~6 lines: status, the
  next step or blocker, links. `## Recently shipped` entries are 2–4
  lines. Verification evidence (test counts, run IDs, review rounds,
  repair history) goes in the plan, spec or `phases.md`, never the
  roadmap. Update an entry by rewriting it, not by appending
  sentences. Work whose code is done but waits only on deployment or
  owner steps/decisions is grouped into one shared `## Now` entry
  ("Waiting on owner"), not one entry each.
- **No prose inside sections.** Conventions live in the file's header
  (or HTML comments); sections hold only `- ` entries.
- **Commits made outside Claude** (Codex, by hand) bypass the hooks.
  Where that happens, add a git pre-commit hook that runs
  `python3 ~/.claude/scripts/check_roadmap.py --check` (guarded by
  `[ -f ... ] || exit 0` so machines without the script still commit).
- **`phases.md` format.** Each entry is `## YYYY-MM-DD — Title` (date
  the work landed), then a `Tags: a, b` line from the project's tag
  list, then the narrative; `###` only for sections inside an entry.
  Append new entries at the end. Keep a short format + reading note
  in the file's header.
- **Reading `phases.md`.** Never read it whole once it passes ~300
  lines. List entries with `grep -nE '^## [0-9]{4}-' docs/roadmap/phases.md`,
  find by topic with `grep -n -B1 -E '^Tags:.*\b<tag>\b'`, then read one
  entry with
  `awk '/^## <date> — <title prefix>/{f=1;print;next} /^## /{f=0} f'`
  (or `sed -n` over its line range).

If a project has no roadmap, do not auto-create one — same rule
as the architecture-doc convention.

**On `/init` in a new repo**, ask whether to scaffold the roadmap
(folder form by default — fall back to flat `docs/ROADMAP.md` only
if the user prefers it) and `docs/architecture/` (the latter via
the `init-docs` skill). Don't create either without confirmation.

The scaffolded `docs/roadmap/README.md` should ship with the four
`##` sections empty under one-line descriptions of what each
section means (so the structure is self-documenting). The
scaffolded `docs/roadmap/phases.md` should ship as a short header
explaining that it's the long-form, phase-by-phase handoff log
for resuming the project cold — populated as milestones land, not
all at once.
