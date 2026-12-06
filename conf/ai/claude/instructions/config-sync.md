## AI assistant config sync

Skills, commands, helper scripts and `settings.json` in `~/.claude` are
symlinks into `$EVANGELIST/conf/ai/claude/`, so edits land in the repo.
`~/.claude/CLAUDE.md` is generated from the modules in
`conf/ai/claude/instructions/` plus this machine's
`$XDG_STATE_HOME/evangelist/ai-local.md`: edit those, never the generated
file. Don't run `evangelist update ai` yourself; after changing any of
these, remind the user to run it (it regenerates `CLAUDE.md` and the
Copilot/Codex/Cursor versions).
