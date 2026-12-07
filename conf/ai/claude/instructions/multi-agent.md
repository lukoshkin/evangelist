## Working alongside other AI tools

**Which tools a project uses** is the project's call, not the machine's.
Read it from an `AI tools: claude, codex` line in the project's
instruction file (`AGENTS.md`, `CLAUDE.md` or
`.github/copilot-instructions.md`), with what each one does under
`## AI roles`.
Without the line, infer it from the repo: `CLAUDE.md` or `.claude/`
(Claude), `.codex/` (Codex), `.cursor/` (Cursor),
`.github/copilot-instructions.md` (Copilot); a bare `AGENTS.md` doesn't
name a tool (Codex, Cursor and Copilot all read it). If two files
declare different `AI tools:` lines, ask which is current. The rest of this section
applies only when more than one tool is in use; when unsure, ask before
starting a cross-tool routine.

- **Shared instructions.** With several tools, `AGENTS.md` holds the
  project rules; each tool's own file only bridges to it and adds notes
  specific to that tool: `CLAUDE.md` imports it (`@AGENTS.md`),
  `.github/copilot-instructions.md` says to follow `AGENTS.md`. A rule
  found in only one tool's file is a gap: point it out. (A single-tool
  project keeps everything in that tool's own file.)
- **Roles.** Follow `## AI roles` (e.g. which tool generates images, which
  implements, which reviews). Don't take over another tool's role, or
  spend its quota, unless the user asks.
- **One working tree, one agent.** Never edit a tree another agent is
  working in. Parallel work goes in separate worktrees or branches; check
  `git status` for edits you didn't make before touching files, and leave
  them alone.
- **Cross-review.** The reviewer is the other tool, started cold: it gets
  the diff or the document plus the goal, not your reasoning. Verify each
  finding before acting on it; report the ones you reject, with why, and
  let the user decide on those. The author fixes; the reviewer doesn't
  edit.
- **Handoff.** Between Claude and Codex, hand work over with `/handoff`
  and pick it up with `/resume-work`. With other tools, write the same
  content as a Markdown note (goal, done, in flight, next step, binding
  constraints) where the project's `## AI roles` says, else in the
  project's docs or the scratch area, and give the user its path. Either
  way the receiving agent trusts git over the handoff text where they
  disagree.
- **Usage limits.** When close to a limit mid-task, stop at a clean point
  and write a handoff rather than leaving half-applied edits.
