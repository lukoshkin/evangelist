## Efficiency

For bulk renaming use sed/awk/python scripts **only when the replacement is
unconditionally safe** — e.g., a unique symbol name, a config key that appears
nowhere else, or an import path with no substring collisions. When a token
appears in multiple semantic contexts (common words, short names, names that
are substrings of other identifiers), use the Edit tool per-file instead so
each occurrence is verified in context. When unsure, prefer Edit.
Before running a scripted replacement, `git add` the affected files so the
diff is easy to review with `git diff --cached` afterward.

Leave formatting to ruff (a Stop hook runs it in projects that configure
ruff) and tests to the human (the environment may not be fully set up in
Claude's session).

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

## Doc schemas

A project's work tracking follows one of two doc schemas, named in its
instruction file (`CLAUDE.md`, `AGENTS.md` or
`.github/copilot-instructions.md`, whichever it has) by a
`Doc schema: solo` or `Doc schema: jira` line (written by
`bootstrap-project-docs`). Follow the named one (its rules are in the
matching section below, if this machine loads it). Without the line, infer
it: `docs/roadmap/` or `docs/ROADMAP.md` means solo; `docs/tickets/`
means jira (its docs may instead live under `$JIRA_DOCS_DIR`); otherwise ask before creating any doc structure. If the
schema's section isn't loaded here, work from the project's own docs and
its instruction file.
