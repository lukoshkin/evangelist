#!/usr/bin/env bash
## conf/ai/install.sh — provision Claude Code config and convert it to
## the other assistants. Invoked by evangelist's `ai` component.
## Usage: install.sh [MODE] [TOOL] [--force]
##   MODE  = 1 (scripted + finalize) | 2 (delegate)             — default 1
##   TOOL  = claude | codex | copilot | cursor | all, or a comma list
##           (e.g. claude,codex)                                 — default all
##           Claude artifacts are always linked; the rest are converted.
##   --force  Back up existing regular files at the symlink targets to
##            <file>.pre-evangelist.bak. Without it, the script refuses
##            to touch any user-owned file in ~/.claude and exits 1.

set -euo pipefail

AI_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_SRC="$AI_DIR/claude"
STAMP_DIR="$AI_DIR/convert/tested-versions"

FORCE=false
_positional=()
for _arg in "$@"; do
  case $_arg in
  --force | -f) FORCE=true ;;
  *) _positional+=("$_arg") ;;
  esac
done
MODE="${_positional[0]:-1}"
TOOL="${_positional[1]:-all}"

## The CLAUDE.md assembler and the converter need Python 3.10+; check
## before touching ~/.claude so a failure leaves the old setup intact.
python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null || {
  echo "conf/ai/install.sh: needs python3 >= 3.10" >&2
  exit 1
}

## --- symlink the canonical Claude artifacts into ~/.claude ---
mkdir -p "$HOME/.claude"

CLAUDE_ITEMS=(commands skills scripts statusline.sh settings.json)
_conflicts=()
for item in "${CLAUDE_ITEMS[@]}"; do
  src="$CLAUDE_SRC/$item"
  dst="$HOME/.claude/$item"
  [[ -e "$src" ]] || continue
  [[ -e "$dst" && ! -L "$dst" ]] && _conflicts+=("$dst")
done

if ((${#_conflicts[@]})) && ! $FORCE; then
  {
    echo "Refusing to overwrite existing regular files in ~/.claude:"
    printf '  %s\n' "${_conflicts[@]}"
    echo "Re-run with --force to back them up as <file>.pre-evangelist.bak and symlink."
  } >&2
  exit 1
fi

for item in "${CLAUDE_ITEMS[@]}"; do
  src="$CLAUDE_SRC/$item"
  dst="$HOME/.claude/$item"
  [[ -e "$src" ]] || continue
  if [[ -e "$dst" && ! -L "$dst" ]]; then
    mv "$dst" "$dst.pre-evangelist.bak"
  fi
  ln -sfn "$src" "$dst"
done
echo "Linked Claude Code artifacts into ~/.claude"

## CLAUDE.md is generated per machine from claude/instructions/ modules,
## selected by $XDG_STATE_HOME/evangelist/ai-profile (tier=, modules=) and
## extended by .../ai-local.md. A hand-adapted copy (no generated marker)
## is kept until the user deletes it.
( cd "$AI_DIR" && python3 -m convert.instructions --install "$HOME/.claude/CLAUDE.md" )

## --- other-tool conversion ---
_tools=()
for _t in ${TOOL//,/ }; do
  case $_t in
  all) _tools=(codex copilot cursor); break ;;
  claude) ;;
  codex | copilot | cursor) _tools+=("$_t") ;;
  *) echo "install.sh: unknown tool '$_t'" >&2; exit 1 ;;
  esac
done
[[ -n "${_tools[*]-}" ]] || exit 0  # nounset-safe on bash 3.2

PROMPT_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/evangelist/ai-migration"
mkdir -p "$PROMPT_DIR"

render() {
  ## render <tool> <template> <out> <phase> — substitute placeholders
  local tool template out phase stamp_path current_version recorded_version
  tool="$1"
  template="$2"
  out="$3"
  phase="$4"
  stamp_path="$STAMP_DIR/$tool.txt"
  current_version="$(detect_tool_version "$tool")"
  recorded_version="$(recorded_tested_version "$tool")"

  (
    cd "$AI_DIR"
    python3 -m convert.prompt_render \
      --template "$template" \
      --output "$out" \
      --tool "$tool" \
      --phase "$phase" \
      --ai-dir "$AI_DIR" \
      --claude-src "$CLAUDE_SRC" \
      --stamp-path "$stamp_path" \
      --current-tool-version "$current_version" \
      --recorded-tested-version "$recorded_version"
  )
}

detect_tool_version() {
  local tool version
  tool="$1"
  if ! command -v "$tool" >/dev/null 2>&1; then
    printf 'unknown (%s binary not found locally)' "$tool"
    return
  fi

  version="$("$tool" --version 2>/dev/null | head -n 1 || true)"
  [[ -n "$version" ]] || version="$("$tool" -v 2>/dev/null | head -n 1 || true)"
  [[ -n "$version" ]] || version="unknown ($tool did not report a version)"
  version="${version%.}"
  printf '%s' "$version"
}

recorded_tested_version() {
  local tool stamp_path version
  tool="$1"
  stamp_path="$STAMP_DIR/$tool.txt"
  if [[ ! -f "$stamp_path" ]]; then
    printf 'unrecorded'
    return
  fi

  version="$(sed -n 's/^tested-version: //p' "$stamp_path" | head -n 1)"
  [[ -n "$version" ]] || version="unrecorded"
  printf '%s' "$version"
}

if [[ "$MODE" == "1" ]]; then
  for tool in "${_tools[@]}"; do
    ( cd "$AI_DIR" && python3 -m convert.convert --tool "$tool" )
  done
  for tool in "${_tools[@]}"; do
    render "$tool" "$AI_DIR/convert/prompts/finalize.md.tmpl" \
      "$PROMPT_DIR/$tool-FINALIZE.md" "finalize"
  done
  echo "Mode 1: converted ($TOOL). Review prompts in $PROMPT_DIR/"
else
  for tool in "${_tools[@]}"; do
    render "$tool" "$AI_DIR/convert/prompts/delegate.md.tmpl" \
      "$PROMPT_DIR/$tool-DELEGATE.md" "delegate"
  done
  echo "Mode 2: open the target assistant(s) and run the prompt(s) in $PROMPT_DIR/"
fi
