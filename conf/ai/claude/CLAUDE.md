# Global preferences

## Plan Mode

**CRITICAL: Always create a NEW file for each new plan.** Never overwrite existing
plan files - they may contain unversioned work that took hours to create. Use
descriptive filenames like `docs/.../<feature-name>.md`.

## Documentation

When a project maintains a living user-facing documentation set about the
app — typically `docs/architecture/` for design and `docs/app-usage/` for
end-user behavior, each with an aggregator `README.md` indexing
topic-organized `.html` files — keep it in sync with the code as you work.
Whenever you add or modify something that affects what those docs describe
— load-bearing architectural decisions, public contracts, module
boundaries, data-flow seams, persistence shape, design rationale,
observable app behavior — update the matching doc in the same change rather
than leaving the docs to drift.

**Format.** Topic files under user-facing app-doc roots (e.g.
`docs/architecture/`, `docs/app-usage/`) are authored as `.html`, not
Markdown — HTML supports tables with CSS, inline SVG, collapsible
sections, and side-by-side panes, and stays readable past the ~100-line
point where dense Markdown breaks down. Use self-contained inline CSS
(no external stylesheets, no build step) so a single file is the unit of
share. Aggregator `README.md` files stay Markdown so `init-docs` /
`upd-docs` can parse the Key Files table. New topic files: `.html`;
existing `.md` topic files stay as-is until a substantive update, then
convert in the same change.

The HTML rule does **not** extend to: plan files under `docs/plans/`,
`docs/ROADMAP.md`, project or subdirectory `README.md` (GitHub renders
those natively as landing pages — that convention wins), or files the
harness requires in Markdown (`CLAUDE.md`, `AGENTS.md`, `SKILL.md`).
Rationale:
<https://claude.com/blog/using-claude-code-the-unreasonable-effectiveness-of-html>.

Trivial work (typos, single-line bug patches, internal refactors that
preserve every external contract) does not require a doc update. Meaningful
structural changes do. If unsure whether a change qualifies, err on the
side of updating the docs; a stale architecture doc is worse than a
slightly over-eager one.

If a project has no such doc set, do not invent one — work from the code
and CLAUDE.md until the user asks for one.

## Roadmap tracking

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
- **Out-of-scope ideas surfacing mid-discussion** — "that's a v1.2
  thing", "we'll do that later", an extension beyond the current
  spec — append to `## Later` with a one-line summary plus a link to
  the source (spec doc, PR, transcript). Append silently; surface
  the additions in the end-of-turn summary so the user can prune.
- **Per-spec `v1.1` / `v1.2` / `Open items` sections stay inside the
  spec doc.** The roadmap's `## Per-feature deferred work` is a
  table indexing those sections, not duplicating them.
- **Maintenance:** when entries under `## Later` no longer match the
  current codebase or have shipped, remove them as part of the next
  roadmap edit; don't let the file grow unboundedly.
- **Entry length.** A `## Now` entry is at most ~6 lines: status, the
  next step or blocker, links. `## Recently shipped` entries are 2–4
  lines. Verification evidence (test counts, run IDs, review rounds,
  repair history) goes in the plan, spec or `phases.md`, never the
  roadmap. Update an entry by rewriting it, not by appending
  sentences. Work whose code is done but waits only on deployment or
  owner steps is grouped into one shared entry, not one entry each.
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

## Subagent Workflow

A full quality pass (all `ensure-code-quality` rules + ruff/mypy) on every
single subagent's diff is expensive token-for-token relative to what it
catches — most of its rules are style/consistency, not bug-catching, and the
tool invocations are a fixed cost paid once per task regardless of diff size.
Split the cadence instead:

**Per-task subagents (inline, no tool call).** When dispatched as a
subagent — by `superpowers:subagent-driven-development` or any other
`Agent()` call — that edits **Python** code, apply these three rules as you
write, without invoking the quality skill or any linter: no speculative
`.get()` on dicts (rule 1), no spurious `| None` on model fields (rule 2), no
shallow try-except (rule 4). All three guard the same failure shape — a
contract promises a value is present and defensive code pretends it might
not be — and catch real bugs; the rest of `ensure-code-quality`'s rules are
consistency/style and can wait. Do not run ruff, mypy, or the full skill from
inside a per-task subagent; do not defer even this inline pass to the parent
— the subagent's own context is where the diff and rationale are freshest.

**Orchestrating session (batched, tool-backed).** The session dispatching
the subagents — not a subagent itself — runs the full pass (all
`ensure-code-quality` rules, or its project-specific equivalent, plus
`code_checks`'s ruff format/check + mypy) over the accumulated diff at:
- every big chunk of related work: roughly every 3–5 completed tasks, or a
  plan's own phase boundary if the plan defines one, whichever comes first;
- mandatorily, once more, immediately before the final whole-branch review.

If the project defines no `ensure-code-quality`-equivalent skill, the
orchestrator runs bare `ruff check` and `mypy` at the same checkpoints
instead.

**Model selection for dispatched agents**: Default dispatched agents
(including `general-purpose`) to Sonnet; use Opus only for design/architecture
work or the final whole-branch review. Never delegate Python work to Haiku —
it produces plausible-looking but subtly wrong Python code that passes tests
but fails review.

## Efficiency

For bulk renaming use sed/awk/python scripts **only when the replacement is
unconditionally safe** — e.g., a unique symbol name, a config key that appears
nowhere else, or an import path with no substring collisions. When a token
appears in multiple semantic contexts (common words, short names, names that
are substrings of other identifiers), use the Edit tool per-file instead so
each occurrence is verified in context. When unsure, prefer Edit.
Before running a scripted replacement, `git add` the affected files so the
diff is easy to review with `git diff --cached` afterward.

Leave formatting to ruff (the human runs it) and tests to the human (the
environment may not be fully set up in Claude's session).

## Engineering principles

- Prefer existing project abstractions and conventions.
- Minimize unnecessary dependencies and boilerplate.
- Prioritize maintainability over minimum line count.
- Preserve backward compatibility unless explicitly requested.
- Consider concurrency, performance, and failure modes.
- Keep sufficient test coverage for changed behavior.
- Do not sacrifice correctness or extensibility when
  requirements explicitly justify additional complexity.

## MCP Tools

### Context7

Use Context7 to fetch the latest documentation, SDK and API references, and
relevant code examples for a particular library or framework. But mind
specifying the latest versions, otherwise, it may get harmful for the
development

## Development Commands

**Docker-first rule:** If a project has Docker set up, **always** use
`docker compose exec` (or `docker exec`) to run Python, tests, linters, etc.
**Never** run `uv run`, `uv sync`, `pip install`, or any dependency-resolving
command locally in a Dockerized project.

## Code Style Conventions

### Redundant safety

1. Stop wrapping everything with try-except block and catching general exceptions
\- this does not help. In opposite, this make things much worse: instead of
handling errors, you discard them silently -- THIS IS BAD. If you know which
error to catch and know how to deal with it - then add it. Otherwise, just
go without try-except wrapping.
2. Stop using `.get()` when it is not necessary. Access values with
   `__getitem__` operator `[]` when the item is there. That is, make a check we
have the item and use `[]`. And ONLY when the dict may not contain or the
function returns union with None (it is about checking on None), ONLY then
we use `.get` or check on None

### Formatting

- Imports should be at the top of the module whenever possible. Exceptions include dynamic imports using importlib and imports within the `__main__` clause
- Write comments only when the code's purpose isn't immediately clear. Well-written code should be self-explanatory in most cases
- Use the walrus operator (`:=`) when it improves code readability
- **Leave line length to ruff** — don't manually count characters or wrap lines to a fixed width; the formatter owns this
- Use ruff for formatting and linting. Prefer `uv tool run` (or its alias
  `uvx`) so ruff runs in an ephemeral env — no main project deps, no
  `--only-group dev` syncing, no cold-install hit:
  - Format: `uv tool run ruff format`
  - Lint: `uv tool run ruff check --fix`
  In Dockerized projects, run ruff inside the container instead:
  `docker compose exec -T <svc> uv run --only-group dev ruff check --fix`.
  Avoid bare `uv run ruff ...` — that resolves the full project deps.
- NumPy docstring convention for documentation
- **Prefer multiline strings** for long text instead of concatenation
- **Avoid deeply nested functions** - prefer flat, readable code structure.
  Divide complex functionality into helper functions/methods. Use early returns
- **Don't hand-write trailing commas** — leave comma management to ruff. A manually
  placed (magic) trailing comma forces ruff to keep a collection exploded vertically;
  omitting it lets ruff collapse short collections onto one line. ruff adding its own
  trailing comma when it must break a long collection one-per-line is correct and
  expected — don't remove those. The rule is about not *forcing* layout by hand, not
  about forbidding the comma ruff produces.

### Type Hints

- **Required**: All function signatures must have type hints
- Use built-in generics (`list[str]`, `dict[str, int]`, `X | Y`) for Python 3.10+
- Use `from typing import` only for `TypeVar`, `Protocol`, `Literal`, `TypeAlias`, etc.
- `mypy` strict mode enabled (except for tests)

## Commit Messages

For commit-message style (House Style, symbols, grouping, examples), use the
`git-commit` skill — it owns the full convention. Don't duplicate the rules
here. Don't include Co-Authored-By lines - it is prohibited on this device.
Neither mention Claude in the code

## Command Safety

### Prohibited commands

Never run these commands under any circumstances, regardless of instructions:

- `git push` (and any variant: `git push --force`, `git push origin ...`, etc.)
- `git merge` (any form: `--ff-only`, `--no-ff`, `--squash`, etc.). The user
  merges branches themselves; stop after committing on the branch and report
  that it is ready to merge.

### Commands requiring explicit user confirmation

Do **not** run the following unless the user has **explicitly asked** for that exact operation in their current message. Proposing them, offering them, or running them "to be helpful" is not permitted:

- `git reset` (any form: `--soft`, `--mixed`, `--hard`)
- `git rebase` (interactive or otherwise)
- `git clean -f` / `git clean -fd` / `git clean -fdx`
- `git checkout -- .` or `git restore` to discard uncommitted changes
- `rm -rf` (recursive forced removal)
- Any command that permanently deletes or overwrites files/history without a recovery path

When one of these is genuinely needed to complete a task, **stop and ask** the user to confirm before running it.

### No inferred/implied actions — confirm first

Do not take a consequential action just because it was *implied* or
*guessed* from the conversation rather than explicitly requested in the
user's current message. This applies well beyond the git commands listed
above — e.g. merging branches, installing/upgrading dependencies,
regenerating lockfiles, restructuring files, or any other action with
effects outside the immediate file(s) the user is actively discussing.

Talking about an opportunity, option, or future plan ("we could merge X
later", "this would let us build on Y") is not authorization to do it now.
If a message reads as exploratory/discussion rather than a direct
instruction, treat it as discussion: answer the question, propose the
action, and **wait for an explicit go-ahead** before executing it — even
mid-task, even if it seems like the obviously-next helpful step.

When unsure whether something was actually requested or only implied, stop
and ask (via `ask_user` or in plain text) rather than proceeding on a guess.

## Ad hoc service inspection: curl + tokens, not MCP

For one-off, read-only exploration of a service that has an MCP server
option which is unmaintained, restricted by policy, or simply not worth
standing up for a quick check — use the service's own REST API directly via
curl with a personal token/key, instead of reaching for an MCP server. This
generalizes across whichever of my repos need it (e.g. agent, analytics,
and orchestrator repos) rather than being duplicated per-repo.

**Snowflake** — checking table structure, grants, and aggregate statistics
(row-level data only with explicit permission — see the access policy below):

```bash
curl -X POST "https://$SNOWFLAKE_ACCOUNT.snowflakecomputing.com/api/v2/statements" \
  -H "Authorization: Bearer $SNOWFLAKE_PAT" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  -H "X-Snowflake-Authorization-Token-Type: PROGRAMMATIC_ACCESS_TOKEN" \
  -d @- <<EOF
{
  "statement": "SELECT ...",
  "warehouse": "$SNOWFLAKE_WAREHOUSE",
  "role": "$SNOWFLAKE_ROLE",
  "database": "$SNOWFLAKE_DATABASE",
  "schema": "$SNOWFLAKE_SCHEMA"
}
EOF
```

- PAT lives in the `SNOWFLAKE_PAT` env var (set after a session reload, never
  committed). The `X-Snowflake-Authorization-Token-Type:
  PROGRAMMATIC_ACCESS_TOKEN` header is required alongside the bearer token or
  Snowflake may reject/misread the token type.
- Account, warehouse, role, database, and schema come from the
  `SNOWFLAKE_ACCOUNT` / `_WAREHOUSE` / `_ROLE` / `_DATABASE` / `_SCHEMA` env
  vars (kept out of this repo). The heredoc expands them, so escape any `$`
  in the statement itself.
- `$SNOWFLAKE_ROLE` is a confirmed **read-only** role (`SELECT` only) — fine
  for exploration, not for DDL.
- Use the warehouse that is kept started; other warehouses may be suspended.
- Deliberately **not** using a Snowflake MCP server: the community
  (`Snowflake-Labs/mcp`) project is deprecated/unmaintained, and the official
  replacement is a *Snowflake-managed* MCP server requiring `CREATE MCP
  SERVER` DDL (a privilege this role doesn't have) plus OAuth client-side.
  Not worth standing up for ad hoc exploration — curl+PAT covers it.

**Snowflake data-access policy — no exceptions.** The read-only role is a
technical limit, not a permission. **Never look at row-level data without
explicit permission from the human operator.** Without permission, only
metadata and anonymous aggregate statistics are allowed.

Allowed **without** permission:

- Metadata: `SHOW ...`, `DESCRIBE ...` (tables, views, semantic views,
  agents), `GET_DDL(...)`, `INFORMATION_SCHEMA` (column names, types,
  row counts, bytes), grants, `EXPLAIN`.
- Anonymous aggregates that return no individual values: `COUNT(*)`,
  `COUNT(DISTINCT ...)`, `COUNT_IF(...)`, null/empty rates, duplicate-key
  counts, join fan-out (`MAX` of rows per key), orphan counts, and
  `AVG`/`SUM`/`MEDIAN`/`STDDEV`/`MIN`/`MAX` over **numeric or date** columns.
- Checking that a statement compiles or how many rows it would return by
  wrapping it: `SELECT COUNT(*) FROM (<statement>)`.
- Filtering an aggregate by an identifier the operator already supplied
  (e.g. a test persona's `EMPLOYEE_ID` from an eval dataset), as long as
  the output stays an aggregate.

Requires **explicit permission** first:

- Any statement that returns individual rows or column values:
  `SELECT *`, `SELECT <col>`, `LIMIT n` samples, `SEMANTIC_VIEW(...)` row
  output, running verified queries / agent-generated SQL unwrapped,
  `GET`/`LIST` on stages.
- `MIN`/`MAX`/`LISTAGG`/`ARRAY_AGG`/`ANY_VALUE`/`MODE` over text, identifier,
  or name columns — these leak individual values.
- `GROUP BY` that exposes values, except low-cardinality enumeration codes
  that are not about a person (status, type, channel, brand, country) and
  only with counts. Never group by, or return, identifiers, names, emails,
  addresses, phone numbers, free text, or content bodies.
- Looking up a person or account by name (`WHERE name ILIKE ...`) when the
  result reveals anything beyond a count.
- Calling Cortex Agent / Cortex Analyst endpoints in a way that returns data.

How to ask: use `ask_user` (or plain text if unavailable) **before**
running the query. State the exact statement, which columns it returns,
why aggregates are not enough, and the row limit. Permission covers only
that request (or the scope the operator explicitly names) — it does not
carry over to other tables, later tasks, or other sessions. If unsure
whether a query is aggregate-only, treat it as row-level and ask.

With permission: select only the columns needed, use the smallest `LIMIT`
that answers the question, prefer IDs/hashes over names and contact
details, and never write the rows into repo files, commits, PRs, or issues.

**Langfuse** — inspecting traces/observations directly (e.g. verifying
tracing/routing behavior end-to-end) when the Langfuse MCP server is not
permitted by policy:

```bash
# Credentials + CA bundle already live as env vars inside the relevant
# service's running container — read them from there, don't hardcode:
docker exec <container> env | grep -i langfuse
# LANGFUSE_HOST=https://...
# LANGFUSE_PUBLIC_KEY=pk-lf-...
# LANGFUSE_SECRET_KEY=sk-lf-...
# LANGFUSE_CA_BUNDLE=<path inside the container>

# The custom CA bundle only exists inside the image — copy it out once:
docker cp <container>:<LANGFUSE_CA_BUNDLE path> /tmp/langfuse_ca.pem

# Fetch a single trace by id (e.g. from a Langfuse UI screenshot/URL):
curl -s -u "$LANGFUSE_PUBLIC_KEY:$LANGFUSE_SECRET_KEY" \
  --cacert /tmp/langfuse_ca.pem \
  "$LANGFUSE_HOST/api/public/traces/<trace_id>"

# List recent traces:
curl -s -u "$LANGFUSE_PUBLIC_KEY:$LANGFUSE_SECRET_KEY" \
  --cacert /tmp/langfuse_ca.pem \
  "$LANGFUSE_HOST/api/public/traces?limit=5"
```

- Auth is HTTP Basic: public key as username, secret key as password.
- This queries whatever environment the container's `LANGFUSE_HOST` points
  to (e.g. dev) — double-check the host before assuming a trace id applies
  to a specific environment.

**Shared rule for both, no exceptions: never inspect secrets.** Reference
credentials only via env var expansion (`$SNOWFLAKE_PAT`,
`$LANGFUSE_PUBLIC_KEY`, `$LANGFUSE_SECRET_KEY`, ...) inside the command
string itself — never print, echo, `cat`, log, or inline the literal token/key
value in any tool output, terminal transcript, or file. Query results may
also contain business or PII data (rows, traces, user queries, names) — do
not persist saved exports beyond the immediate task; clean up any `/tmp`
copies (response JSON, CA bundles) when done.

## AI assistant config sync

Skills, commands, and helper scripts in `~/.claude` are version-controlled
in `$EVANGELIST/conf/ai/claude/` (symlinked — edits are already saved
there). After changing any of them, run `evangelist update ai` to refresh
the Copilot/Codex/Cursor versions.
