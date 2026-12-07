---
name: bootstrap-project-docs
description: Use when bootstrapping a new project's documentation scaffolding, when running `/init` in a fresh repo that lacks `docs/roadmap/`, `docs/architecture/` or `docs/tickets/`, or when the user asks to "scaffold the project docs", "set up the roadmap structure", "init the doc folders". Picks the doc schema (solo = roadmap, jira = tickets + uncategorized), creates its starter files plus `docs/architecture/` under either schema, then adds a pointer block naming the schema and the project's AI tools to the project's instruction file (the one tool's own file, or the shared `AGENTS.md` plus per-tool bridges when several tools work on the project).
---

# Bootstrap Project Docs

Stamp out the documentation scaffolding for a new project. The schema
decides how work is tracked (see "Doc schemas" in the global
instructions):

- **solo** — work tracked in a roadmap, usually by a single maintainer
  (the templates below).
- **jira** — team work tracked in Jira: `tickets/` + `uncategorized/`
  under `$JIRA_DOCS_DIR`, or the repo's gitignored `docs/` when unset
  (see "Jira schema" below).

Living app docs (`docs/architecture/`, and `docs/app-usage/` when the app
has end users) are independent of the schema: offer the architecture
skeleton under either one.

The solo scaffolding:

- **`docs/roadmap/README.md`** — forward-looking front page with the four
  `## Now` / `## Recently shipped` / `## Later` / `## Per-feature deferred
  work` sections (empty under self-documenting placeholders).
- **`docs/roadmap/phases.md`** — long-form, phase-by-phase handoff log for
  resuming the project cold. Populated as milestones land.
- **Project pointer block** in the project's instruction file (picked
  per AI tool in Step 2) — appended (or seeded fresh if absent) so future
  Claude sessions discover the scaffolding.

Under either schema:

- **`docs/architecture/README.md`** — aggregator skeleton with the
  `Topic Index` table headers; topic files get added later as the design
  takes shape.

The roadmap convention itself lives in the user's global CLAUDE.md
("Roadmap tracking" section). This skill is the executor that knows the
template content.

## When to Use

- User types `/bootstrap-project-docs` or asks to "scaffold the project
  docs", "set up the roadmap", "init the doc folders".
- During `/init` in a new repo: per the global CLAUDE.md convention,
  `/init` asks whether to scaffold these structures. If the user
  confirms, invoke this skill.
- After moving away from a single-file `docs/ROADMAP.md` to the folder
  form (`docs/roadmap/`): this skill bootstraps the folder shell, then
  the operator manually moves the existing content in.

## When NOT to Use

- The repo already has `docs/roadmap/README.md` AND
  `docs/architecture/README.md`. Don't re-stamp; warn the user the
  scaffolding is already present.
- The user explicitly asks to bootstrap *only one* of (roadmap,
  architecture) — write only the requested one. The skill is composable.
- For a tiny project that genuinely doesn't need the folder form, the
  user may prefer a flat `docs/ROADMAP.md`. Confirm first.

## Procedure

### Step 1: Detect existing scaffolding

Work from the repository root (`git rev-parse --show-toplevel`): every
path in this skill is relative to it. Scaffold a subdirectory (a monorepo
package) only when the user asks for that explicitly.

Check for each target:

```sh
test -f AGENTS.override.md && echo "AGENTS.override.md exists"
test -f docs/roadmap/README.md && echo "roadmap exists"
test -f docs/roadmap/phases.md && echo "phases exists"
test -f docs/architecture/README.md && echo "arch exists"
test -f CLAUDE.md && echo "CLAUDE.md exists"
test -f AGENTS.md && echo "AGENTS.md exists"
test -f .github/copilot-instructions.md && echo "copilot-instructions exists"
```

For each that already exists, **do not overwrite**. Either skip that
target, or — if the user explicitly asked to refresh — show a diff and
ask before writing.

### Step 2: Pick the schema and confirm scope

Pick the schema: an existing `Doc schema:` line in `CLAUDE.md`, `AGENTS.md` or
`.github/copilot-instructions.md` wins;
then existing docs (`docs/roadmap/` or `docs/ROADMAP.md` → solo,
`docs/tickets/` → jira); then the machine's default, the `docs=` key in
`${XDG_STATE_HOME:-~/.local/state}/evangelist/ai-profile` (first value;
`solo` when absent). If the folders and the default disagree, or `docs=`
lists both, ask.

Pick the AI tools: an existing `AI tools:` line wins; then repo signals
(`CLAUDE.md`/`.claude/` → claude, `.codex/` → codex, `.cursor/` →
cursor, `.github/copilot-instructions.md` → copilot; a bare `AGENTS.md`
says nothing about the tool, since Codex, Cursor and Copilot all read
it); then the machine's `ai-tool` state file (same directory; `all`
there says nothing about the project). Confirm the list with the user:
the machine having a tool installed doesn't mean the project uses it.

**Declarations live in one file**, the target below. If another
instruction file already carries a different `AI tools:` or
`Doc schema:` line (e.g. `AI tools: claude` in `CLAUDE.md` when Codex is
being added), show both and ask which is right before writing; with the
user's OK, remove the stale line so later sessions can't read the wrong
one.

**The target file** for the pointer block:

| Project uses | Pointer block goes to | Bridges |
|---|---|---|
| claude only | `CLAUDE.md` | — |
| codex or cursor only | `AGENTS.md` | — |
| copilot only | `.github/copilot-instructions.md` | — |
| several | `AGENTS.md` | `CLAUDE.md`: an `@AGENTS.md` line under its heading; `.github/copilot-instructions.md`: "Follow the project rules in `AGENTS.md`." |

Add only the bridges for tools in the list, creating a tool's file if
absent. If a tool's file already exists with rules that differ from
`AGENTS.md`, don't add its bridge: list the differences for the user and
add it once they've reconciled the files. Tell them the conflict is live
either way: Copilot reads `CLAUDE.md`, `AGENTS.md` and its own file
together, so the setup isn't consistent until the rules agree.

If a non-empty `AGENTS.override.md` exists, Codex reads it instead of
`AGENTS.md`: say so before writing, and let the user choose where Codex
should get the pointer block.

Links inside the pointer block are relative to the file it lands in:
under `.github/` prefix them with `../` (e.g. `../docs/roadmap/README.md`).

Before writing anything, show the user:

- The chosen schema and AI tools.
- The files about to be created (full paths).
- For the target file: whether you'll *append* a pointer block (file
  exists) or *create* a minimal seed (file absent).
- A reminder that the templates ship empty — the user fills the
  sections as work proceeds. No project-specific content is invented.

Ask one question if anything is ambiguous (e.g., "Folder form
(`docs/roadmap/`) or flat (`docs/ROADMAP.md`)?"). Otherwise proceed.

### Step 3: Write the artefacts for the chosen schema

- **solo:** `docs/roadmap/README.md`, `docs/roadmap/phases.md`, the
  solo pointer block.
- **jira:** the two index files and the jira pointer block from "Jira
  schema" below; no roadmap files.
- **either:** `docs/architecture/README.md` if confirmed in Step 2.

Use the templates in the next section verbatim, only substituting the
indicated placeholders and keeping the one architecture status pointer
that matches the schema (drop the others and their comments).

### Step 4: Report

End with a short summary (for jira, list the index files instead of
the roadmap ones, and replace the roadmap "Next" line with "Start a ticket
with `/jira-bootstrap <KEY>`"):

```
Bootstrapped:
- docs/roadmap/README.md (4 sections, all empty under placeholders)
- docs/roadmap/phases.md (header only — fill as phases land)
- docs/architecture/README.md (Topic Index empty — add rows as docs appear)
- <target file from Step 2> (pointer block {created | appended}; AI tools: <list>)
- Bridges: <file → written | withheld (why)> for each other listed tool, or "none"

Next:
- Drop your first roadmap entry under `## Now` when you start work.
- The repo already has history? `/roadmap-sync` can fill the roadmap from it.
- When you write your first architecture doc, add a row to the Topic
  Index in docs/architecture/README.md.
```

## Templates

### `docs/roadmap/README.md`

```markdown
# Roadmap

> Forward-looking status. What's in flight (`## Now`), what shipped
> recently (`## Recently shipped` — ~10 trailing entries; older
> entries fall off into `git log` and live narrative summaries in
> [`phases.md`](phases.md)), out-of-scope-but-noted ideas
> (`## Later`), and per-spec deferred work indexed under
> [`## Per-feature deferred work`](#per-feature-deferred-work).
>
> Long-form handoff context — phase summaries, decisions, the spec
> chain — lives in [`phases.md`](phases.md) (the deep dive). This
> file is the scannable front page.

## Now

<!-- Features currently being implemented (≤ 8 entries, ≤ ~6 lines
each). Work waiting only on deployment or owner steps shares one
"Waiting on owner" entry. Entries untouched 14+ days are flagged as
stale at session start. -->

## Recently shipped

<!-- Trim to ~10 trailing entries. When a milestone fully lands,
append a narrative summary to phases.md *before* dropping it off
this trim — that's how the deep context survives. -->

## Later

<!-- Product ideas only, one line each (≤ 30 entries). Concrete bugs
and tasks go to the issue tracker (or docs/roadmap/backlog.md when no
tracker is reachable); spec-scoped deferrals go into the spec. Remove
entries that have shipped or no longer match the codebase. -->

## Per-feature deferred work

<!-- Per-spec `v1.1` / `v1.2` / `Open items` sections stay inside
the spec docs themselves. This table just indexes where to find
them, so the roadmap doesn't duplicate spec content. -->

| Spec | Topic | Where to look |
|------|-------|---------------|
```

### `docs/roadmap/phases.md`

```markdown
# Phases — long-form handoff log

> The deep, phase-by-phase technical narrative for resuming this
> project cold: what each phase built, where the code lives, the
> key decisions made along the way.
>
> Populated as milestones land, not all at once. Distinct from the
> [roadmap front page](README.md) (which carries
> `## Now` / `## Recently shipped` / `## Later`) and from `git log`
> (raw commits): this file is the curated story.
>
> **Format.** Each entry is `## YYYY-MM-DD — Title` followed by a
> `Tags:` line; `###` only inside an entry. Append new entries at the end.
>
> **Don't read this file whole once it grows.** Index:
> `grep -nE '^## [0-9]{4}-' docs/roadmap/phases.md`; by tag:
> `grep -n -B1 -E '^Tags:.*\b<tag>\b' docs/roadmap/phases.md`; one entry:
> `awk '/^## <date> — <title prefix>/{f=1;print;next} /^## /{f=0} f' docs/roadmap/phases.md`.

<!-- First phase entry template (delete this comment block when
writing your first real entry):

## YYYY-MM-DD — Phase 1: <name>
Tags: <area>, <area>

One-paragraph summary of what shipped. Key code paths:
`src/...` , `web/...` . Decisions made and *why*. Open
follow-ups carried into the next phase.
-->
```

### `docs/architecture/README.md`

```markdown
# Architecture

<!-- 1-2 sentence overview of what this documentation set covers,
typically the load-bearing decisions and the file paths that
implement them. -->

<!-- Status pointer: keep only the line matching this project. -->
<!-- solo, folder form: -->
For the current status of the project (which phase is done,
what's next), read [`docs/roadmap/README.md`](../roadmap/README.md)
first; the deeper phase-by-phase narrative is in
[`docs/roadmap/phases.md`](../roadmap/phases.md).
<!-- solo, flat form: -->
For the current status of the project, read
[`docs/ROADMAP.md`](../ROADMAP.md) first.
<!-- jira: -->
Work in flight is tracked per Jira ticket; see the project's
instruction file for where ticket docs live.

## Topic Index

| Topic | Description | Key Files |
|-------|-------------|-----------|
<!-- | [Example](example.html) | Brief one-line description | `src/path/to/file.py`, `src/other.py` | -->

## Convention

Topic files in this directory are authored as HTML once they have
enough structure to benefit from inline CSS, tables, collapsibles,
or inline SVG (see the user-global doc convention). Aggregator
`README.md` stays Markdown so `init-docs` / `upd-docs` can parse
the Key Files column.
```

### Jira schema

The layout and rules are in "Jira doc schema" in the global
instructions; bootstrap only lays the root down. `<root>` is
`$JIRA_DOCS_DIR` when set, else `docs/`.

- Create `<root>/tickets/README.md` and `<root>/uncategorized/README.md`
  if missing (under `$JIRA_DOCS_DIR` they may already exist from another
  project: leave them). Each is `# Tickets` / `# Uncategorized`, one line
  on what belongs there, and an empty index table:
  `| Key | Type | Title | Repos | Status | Updated |` and
  `| Repo/name | Title | Status | Updated |`.
- When `<root>` is `docs/`, append `docs/tickets/` and
  `docs/uncategorized/` to the repo's `.gitignore`.
- Ticket folders are not pre-created; they appear as work starts.

Pointer block, instead of the solo one:

```markdown
## Project documentation

Doc schema: jira

Ticket and branch docs live in `$JIRA_DOCS_DIR` (or the gitignored
`docs/`): `tickets/<KEY>/README.md` is the resume entry point.
```

Add the architecture line from the solo block when `docs/architecture/`
was created.

### AI tools lines (every pointer block)

Right after the `Doc schema:` line, add `AI tools: <comma list>` (e.g.
`AI tools: claude, codex`). With more than one tool, append this stub
after the pointer block; the user fills the roles:

```markdown
## AI roles

<!-- Which tool does what in this project (e.g. "codex: image
generation; claude: implementation and subagents"), which changes need
a cross-review and by which tool, and where handoff notes go. The
general rules are in "Working alongside other AI tools" in the global
instructions. -->
```

### Pointer block (solo)

Both pointer blocks go into the target file (see Step 2). If it exists,
**append** the block at the end (preceded by a blank line); never
overwrite or restructure existing content.

If the target file is absent, **create** it with just this block (plus a
single top-of-file heading (`# CLAUDE.md`, `# AGENTS.md` or `# Copilot instructions`) and a one-line description
the user can fill in later).

```markdown
## Project documentation

Doc schema: solo

- **Forward-looking status** — what's in flight, what shipped recently,
  what's deferred: [`docs/roadmap/README.md`](docs/roadmap/README.md).
- **Long-form phase-by-phase narrative** (the cold-resume handoff log,
  read this when picking up the project): [`docs/roadmap/phases.md`](docs/roadmap/phases.md).
- **Architecture docs** (mid-depth design, one topic file per
  concern): [`docs/architecture/`](docs/architecture/).
```

## Anti-Patterns

- **Don't invent project-specific content for the templates.** The
  scaffold ships empty under self-documenting placeholders; the
  operator fills sections as work proceeds. Do not pre-populate
  `## Now`, `## Recently shipped`, or `## Per-feature deferred
  work` with guesses based on the repo's current state — that's
  `/roadmap-sync`, not bootstrap.
- **Don't overwrite an existing `docs/roadmap/README.md`,
  `phases.md`, `architecture/README.md`, or any instruction file.** Skip the
  ones that exist, or ask the user before replacing.
- **Don't append the pointer block to an instruction file
  that already references `docs/roadmap/`, `docs/tickets/` or
  `JIRA_DOCS_DIR`.** Grep first; if a pointer is already present, only
  add the `Doc schema:` / `AI tools:` lines when they're missing.
- **Don't move existing content between instruction files.**
  If several exist and their rules differ, list the differences for the
  user instead; merging them is a separate, confirmed change.
- **Don't bootstrap into `docs/superpowers/` or any other existing
  doc subdirectory.** The folder names are conventional —
  `docs/roadmap/`, `docs/architecture/`, `docs/tickets/`,
  `docs/uncategorized/` — and not configurable, except that
  `$JIRA_DOCS_DIR` moves the jira root out of the repo.
- **Don't run `git add` or commit the new files.** Leave staging to
  the operator.
