---
name: learning-corpus
description: Shared mechanics for a browsable, structured learning-notes corpus (INDEX.md + numbered topic folders + pandoc-rendered HTML viewer). Callers (lvlup-session, socratic-learning) supply their own topic content; this skill only handles scaffolding, registration, writes, and rendering. Invoke via /learning-corpus <init|add-topic|update-topic|render> ...args, or by another skill's own procedure calling the same operations.
---

# Learning Corpus

Shared corpus mechanics for any skill that wants to persist structured
learning material as a browsable static site. Owns file layout, `INDEX.md`
bookkeeping, and HTML rendering. Does **not** own topic content — callers
render their own markdown body and hand it to `update-topic`.

## Status vocabulary

Four states, fixed:

| Status | Icon |
|---|---|
| `pending` | 📋 |
| `in_progress` | ⏳ |
| `needs_review` | ⚠️ |
| `done` | ✅ |

## Corpus shape

```
<corpus-root>/
├── INDEX.md
├── index.html            (generated)
├── build_viewer.py        (copied once, at init)
├── _session.md / .html
├── _assets/
│   └── style.css          (copied once, at init)
└── NN-<slug>/
    └── 00-overview.md     (+ 00-overview.html once rendered)
```

One numbered folder per topic, flat — no group-level nesting. `NN` is a
zero-padded, monotonically increasing two-digit number, assigned in
registration order.

## OPERATION: `init <corpus-root> [--title <title>] [--source <line>]`

**Idempotent** — if `<corpus-root>/INDEX.md` already exists, do nothing and
report "Corpus already initialized at `<corpus-root>`."

Otherwise:

1. Create `<corpus-root>/_assets/` if it doesn't exist.
2. Copy this skill's `assets/style.css` to `<corpus-root>/_assets/style.css`.
3. Copy this skill's `assets/build_viewer.py` to `<corpus-root>/build_viewer.py`.
4. Write `<corpus-root>/_session.md`:
   ```
   # Session Log

   (no sessions yet)
   ```
5. Write `<corpus-root>/INDEX.md`:
   ```
   # <title, or "Learning Corpus" if not given>

   Legend: 📋 pending · ⏳ in progress · ⚠️ needs review · ✅ done

   <the --source line verbatim, if given, else omit this line>
   ```
6. Report: "Initialized corpus at `<corpus-root>`."

## OPERATION: `add-topic <corpus-root> <slug> <title> [--body <markdown>]`

**Idempotent per slug** — if a folder matching `<corpus-root>/[0-9][0-9]-<slug>`
already exists, do nothing and report "Topic `<slug>` already registered."

Otherwise:

1. Count existing `## ` headers in `<corpus-root>/INDEX.md` → `count`. Next
   number `N = count + 1`, zero-padded to 2 digits (`01`, `02`, ... `10`, ...).
2. Create `<corpus-root>/<N>-<slug>/`.
3. Write `<corpus-root>/<N>-<slug>/00-overview.md`:
   ```
   # <title>

   **Status:** 📋 pending

   <--body content verbatim, or nothing if not given>
   ```
4. Append to `<corpus-root>/INDEX.md`:
   ```

   ## <N (unpadded)>. <title>
   - 📋 [<title>](<N>-<slug>/00-overview.md)
   ```
5. Report: "Added topic `<slug>` as `<N>-<slug>/`."

## OPERATION: `update-topic <corpus-root> <slug> <content> --status <pending|in_progress|needs_review|done>`

1. Glob `<corpus-root>/[0-9][0-9]-<slug>`. If no match, error: "Topic `<slug>`
   not registered — call add-topic first." Do not create it implicitly.
2. Read the existing `00-overview.md`'s first line (`# <title>`) to preserve
   the title exactly as `add-topic` set it.
3. Map `--status` to its icon: `pending`→📋, `in_progress`→⏳,
   `needs_review`→⚠️, `done`→✅.
4. Overwrite `00-overview.md`:
   ```
   # <title, preserved from step 2>

   **Status:** <icon> <status>

   <content, verbatim>
   ```
5. In `INDEX.md`, find the bullet line whose path is
   `<N>-<slug>/00-overview.md` and replace its leading icon (the first
   `\S+` token after `- `) with the new icon from step 3. Leave the rest of
   the line (title, trailing text) untouched.
6. Report: "Updated topic `<slug>` (status: `<status>`)."

## OPERATION: `render <corpus-root>`

1. Check `which pandoc`. If not found: report "pandoc not installed — markdown
   files are up to date, but HTML rendering was skipped. Install pandoc to
   enable the HTML viewer." and stop (this is not an error — markdown is
   always the source of truth and is already current).
2. Otherwise run `python3 build_viewer.py` with cwd = `<corpus-root>`.
3. Report: "Rendered. Open `<corpus-root>/index.html`."

## Lesson pages (hand-authored HTML teaching material)

When a caller teaches a topic with a written lesson (rather than only notes),
the lesson is a self-contained HTML page next to the topic's overview:
`<corpus-root>/NN-<slug>/lesson-NN-<name>.html`. Link it from the overview
under a `## Lessons` section. The corpus ignores generated `*.html`, so keep
an exception for lesson pages (`!*/lesson-*.html` in `.gitignore`).

### HTML construction

Load the `artifact-design` skill before writing a lesson page and follow it
for structure and styling: color tokens on `:root` with light and dark
variants (media query plus `[data-theme]`), an explicit `body` background,
a 16px side gutter and phone-width layout, a real `<title>`, and a Google
Fonts pairing. Lesson pages are written as fragments (no `<!doctype>`,
`<html>` or `<head>`), matching the Artifact tool's contract, so they can be
published as artifacts unchanged. Opened as a plain local file, a fragment
renders in quirks mode with no viewport meta; if a page must be read on a
phone as a file, add a doctype and
`<meta name="viewport" content="width=device-width, initial-scale=1">`.

### Math rendering

Write every formula in LaTeX and render it with MathJax 3, loaded from cdnjs
with a pinned version, in the SVG output (it needs no font downloads):

```html
<script>
  window.MathJax = { tex: { inlineMath: [['\\(', '\\)']], displayMath: [['\\[', '\\]']] }, svg: { fontCache: 'global' } };
</script>
<script defer src="https://cdnjs.cloudflare.com/ajax/libs/mathjax/3.2.2/es5/tex-svg.js"></script>
```

- Inline math is `\( ... \)`, display math is `\[ ... \]` inside a
  `<div class="formula">` (code-background box with `overflow-x: auto`).
  Use `\begin{aligned}` to align multi-line derivations at `=`.
- Style `mjx-container { color: var(--ink) }` so formulas follow the theme.
- Scope any custom SVG CSS to the diagrams (for example `figure > svg`).
  A global `svg { width: 100%; ... }` rule also hits MathJax's inline SVG
  glyphs and blows formulas up to page size.
- Keep notation readable: avoid small subscripts-of-subscripts such as
  `z_{1-\alpha/2}` (write the quantile as `\Phi^{-1}(0.975)`), give each
  symbol one meaning on the page (do not reuse `T` for both a treatment
  assignment and a test statistic, or `p` for both a rate and a p-value),
  and define every symbol where it first appears.
- Write `<` as `\lt` or `&lt;` inside math so the HTML parser does not treat
  it as a tag.
- The script tag carries no Subresource Integrity hash. That is acceptable
  for private study pages. Add `integrity="sha384-..." crossorigin="anonymous"`
  (take the hash from cdnjs) before sharing a page more widely.
- MathJax needs a network connection. For contexts that do not run scripts
  (phone file previewers), pre-render the LaTeX to MathML with
  `pandoc -f markdown -t html --mathml` and strip the scripts.

### Glossary: only on request

Never prepare a glossary in advance. Write the lesson as for a topic the user
already knows, using terms plainly. Add a glossary only when the user asks
about specific terms, and then include just those terms (plus any closely tied
ones needed to read them). Put it in a collapsed block (see below), never
open by default.

### Details: inline for small, collapsed for big

When the user asks a follow-up that changes the lesson:

- **Small correction or clarification** (a symbol definition, a one-line
  reason, a notation fix, a number): edit it inline in the main text.
- **Bigger addition** (a derivation, a worked example, a figure, a multi-step
  explanation, a measurement recipe): put it in an expandable block that is
  closed by default, so the main text stays short and the user opens the
  detail only when needed:

  ```html
  <details class="more"><summary>Short title of the detail</summary>
    <div class="inner"> ...content... </div>
  </details>
  ```

  CSS (once per page):
  `details.more { border:1px solid var(--rule); border-radius:6px; background:var(--surface); padding:0 14px }`,
  `details.more > summary { cursor:pointer; padding:12px 0; font-weight:600; color:var(--accent) }`,
  `details.more[open] > summary { border-bottom:1px solid var(--rule); margin-bottom:14px }`,
  `details.more > .inner { display:flex; flex-direction:column; gap:14px; padding-bottom:14px }`.

Leave a one- or two-sentence takeaway visible next to a collapsed detail when
the main text would otherwise lose its thread.
