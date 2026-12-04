#!/usr/bin/env zsh
## Claude Code statusline (one line): cwd · git branch · context bar
## Usage limits (5h/7d) are shown by the ribbon plugin instead.
##
## zsh variant — macOS compatible (no mapfile).

input=$(cat)

fields=( ${(f)"$(echo "$input" | jq -r '
  .workspace.current_dir // .cwd // "",
  (.context_window.used_percentage // 0 | floor)
')"} )

## zsh arrays are 1-indexed
cwd=${fields[1]}
pct=${fields[2]}

[[ -z "$cwd" ]] && cwd=$(pwd)
[[ "$pct" -gt 100 ]] 2>/dev/null && pct=100

GREEN='\033[32m'
YELLOW='\033[33m'
RED='\033[31m'
DIM='\033[2m'
RESET='\033[0m'

PWD_COLOR='\033[1;38;5;226;44m'
BRANCH_COLOR='\033[31m'

pct_color() {
  if [[ "$1" -ge 90 ]]; then printf '%s' "$RED"
  elif [[ "$1" -ge 70 ]]; then printf '%s' "$YELLOW"
  else printf '%s' "$GREEN"; fi
}

disp_cwd="${cwd/#$HOME/\~}"

branch=$(git -C "$cwd" branch --show-current 2>/dev/null)

branch_symbols() {
  local porcelain bl rest line xy sym=""
  local renamed=0 newfile=0 deleted=0 modified=0 untracked=0 ahead=0 behind=0
  porcelain=$(git -C "$cwd" status --porcelain=v1 --branch 2>/dev/null) || return
  bl=${porcelain%%$'\n'*}
  rest=${porcelain#*$'\n'}
  [[ "$rest" = "$porcelain" ]] && rest=""

  [[ $bl == *'[ahead '* || $bl == *', ahead '* ]] && ahead=1
  [[ $bl == *'behind '* ]] && behind=1

  while IFS= read -r line; do
    [[ -z "$line" ]] && continue
    xy=${line:0:2}
    case $xy in
      '??') untracked=1 ;;
      R*|*R) renamed=1 ;;
      A*) newfile=1 ;;
      D*|*D) deleted=1 ;;
      M*|*M) modified=1 ;;
    esac
  done <<< "$rest"

  [[ "$renamed" = 1 ]] && sym+='>'
  [[ "$newfile" = 1 ]] && sym+='+'
  [[ "$deleted" = 1 ]] && sym+='x'
  [[ "$modified" = 1 ]] && sym+='!'
  [[ "$untracked" = 1 ]] && sym+='?'
  if [[ "$ahead" = 1 && "$behind" = 1 ]]; then sym+='%'
  elif [[ "$ahead" = 1 ]]; then sym+='*'
  elif [[ "$behind" = 1 ]]; then sym+='&'; fi

  [[ -n "$sym" ]] && printf ' %s' "$sym"
}

[[ -n "$branch" ]] && branch="${branch}$(branch_symbols)"

bar_color=$(pct_color "$pct")
filled=$(( pct / 10 ))
empty=$(( 10 - filled ))
fill=$(printf "%${filled}s")
pad=$(printf "%${empty}s")
bar="${fill// /█}${pad// /░}"

pipe=" ${DIM}|${RESET} "

line="${PWD_COLOR} ${disp_cwd} ${RESET}"
if [[ -n "$branch" ]]; then
  line="${line}  ${BRANCH_COLOR}🌿 ${branch}${RESET}${pipe}${bar_color}${bar}${RESET} ${pct}% ctx"
else
  line="${line}  ${bar_color}${bar}${RESET} ${pct}% ctx"
fi

printf '%b\n' "$line"
