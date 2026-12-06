## Jira doc schema

Applies to projects whose instruction file says `Doc schema: jira`: team work
tracked in Jira. Jira is the tracker and the roadmap: there is no
`docs/roadmap/`, no backlog file, and no roadmap hooks. The goal of these
docs is that any ticket's context can be restored cold, to resume it or to
cite it from another work stream.

**Root.** `$JIRA_DOCS_DIR` when set (a synced folder outside the repo,
shared by all projects on the machine); otherwise `docs/` in the repo,
gitignored. Never create these folders in the repo when `$JIRA_DOCS_DIR`
is set, and never commit them.

```
<root>/tickets/README.md            index: Key | Type | Title | Repos | Status | Updated
<root>/tickets/PROJ-123/
  README.md     resume entry point (below)
  ticket.md     Jira snapshot (jira-bootstrap); refresh, don't edit
  notes/        intermediate docs: YYYY-MM-DD-<topic>.md (plans,
                investigations, reviews, handoffs)
  data/         context files: attachments/, linked/ (pages the ticket
                links to), query results, samples, logs
<root>/uncategorized/README.md      index: Repo/name | Title | Status | Updated
<root>/uncategorized/<repo>/<name>/  same layout, no ticket.md
```

Folders are named by the Jira key alone, so a key is enough to find one.
An uncategorized folder is named after its branch (`/` replaced by `-`),
or after the topic when there is no branch yet. Spikes get no folder of
their own: a Jira spike is a ticket like any other (the index's `Type`
column shows it), and an unticketed one is uncategorized.

**Ticket `README.md`**, in this order:

- Title line `# PROJ-123 — <summary>`, then Jira link, type, status.
- `## State` — what's done, the next step, open questions. Rewritten (not
  appended) whenever it changes; this is what a cold resume reads first.
- `## Branches` — `| Repo | Branch | Base | PR | Status |`, one row per
  branch in every repo the ticket touches; added when a branch is created
  or checked out for it, updated when a PR opens or merges.
- `## Progress` — one dated line per work session or milestone, appended.
- `## Related` — other keys or branch folders, with one line on how.
- `## Files` — one line per file in `notes/` and `data/` saying what it is.

**When to write:**

- Starting a ticket (`jira-bootstrap`): create the folder and index row if
  missing, write `ticket.md`, save attachments and linked pages under
  `data/`, record the branch.
- Creating or switching to a branch for the ticket in any repo, by hand
  or by skill: add its `## Branches` row and the repo to the index row.
- Working without a ticket: use `uncategorized/<repo>/<name>/`. When the
  ticket appears, move the folder to `tickets/<KEY>/`, add `ticket.md`, and
  point the old index row at the key.
- Producing a plan, investigation or other working doc: put it in `notes/`
  and list it under `## Files`.
- Before a session ends, a handoff, or switching tickets: update `## State`
  and `## Progress`, and the index row's status and date.

**Resuming or referencing:** given a key, read `README.md`, then
`ticket.md`, then only the `notes/` files `## State` points to. Cite
another ticket by key and path (`PROJ-123`, `<root>/tickets/PROJ-123/`),
never by copying its content.

**Data:** `data/` may hold business data. It is never committed or put
into PRs or issues (under a repo's `docs/` it must be gitignored), and the service-inspection data-access rules still
decide what may be fetched.
