---
name: jira-bootstrap
argument-hint: "<PROJECT-NNN e.g. PROJ-123> [--delegate] [--light]"
description: >
  Use when starting work on a Jira story — loads the ticket's context
  (summary, description, acceptance criteria, comments, attachments)
  into the conversation and downloads attachments by default.
  --delegate also writes a self-contained context doc for agent handoff.
  Trigger phrases: "bootstrap PROJ-123", "load jira ticket PROJ-123",
  "start work on PROJ-123", "jira-bootstrap PROJ-123".
---

# Jira Bootstrap

Load a Jira story into the conversation so the agent has full context
before starting investigation, implementation, or planning.

Attachments are downloaded by default — pass `--light` to skip.

## Usage

```
/jira-bootstrap <ticket-id>             # fetch + download attachments
/jira-bootstrap <ticket-id> --delegate  # also write a context handoff doc
/jira-bootstrap <ticket-id> --light     # throw-away: fetch only, no downloads, no ticket folder
```

`--delegate` and `--light` are mutually exclusive — if both are passed, ignore
`--light` and proceed as if only `--delegate` was given (downloading is required
for the handoff doc to have local file links).

## Tool Detection

Before fetching, detect which Jira integration is available and use the best one:

1. **Rovo MCP** — if `mcp__claude_ai_Atlassian_Rovo__` tools are present in the
   session, use them. They provide the richest integration (no env var setup,
   native auth). Use Rovo tools to fetch the issue and its attachments.

2. **jira-cli** — if Rovo is unavailable, check:
   ```bash
   which jira
   ```
   If found, use `jira issue view <ticket-id>` to fetch the story.

3. **jira_issue.py** (fallback) — if neither of the above is available, use the
   bundled script as described in the procedure below.

Whichever tool fetches the ticket, in a Jira-schema project its files go
to the ticket folder (next section). With Rovo or `jira-cli`, write the
fetched issue to `ticket.md` yourself in the same shape as the script's
output. Use `jira_issue.py download` / `links` for attachments and linked
pages when `JIRA_URL`/`JIRA_EMAIL`/`JIRA_AUTH_TOKEN` are set; otherwise
fetch what the tool offers and list the rest under the README's `## Files`.

## Ticket folder (Jira-schema projects)

In a Jira-schema project, resolved as "Doc schemas" in the global
instructions says (a `Doc schema:` line in the project's instruction file,
else inferred from `docs/tickets/`), do this first, unless `--light` was
passed: `--light` is throw-away work, so it loads the ticket into the
conversation and writes nothing (no folder, no `ticket.md`, no index
row, no branch). The layout and rules are in "Jira doc schema" in the
global instructions.

`<root>` is `$JIRA_DOCS_DIR`, or the repo's `docs/` when unset. The ticket
folder is `"$root/tickets/<ticket-id>"`; quote it in every command, since a
synced root (OneDrive) often contains spaces.

**Before the first write under a repo's `docs/`** (no `$JIRA_DOCS_DIR`),
make sure business data can't be committed:

```bash
git ls-files docs/tickets docs/uncategorized   # must print nothing
git check-ignore -q docs/tickets docs/uncategorized || echo "not ignored"
```

If files are already tracked, stop and ask the user. If the folders are
not ignored, append `docs/tickets/` and `docs/uncategorized/` to
`.gitignore` and tell the user.

- **Exists** (a resumed ticket): read its `README.md` before anything else
  and treat `## State` as the working frame; refresh `ticket.md` below.
- **Missing:** create it with `notes/` and `data/`, add a row to
  `<root>/tickets/README.md`
  (`| Key | Type | Title | Repos | Status | Updated |`), and seed
  `README.md` after fetching (step 1), from:

```markdown
# <ticket-id> — <summary>

[Jira](<JIRA_URL>/browse/<ticket-id>) · Type: <issue type> · Status: <status>

## State

Not started. Next: <first step from the ticket>.

## Branches

| Repo | Branch | Base | PR | Status |
|---|---|---|---|---|

## Progress

- <YYYY-MM-DD> — Bootstrapped from Jira.

## Related

## Files

- `ticket.md` — Jira snapshot (<YYYY-MM-DD>).
```

If the ticket was started without a key under
`<root>/uncategorized/<repo>/<branch>/`, move that folder here instead of
seeding, then add `ticket.md` and point the old index row at the key.

## Procedure (jira_issue.py fallback)

### Step 1: Fetch the story

Run:
```bash
python3 ~/.claude/scripts/jira_issue.py <ticket-id>
```

**If the script errors on missing env vars** (`JIRA_URL`, `JIRA_EMAIL`, `JIRA_AUTH_TOKEN`):
- For `JIRA_URL` or `JIRA_EMAIL`: ask the user for the values, then invoke `update-config`
  to write them into `conf/ai/claude/settings.json` under `env`.
- For `JIRA_AUTH_TOKEN`: do NOT prompt for the value — guide the user:
  1. Log into Jira in the browser; confirm the avatar email matches `id.atlassian.com`
  2. Go to `https://id.atlassian.com/manage-profile/security/api-tokens`
  3. Click **"Create API token"** (plain — NOT "with scopes"), copy immediately
  4. Add to `~/.claude/settings.local.json`: `{ "env": { "JIRA_AUTH_TOKEN": "<token>" } }`
  5. Start a new Claude Code session so the var is loaded, then retry.

Read the full Markdown output. This gives you: summary, status, type,
priority, assignee, reporter, description (ADF converted to Markdown),
attachment list, and all comments with author and date.

### Step 2: Download attachments and linked pages (skip if --light)

In a Jira-schema project:

```bash
ticket="$root/tickets/<ticket-id>"
python3 ~/.claude/scripts/jira_issue.py <ticket-id> download --dir "$ticket/data/attachments"
python3 ~/.claude/scripts/jira_issue.py <ticket-id> links --dir "$ticket/data/linked"
```

`links` collects every URL in the description, comments and the issue's
remote links, saves Confluence pages from the Jira site as Markdown, and
writes `data/linked/index.md` listing each URL as fetched or not, with
the reason (other hosts need their own access: open the important ones
with whatever tool this session has, e.g. a web fetch for public pages,
and save them next to the index). Step 3 carries both outcomes into
`ticket.md`; the README's `## Files` just points at `ticket.md` for them.

Read relevant ones (specs, screenshots, logs, linked pages) and include
their content in your working context. Outside a Jira-schema project, omit `--dir` (files
land in `/tmp/jira/<ticket-id>/`).

### Step 3: Write the ticket snapshot (Jira-schema project without --light; else only with --delegate)

Run the fetch again from the ticket folder, so the file links in it are
relative and survive a synced folder on another machine. The subshell
keeps your working directory in the repo, and the temp file keeps the
previous snapshot if the fetch fails:

```bash
( cd "$ticket" && python3 ~/.claude/scripts/jira_issue.py <ticket-id> \
    --attachment-dir data/attachments --links-dir data/linked > ticket.md.tmp \
  && mv ticket.md.tmp ticket.md ) || rm -f "$ticket/ticket.md.tmp"
```

`ticket.md`'s `## Local Files` lists every attachment, flagging the ones
not downloaded, and `## Linked pages` lists every URL with its outcome
(saved page, or why it wasn't fetched). When you later fetch a flagged
item by other means, save it next to the others and note it in the
README's `## Files`; `ticket.md` is refreshed, never hand-edited.

Outside a Jira-schema project, write the output (with
`--attachment-dir /tmp/jira/<ticket-id>` only) to
`docs/context/<ticket-id>.md`. This file is
self-contained: description, comments, and a `## Local Files` section with
image embeds (`![name](path)`) and file links (`[name](path)`) pointing to
the downloaded attachments. A delegated agent can read this file and work
entirely from it without Jira access.

### Step 4: Surface context to the conversation

Summarize the ticket in 3–5 sentences: what needs to be done, acceptance
criteria extracted from the description or comments, any blockers or open
questions visible in the thread. Make this the working frame for the session.

With `--light`, stop here: no branch, no files. Throw-away work happens
on whatever is checked out.

### Step 5: Create a working branch

Skip this step entirely if the working directory is not a git repo:

```bash
git rev-parse --is-inside-work-tree 2>/dev/null
```

Otherwise, before writing any code:

1. **Check for uncommitted changes.** Run `git status`. If the tree is
   dirty with work unrelated to this ticket, stop and ask the user how to
   proceed (stash, commit, or abandon) rather than switching branches out
   from under it.

2. **Check whether a branch for this ticket already exists** (resuming
   prior work):
   ```bash
   git branch -a | grep -i <ticket-id>
   ```
   If found, check it out and skip to step 7 below instead of creating a
   new one.

3. **Determine the base branch.** Usually `main`/`master`, sometimes a
   `develop` branch. If it's not obvious from the repo or the ticket,
   check the remote's default:
   ```bash
   git remote show origin | sed -n '/HEAD branch/s/.*: //p'
   ```
   If still ambiguous, ask the user rather than guessing — branching from
   the wrong base is expensive to undo later.

4. **Make sure the base branch is up to date** before branching from it:
   ```bash
   git fetch origin <base-branch>
   git checkout <base-branch>
   git pull --ff-only
   ```
   If `--ff-only` fails (local base has diverged), stop and ask the user
   how to reconcile — don't force or rebase on their behalf.

5. **Determine the branch naming convention.** Look for one already in
   use before inventing something new:
   ```bash
   git branch -a --sort=-committerdate | head -20
   ```
   Also check `CONTRIBUTING.md` or the project's `CLAUDE.md` for an
   explicit convention. If a pattern is visible (e.g.
   `feature/<ticket-id>-<slug>`, `<username>/<ticket-id>-<slug>`,
   `<ticket-id>/<slug>`), match it exactly, including case and separators.

   If no convention is discernible, default to:
   ```
   <ticket-id>-<kebab-case-slug-of-summary>
   ```
   e.g. `PROJ-123-fix-login-timeout`. Keep the ticket ID casing as Jira
   reports it; derive the slug from the ticket summary, truncated to a
   few words.

6. **Create the branch from the up-to-date base:**
   ```bash
   git checkout -b <branch-name> <base-branch>
   ```
   If the user wants workspace isolation (or the project conventionally
   uses worktrees), use the `using-git-worktrees` skill instead of a bare
   `checkout -b` — it handles worktree placement and setup.

7. **Record the branch** (Jira-schema projects): add or update its row
   in the ticket README's `## Branches` — repo name, branch, base, PR
   (empty until opened), status — and the repo in the index row's `Repos`
   (each repo once). Every branch gets its own row, including a second
   branch in the same repo; when work moves to another repo, run this
   step there too.

8. **Confirm before proceeding**: report the branch name and its base to
   the user, e.g. "Created `PROJ-123-fix-login-timeout` from `main`
   (up to date)." so a wrong base is caught immediately rather than
   discovered at merge time.

### Step 6: Proceed

With context loaded, attachments downloaded, and a branch checked out,
proceed with the work the ticket describes. If
`--delegate` was passed, hand off the snapshot from step 3 (and the
branch name) to the target agent.
