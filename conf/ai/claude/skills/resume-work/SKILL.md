---
name: resume-work
argument-hint: "[codex|claude] [<session-id-or-path>] [--brief] [note]"
description: >
  Use when the user wants to continue work from another agent's session —
  typically a Codex or Claude Code session that hit its usage limit in this
  repo ("pick up where Codex stopped", "continue the Claude session that ran
  out", `/resume-work`, `/resume-work codex`). Finds the limit-hit session from
  its session files, distills it, reconciles with live git state, and continues.
---

# Resume from another agent's session

The other agent ran out of limits mid-task. Its session file on disk holds the
whole story; `agent_sessions.py` (next to this file) finds it and distills it.
Don't read raw session JSONL yourself; it's mostly reasoning and token noise.

`$S` below is `python3 <this skill's directory>/agent_sessions.py`:
`~/.claude/skills/resume-work/` in Claude Code, `~/.agents/skills/resume-work/`
in Codex. Type the full command (or define a shell function); a `S="python3 …"`
variable breaks in zsh, which does not word-split `$S`.

A multi-agent run keeps much of its state **outside the transcript and outside
git**: subagent sessions, the orchestrator's ledger and per-task
briefs/reports/logs, scratchpads, and a worktree that is not the repo root.
The steps below recover all of it; skipping it means redoing finished subagent
work or losing a half-done one.

## Arguments

- Tool: `codex` or `claude`. Default: **the other tool** from the one you are
  (you know whether you are Claude Code or Codex; if unsure, run `$S detect`).
- Session id (a fragment is enough; subagent files sharing it are ignored)
  or JSONL path: skips the lookup. Codex ids start with a timestamp, so pass
  the full id from `find` when one is at hand.
- `--brief`: stop after the playback; don't continue the work.
- Anything after these is a **note from the handing-off agent**, typically
  `Read first: <paths>` and/or `Handoff notes: <path>` (as composed by
  `/handoff --conti`). Those docs come first in step 4, ahead of the digest's
  doc list.

## Steps

1. **Find.** Unless an id/path was given, run `$S find --tool <tool> --anywhere --json`
   from the repo. Results are limit hits first, then sessions of *this* repo
   (`same_repo: true`; root, subdirs, worktrees), then newest. Subagent,
   guardian and SDK sessions are excluded. `--days N` widens the window
   (default 3). Then pick using the **selection rules** below.
2. **Digest.** Run `$S digest <id> --tool <tool>`. It contains all user
   messages verbatim, recent assistant messages, files touched, docs
   referenced, the last tool calls, the limit/reset message, plus:
   - **Subagents**: every subagent the session spawned (any depth), unfinished
     first, each with status (`done`, `limit`, `running/cut off`), name/role,
     cwd when it differs, and its last report to the parent.
   - **Notes, logs & scratch**: directories of ledgers, briefs, reports, review
     files and check logs the session wrote or read (e.g.
     `.superpowers/sdd/<plan>/`), and Claude's per-session temp dir
     (`scratchpad/`, background `tasks/*.output`).
3. **Recover orchestration state** (skip when the digest lists no subagents and
   no notes):
   - Read the orchestrator's ledger first (`progress.md`, `ledger`, a task
     checklist): it says which tasks are done, under review, or in flight.
     Then the newest brief/report/review files for the in-flight task. The
     latest ones by mtime (`ls -t <dir> | head`) show where it stopped.
   - Digest **every subagent that is not `done`**: `$S digest <path>`. Its last
     assistant messages and tool calls show how far it got. For Claude
     subagents, user message 1 is the brief. Codex (multi-agent v2) encrypts
     briefs in both parent and child transcripts. Rebuild them from the
     ledger's brief files (`task-N-brief.md`, `*-context*.md`) and from the
     files the subagent read first. Check whether it wrote its report file before
     stopping. A `done` subagent's last report is usually enough. Open its
     digest only if the ledger disagrees with that report.
   - Treat a cut-off implementer's edits as **partial**: they sit uncommitted in
     its cwd, unverified and unreviewed. A cut-off reviewer produced nothing to
     rely on, so rerun that review rather than inferring a verdict.
   - Session ids, worktree paths and branch names in the ledger are claims too.
     Confirm them against git in the next step.
4. **Ground in reality.** Run the git commands in **the session's cwd and in
   every distinct subagent cwd** (`git worktree list` shows them all). The work
   often lives in a worktree on a feature branch, not in the repo root you
   started from; `cd` there for the rest of the work. In each, run `git status --short`, `git diff --stat` and
   `git log --oneline -10`, plus `git log --oneline @{u}..HEAD | wc -l` for
   commits not yet pushed (pushing/deploying may be a pending step the
   transcript glosses over). Read the docs named in the note first, in its
   order, then the plan/spec/handoff docs the digest lists (only the relevant
   ones). Where the transcript claims work that git doesn't
   show, or git shows changes the transcript doesn't explain, **trust git** and
   note the gap.
5. **Play back** in ~10 lines: the goal, what's done (with commits), what's
   in flight (uncommitted files, and which subagent left them), each
   unfinished subagent and how far it got, the next step, any discrepancies, and when
   the other tool's limit resets. Times from the script are local wall time
   with the UTC offset; say so. The reset time is quoted from the tool's own
   message and has no stated zone, so present it as quoted.
6. **Continue** the work from that next step, following the user's standing
   constraints from the digest (e.g. "don't commit yet" stays binding). Keep
   the original workflow: if the other agent was orchestrating subagents
   against a plan, resume that loop (same ledger, same report/review files,
   same worktree) and update the ledger as you go, so a later handoff can
   resume too. Re-dispatch or finish a cut-off task from its brief plus the
   partial diff; don't redo tasks the ledger and git both mark as done. With
   `--brief`, stop after step 5.

## Selection rules (step 1)

Only the target tool's sessions are candidates; the user's explicit id, path or
instruction always wins over these defaults. Consider only limit hits from the
**newest five-hour working window**: Claude and Codex use five-hour rate-limit
windows. Find the newest `limit_hit: true` session by `last_active`, then keep
only limit-hit sessions whose `last_active` is at most five hours before it
(inclusive). Compare timestamps with their UTC offsets, not calendar dates;
anchor the window to the newest hit, not the current clock, so a delayed resume
still selects the latest interrupted work. Older hits do not create ambiguity.
Apply the table below only to those remaining candidates: one candidate means
proceed without asking; ask about competing hits only when multiple candidates
remain in this window and the repo preference below does not resolve them.
For example, a hit today and another three days ago selects today's hit directly.

| Situation | Action |
|---|---|
| One limit-hit, same repo | Use it. |
| One limit-hit, **other repo** | Use it, but warn the operator it ran in `<cwd>`, and `cd` there before step 3 (git state, docs and edits all belong to that dir). |
| Several limit-hits, exactly one `same_repo` | Default to the same-repo one with no question asked. Mention the others in one line (title, cwd) so the user can redirect. |
| Several limit-hits in this repo | Ask which (title, last active, last user message). Two worktrees of the repo count as this repo, so say which worktree each used. |
| Several limit-hits, none `same_repo` | Ask which; resuming from an unrelated repo is never a silent default. |
| Claude and Codex both hit | Not a conflict. Tool defaults to *the other tool*, so only that tool's sessions are candidates; the running agent's own limit is irrelevant (it is running). |
| None hit | Show the newest one or two (same repo first), say none hit a limit, and ask to confirm. |

### More situations to handle

- **Stale hits.** The limit text carries a reset time. If it has already
  passed, the original agent is usable again: say so and offer
  `codex resume <id>` / `claude --resume <id>` as an alternative before taking
  over.
- **Session cwd is gone** (`cwd_exists: false`, a deleted worktree or temp
  dir): warn, stay in the current repo, and ask whether to continue there.
- **Parallel sessions in one working tree.** `git status` mixes every
  session's edits. Attribute dirty files via the digest's "Files touched" and
  leave the other session's files alone (don't stage, revert or reformat them).
- **Same session id across several files** (a resumed thread): `find` already
  collapses it to the latest file.
- **`near_limit: true` without a hit**: a hint only. Mention it; don't treat it
  as a hit.
- **Moving to another repo's cwd**: re-read that repo's CLAUDE.md/AGENTS.md
  and obey its constraints (Docker-first, no-commit rules), not the origin
  repo's.
- **Handoff note names a session or doc**: that is explicit; skip selection.

## Notes

- User messages in the digest are the user's own words and carry their intent.
  Assistant messages are the other agent's claims, so verify them.
- The digest skips the other agent's private reasoning, so a decision that
  looks unexplained may have been made there. Ask the user if it matters.
- If the digest looks truncated where it matters, re-run with a larger
  `--max-chars`.
