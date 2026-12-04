# --- Environment variables from ~/.env ---
# Every assignment in the file is exported (KEY=value per line; quote values
# containing spaces). The file is *sourced*, i.e. executed as shell code, so
# it is skipped unless it is owned by you, and you are warned when it is
# readable by group/others (it usually holds tokens).
() {
  local env_file="$HOME/.env"
  [[ -f $env_file ]] || return 0
  if [[ ! -O $env_file ]]; then
    print -u2 "custom.zsh: $env_file is not owned by $USER; not sourcing it."
    return 1
  fi
  if [[ -n $(find "$env_file" \( -perm -040 -o -perm -004 \) 2>/dev/null) ]]; then
    print -u2 "custom.zsh: $env_file is group/world-readable; run: chmod 600 $env_file"
  fi
  ## Scoped to this anonymous function: `allexport` is restored afterwards
  ## even if it was already on, unlike a bare `set -a; ...; set +a`.
  setopt local_options all_export
  source "$env_file" || print -u2 "custom.zsh: errors while sourcing $env_file"
}

# npm-global/bin (the prefix sudo.builder.sh's Node.js installer configures)
# is already added to $PATH by conf/zsh/zshrc's core PATH export. Uncomment
# below only if you use a different/custom npm prefix.
# export PATH="$HOME/.local/share/npm-global/bin:$PATH"

# --- Neovim minimal-startup flags (see conf/nvim/edge/lua/user/env.lua) ---
# Uncomment to skip Mason, treesitter parser auto-install, and UI chrome
# (bufferline/lualine/notify), for a lighter startup on weak/remote hosts.
# Keymaps and options are unaffected.
# export NVIM_MINIMAL=1
# Independent of NVIM_MINIMAL: make the Mason-installed basedpyright
# binary reachable for Python go-to-definition/hover, without pulling
# in mason.nvim or any other mason-installed server.
# export NVIM_MINIMAL_PYLSP=1
# Independent of NVIM_MINIMAL_PYLSP: still install the Python treesitter
# parser under NVIM_MINIMAL, so plugins that parse Python (e.g.
# pymove.nvim) keep working. Requires the `tree-sitter` CLI on $PATH.
# export NVIM_MINIMAL_PYTS=1

# --- SSH agent: reuse the session-wide one, never spawn one per shell ---
# - macOS: launchd runs an agent and sets $SSH_AUTH_SOCK.
# - Linux (systemd): the socket-activated `ssh-agent.socket` user unit listens
#   on /run/user/<uid>/openssh_agent (`systemctl --user status ssh-agent.socket`).
# Starting `ssh-agent` here (the old fallback) gives every new tab/pane its
# own private agent, and a fresh passphrase prompt, whenever neither of the
# above is found. A stale $SSH_AUTH_SOCK (e.g. inherited by a tmux session
# whose agent died) is also replaced by the systemd socket when available.
() {
  local systemd_sock="/run/user/$(id -u)/openssh_agent"
  [[ -S $systemd_sock ]] || return 0
  if [[ -z $SSH_AUTH_SOCK || ! -S $SSH_AUTH_SOCK ]]; then
    export SSH_AUTH_SOCK=$systemd_sock
  fi
}

# No agent at all (e.g. a host without systemd): uncomment to share ONE agent
# across all shells via a fixed socket path, instead of one agent per shell.
# () {
#   local sock="$HOME/.ssh/agent.sock"
#   ssh-add -l &>/dev/null
#   (( $? == 2 )) || return 0
#   SSH_AUTH_SOCK=$sock ssh-add -l &>/dev/null
#   if (( $? == 2 )); then
#     rm -f "$sock"
#     ssh-agent -a "$sock" >/dev/null
#   fi
#   export SSH_AUTH_SOCK=$sock
# }

# Keys to load, as "<private key path>:<comment given via -C at creation>".
# A key is added only if the agent is reachable and its comment is not
# already listed by `ssh-add -l`.
ssh_keys=(
  # "$HOME/.ssh/some_key:<what you specified in -C option on the key creation>"
)

() {
  local loaded entry key comment
  loaded=$(ssh-add -l 2>/dev/null)
  ## 0: keys loaded, 1: agent reachable but empty, 2: no agent reachable.
  (( $? == 2 )) && return 0
  for entry in "${ssh_keys[@]}"; do
    key=${entry%%:*}
    comment=${entry#*:}
    [[ -f $key ]] || continue
    grep -qF -- "$comment" <<<"$loaded" || ssh-add "$key"
  done
}

# --- Machine-specific folder shortcuts (examples; e.g. WSL) ---
# export DESKTOP="/mnt/c/Users/<you>/OneDrive/Desktop"
# export DOWNLOADS="/mnt/c/Users/<you>/Downloads"
