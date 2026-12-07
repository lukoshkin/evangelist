#!/usr/bin/env bash
# Deliver a handoff prompt: paste into a tmux pane, copy to the clipboard, and/or save to a file.
#
#   deliver.sh --file PROMPT.md --to claude|codex [--tmux [TARGET]] [--clip]
#              [--save tmp|plans] [--slug SLUG]
#   deliver.sh --conti [WHEN] --from claude|codex --session ID [--to claude|codex]
#              [--doc PATH]... [--tmux TARGET] [--file PROMPT.md --save tmp|plans]
#
# No --tmux/--clip → --tmux. --tmux without TARGET opens a new window running
# the --to tool. Outside tmux it starts a detached tmux session instead and shows
# it in a kitty tab (needs kitty `listen_on`) or a new kitty window. Without the
# tmux binary, falls back to the clipboard. Never presses Enter.
# Prints one "delivered: ..." line per action taken.
#
# --conti pastes nothing now: it prints (and copies) a `conti` shell command that
# later types `/resume-work <from> <session> Read first: <docs>` into TARGET
# (the pane running --to, default: the other tool than --from; empty TARGET →
# conti's pane picker). WHEN defaults to the
# HH:MM placeholder for the user to fill in.
set -euo pipefail

LONG_PROMPT_CHARS=6000
READY_TIMEOUT_S=30

die() { echo "deliver.sh: $*" >&2; exit 1; }

prompt_file="" to="" mode_tmux=0 tmux_target="" mode_clip=0 save="" slug="session"
mode_conti=0 when="HH:MM" from="" session=""
docs=()
while (($#)); do
  case "$1" in
    --conti)
      mode_conti=1
      if [[ ${2:-} && $2 != --* ]]; then when=$2; shift; fi
      shift ;;
    --from) from=$2; shift 2 ;;
    --session) session=$2; shift 2 ;;
    --doc) docs+=("$2"); shift 2 ;;
    --file) prompt_file=$2; shift 2 ;;
    --to) to=$2; shift 2 ;;
    --tmux)
      mode_tmux=1
      if [[ ${2:-} && $2 != --* ]]; then tmux_target=$2; shift; fi
      shift ;;
    --clip) mode_clip=1; shift ;;
    --save) save=$2; shift 2 ;;
    --slug) slug=${2//[^A-Za-z0-9_-]/_}; shift 2 ;;
    *) die "unknown argument: $1" ;;
  esac
done

if ((mode_conti)) && [[ -z $to ]]; then
  case $from in
    claude) to=codex ;;
    codex) to=claude ;;
  esac
fi
[[ $to == claude || $to == codex ]] || die "--to must be claude or codex"
[[ -z $save || $save == tmp || $save == plans ]] || die "--save must be tmp or plans"
if ((mode_conti)); then
  [[ $from == claude || $from == codex ]] || die "--conti needs --from claude|codex"
  [[ -n $session ]] || die "--conti needs --session ID"
  [[ -z $save || -f $prompt_file ]] || die "--save needs --file naming an existing prompt file"
else
  [[ -f $prompt_file ]] || die "--file must name an existing prompt file"
  ((mode_tmux || mode_clip)) || mode_tmux=1
fi

# Variables that tie a process to the sending agent's session. Left in, a new
# tmux server, kitty window or agent inherits them, and Claude started there
# runs as a child session (CLAUDE_CODE_CHILD_SESSION=1).
# shortcut: a name list, not the login env; extend it when a new marker var shows up
AGENT_MARKERS='CLAUDECODE|CLAUDE_PID|CLAUDE_EFFORT|CLAUDE_CODE_(SESSION|CHILD|MESSAGING|ENTRYPOINT|EXECPATH|STARTER)[A-Z_]*|CODEX_(SANDBOX|THREAD|SESSION)[A-Z_]*|CODEX_TOOL_CALL_ID'

# `-u NAME` flags for the markers in the given `NAME=value` lines
unset_flags() {
  { grep -oE "^($AGENT_MARKERS)=" || true; } | tr -d = | sort -u | sed 's/^/-u /' | tr '\n' ' '
}

# Markers exported by this shell
AGENT_UNSET=$(env | unset_flags)

# Markers a pane would get: this shell's plus those stored in an existing tmux
# server (seeded by an earlier, leaky handoff). CLAUDECODE is always dropped.
pane_unset() {
  { env; tmux show-environment -g 2>/dev/null; tmux show-environment 2>/dev/null; echo CLAUDECODE=; } | unset_flags
}

have_tmux() { [[ -n ${TMUX:-} ]] && command -v tmux >/dev/null; }
have_tmux_bin() { command -v tmux >/dev/null; }

unique_session() {
  local base=$1 name=$1 n=2
  while tmux has-session -t "=$name" 2>/dev/null; do name="$base-$n"; n=$((n + 1)); done
  printf '%s\n' "$name"
}

# Show a detached session to the user: a kitty tab when kitty listens on a socket
# (remote control needs it; this shell has no tty), else a new kitty window.
show_session() {
  local session=$1
  if [[ -n ${KITTY_LISTEN_ON:-} ]] &&
    kitty @ --to "$KITTY_LISTEN_ON" launch --type=tab --tab-title "$session" \
      --cwd "$PWD" tmux attach -t "=$session" >/dev/null 2>&1; then
    echo "delivered: opened kitty tab \"$session\" attached to tmux session $session"
  elif [[ -n ${KITTY_WINDOW_ID:-} && -n ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]] && command -v kitty >/dev/null; then
    # shellcheck disable=SC2086
    setsid -f env $AGENT_UNSET kitty --title "$session" tmux attach -t "=$session" >/dev/null 2>&1
    echo "delivered: opened a kitty window attached to tmux session $session"
  else
    echo "delivered: started detached tmux session $session — attach with: tmux attach -t $session"
  fi
}

unique_path() {
  local base=$1 candidate=$1.md n=2
  while [[ -e $candidate ]]; do candidate="$base-$n.md"; n=$((n + 1)); done
  printf '%s\n' "$candidate"
}

save_prompt() {
  local where=$1 dir path
  if [[ $where == plans ]]; then
    dir="$(git rev-parse --show-toplevel 2>/dev/null || pwd)/docs/plans"
    mkdir -p "$dir"
  fi
  # set -e is off inside the $(...) callers use, hence the explicit returns
  if [[ $where == tmp ]]; then
    # mktemp creates the file 0600 under an unguessable name: no symlink race in shared /tmp
    path=$(mktemp "/tmp/$(date +%F)-$slug-handoff.XXXXXX") || return 1
    cat <"$prompt_file" >"$path" || { rm -f "$path"; return 1; }
  else
    path=$(unique_path "$dir/$(date +%F)-$slug-handoff")
    (umask 077 && cp "$prompt_file" "$path") || return 1
  fi
  echo "delivered: saved to $path" >&2
  printf '%s\n' "$path"
}

copy_clip() {
  if [[ -n ${WAYLAND_DISPLAY:-} ]] && command -v wl-copy >/dev/null; then
    wl-copy <"$1"
  elif command -v xclip >/dev/null; then
    xclip -selection clipboard <"$1"
  elif command -v pbcopy >/dev/null; then
    pbcopy <"$1"
  else
    die "no clipboard tool (wl-copy / xclip / pbcopy) found"
  fi
  echo "delivered: copied to clipboard"
}

# Idle input prompt, not a startup dialog (update / trust-folder menus also use › and ❯).
# Claude follows ❯ with a non-breaking space, so don't match a plain space after it.
ready_pattern() {
  case $to in
    codex) echo 'for shortcuts' ;;
    claude) echo '^❯' ;;
  esac
}

wait_ready() {
  # Status lines redraw constantly, so require the prompt on two consecutive polls instead of a still screen.
  local pane=$1 deadline=$((SECONDS + READY_TIMEOUT_S)) streak=0 cur
  while ((SECONDS < deadline)); do
    sleep 1
    cur=$(tmux capture-pane -p -t "$pane" 2>/dev/null) || return 1
    if grep -Eq "$(ready_pattern)" <<<"$cur" && ! grep -Eq '^\s*(›|❯)[^[:alnum:]]{1,3}[0-9]+\.' <<<"$cur"; then
      ((++streak >= 2)) && return 0
    else
      streak=0
    fi
  done
  return 1
}

paste_tmux() {
  local payload=$1 pane
  if [[ -n $tmux_target ]]; then
    pane=$tmux_target
  else
    if have_tmux; then
      pane=$(tmux new-window -P -F '#{pane_id}' -n "$to-handoff" -c "$PWD" "env $(pane_unset) $to")
    else
      local session
      session=$(unique_session "$to-$slug")
      # shellcheck disable=SC2086 # AGENT_UNSET is a list of flags
      pane=$(env $AGENT_UNSET tmux new-session -d -P -F '#{pane_id}' -s "$session" -x 200 -y 50 \
        -c "$PWD" "env $(pane_unset) $to")
      show_session "$session"
    fi
    if ! wait_ready "$pane"; then
      echo "deliver.sh: $to in tmux pane $pane did not show a ready prompt within ${READY_TIMEOUT_S}s" >&2
      return 1
    fi
  fi
  tmux load-buffer -b handoff "$payload"
  tmux paste-buffer -p -d -b handoff -t "$pane"
  echo "delivered: pasted into tmux pane $pane ($to) — review and press Enter there"
}

shell_quote() { printf "'%s'" "${1//\'/\'\\\'\'}"; }

# The message is typed with `tmux send-keys`, so it must stay on one line:
# a newline would submit it early.
deliver_conti() {
  local saved="" invoke msg cmd
  if [[ -n $save ]]; then saved=$(save_prompt "$save") || exit 1; fi
  [[ $to == codex ]] && invoke='$resume-work' || invoke=/resume-work
  msg="$invoke $from $session"
  [[ -n $saved ]] && msg+=" Handoff notes: $saved."
  if ((${#docs[@]})); then
    msg+=" Read first: ${docs[0]}"
    local doc
    for doc in "${docs[@]:1}"; do msg+=", $doc"; done
  fi
  cmd="conti $when $(shell_quote "$tmux_target") $(shell_quote "$msg")"
  echo "conti: $cmd"
  [[ $when == HH:MM ]] && echo "delivered: replace HH:MM with the send time (or a duration like 2h) before running"
  local tmp
  tmp=$(mktemp)
  printf '%s' "$cmd" >"$tmp"
  (copy_clip "$tmp") || echo "delivered: clipboard unavailable, copy the conti line above"
  rm -f "$tmp"
}

if ((mode_conti)); then
  deliver_conti
  exit 0
fi

payload=$prompt_file
saved=""
if [[ -n $save ]]; then
  saved=$(save_prompt "$save")
elif ((mode_tmux)) && have_tmux_bin && (($(wc -m <"$prompt_file") > LONG_PROMPT_CHARS)); then
  saved=$(save_prompt tmp)
  echo "delivered: prompt over $LONG_PROMPT_CHARS chars, pasting a pointer instead"
fi
if [[ -n $saved ]]; then
  payload=$(mktemp)
  trap 'rm -f "$payload"' EXIT
  # shellcheck disable=SC2016  # backticks are literal Markdown
  printf 'Read `%s` and continue the work from its checkpoint.' "$saved" >"$payload"
fi

if ((mode_tmux)); then
  if ! have_tmux_bin; then
    echo "delivered: tmux unavailable, falling back to clipboard"
    mode_clip=1
  elif ! paste_tmux "$payload"; then
    echo "delivered: tmux paste failed, falling back to clipboard"
    mode_clip=1
  fi
fi
((mode_clip)) && copy_clip "$payload"
exit 0
