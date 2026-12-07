---
name: handoff
argument-hint: "[--to codex|claude] [--tmux [TARGET]] [--clip] [--save tmp|plans] [--conti [WHEN]]"
description: >
  Use when the user wants to hand the current session's work to a fresh
  agent instance — usually because this session is near its usage or context
  limit ("write a handoff", "hand this off to Codex", "continue in a new
  session", `/handoff`). Writes a self-contained handoff prompt from the live
  context and delivers it into a new tmux pane, the clipboard, or a file.
  `--conti` instead composes a `conti` shell command that later types
  `/resume-work` (with the spec/plan docs to read) into a pane.
---

# Hand off to a fresh session

You have the richest view of this work right now: your own context. Turn it
into a prompt that lets a fresh agent, with no memory of this conversation,
continue without asking the user to repeat themselves.

## Arguments (combinable)

- `--to codex|claude`: the receiving tool. Default: the same tool you are;
  with `--conti`, the other tool (Claude → Codex, Codex → Claude).
- `--tmux [TARGET]` (default delivery): open a new tmux window, start the
  receiving tool, and paste the prompt. `TARGET` (e.g. `codex-2`, `%5`) pastes
  into an existing pane instead. When this session is not inside tmux, it starts
  a detached tmux session `<tool>-<slug>` instead and shows it in a new kitty tab
  (when kitty listens on a socket, i.e. `KITTY_LISTEN_ON` is set) or else a new
  kitty window; with no kitty it reports `tmux attach -t <session>`. Only
  without the tmux binary does it fall back to the clipboard.
- `--clip`: copy the prompt to the clipboard.
- `--save tmp|plans`: save to `/tmp/<date>-<slug>-handoff.md` or to
  `docs/plans/<date>-<slug>-handoff.md` at the repo root. Existing files are
  never overwritten. When saved, a short "Read `<path>` and continue" pointer is
  pasted or copied instead of the full text.
- `--conti [WHEN]`: deliver nothing now. Instead, compose a `conti` command
  (the shell function that types a message into a tmux pane at a set time,
  e.g. after a limit reset) that sends
  `/resume-work <your tool> <your session id> Read first: <docs>` to the
  receiving tool, by default the other one (`$resume-work` for Codex). `WHEN` is `HH:MM` or a
  duration (`2h`); without it the command carries an `HH:MM` placeholder for the
  user to fill in. `--tmux TARGET` sets conti's pane (otherwise conti opens a
  pane picker). Add `--save` to also write the full handoff prompt; its path then
  goes into the message too. See "Conti mode" below.

## Steps

1. **Check state.** Run `git status --short`, `git diff --stat` and
   `git log --oneline -5`, so the prompt describes the repo as it is, not as you
   remember it.
2. **Write the prompt** to a temp file (`mktemp /tmp/handoff-XXXX.md`).
   Address the receiving agent directly. Sections:
   - **Goal & why**: what the user is trying to achieve, in their terms.
   - **Read first**: spec/plan/doc paths, in order.
   - **Decisions made**: with the reason for each and the alternatives rejected,
     so they aren't re-litigated.
   - **Done**: commits (short sha + subject) and verified results.
   - **In flight**: uncommitted files and what each change is for; exact
     `file:line` where work stopped.
   - **Next steps**: ordered and concrete.
   - **Gotchas**: traps already hit, commands that work (e.g. the Docker
     test invocation), dead ends.
   - **User constraints**: standing instructions that still bind (e.g. "don't
     commit yet", "no PRs").
   Make it self-contained, with no "as discussed above", and skip the narration
   of how you got here. Aim for under ~6k characters. Longer prompts are
   auto-saved and pasted as a pointer.
3. **Deliver.** Pick a 2–4 word kebab slug for the topic and run
   `bash <this skill's directory>/deliver.sh --file <tmp> --to <tool> --slug <slug> [flags]`
   (`~/.claude/skills/handoff/` in Claude Code, `~/.agents/skills/handoff/` in
   Codex). With no delivery flag it uses `--tmux`.
4. **Report** each `delivered:` line, verbatim in substance: where the prompt
   went, and that Enter was **not** pressed in the receiving pane. If tmux
   fell back to the clipboard, say why.

## Conti mode

With `--conti`, the receiving agent rebuilds context itself from this
session's transcript via `/resume-work`, so skip the full prompt unless
`--save` is also given (then do steps 1–2 as usual).

1. **Session id.** Claude Code: `$CLAUDE_CODE_SESSION_ID`. Codex:
   `$CODEX_THREAD_ID` if set; otherwise the codex entry with the newest
   `last_active` from
   `python3 ~/.agents/skills/resume-work/agent_sessions.py find --tool codex --json`.
2. **Docs.** List the spec, plan and design docs this session's work relies on
   (repo-relative paths, read order, usually 1–3). Leave out docs that were
   only glanced at. If there are none, pass no `--doc`.
3. **Compose.** Pass `--to` only if the user gave one (the script defaults it to
   the other tool). Run
   `bash <this skill's directory>/deliver.sh --conti [WHEN] --from <your tool> [--to <receiver>] --session <id> [--doc <path>]... [--tmux TARGET] [--file <tmp> --save tmp|plans --slug <slug>]`.
   It prints a `conti: ...` line and copies that command to the clipboard.
4. **Report** the `conti ...` command in a code block, ready to paste. If it
   still has `HH:MM`, tell the user to swap in the send time (a time already
   past today means tomorrow). Mention `pgrep -af conti` / `pkill -f conti` to
   check or cancel it once scheduled. `conti` prints a PID and a log path under
   `${XDG_CACHE_HOME:-~/.cache}/conti/`: this confirms scheduling, not delivery.
   If nothing arrives, inspect that log for inhibitor or tmux errors; an
   `Enter sent` entry confirms the keys were sent, not that the agent accepted
   the request.

## Notes

- Claude Code: opening a kitty tab/window reaches the user's desktop, which a
  sandboxed shell may block. If the `delivered:` line says a kitty view opened
  but none appeared, attach to the reported tmux session, or rerun with the
  sandbox disabled.
- Kitty tabs need remote control over a socket (this shell has no tty):
  `allow_remote_control yes` plus `listen_on unix:/tmp/kitty` in
  `kitty.conf`, then restart kitty. Without `listen_on`, a kitty window opens
  instead of a tab.
- The new tmux window starts the tool with no flags. If a startup dialog
  (update or trust prompt) blocks it, delivery falls back to the clipboard and
  the window stays open for the user.
- Don't commit or push as part of a handoff.
- The conti message is typed into the pane with `tmux send-keys`, so it stays
  on one line. `deliver.sh` builds and shell-quotes it; don't hand-write it.
