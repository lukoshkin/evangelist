export PATH="$HOME/.local/share/npm-global/bin:$PATH"
key_to_add=~/.ssh/some_key
comment_in_key=<what you specified in -C option on the key creation>

# --- SSH agent bootstrap ---
# Prefer an already-running, session-wide agent over starting a new one:
#   - macOS: launchd already manages one and sets $SSH_AUTH_SOCK.
#   - Linux (systemd): a socket-activated `ssh-agent.socket` user unit is
#     common these days (check with `systemctl --user status ssh-agent.socket`),
#     listening on /run/user/<uid>/openssh_agent.
# Blindly searching /tmp/ssh-*/agent.* and `pkill`-ing any non-matching
# agent (the old approach) can miss a systemd-managed agent entirely and
# ends up killing the agent other shells/panes are actively using, causing
# a brand new agent (and a fresh passphrase prompt) on every new terminal.
if [ -z "$SSH_AUTH_SOCK" ]; then
  _systemd_ssh_sock="/run/user/$(id -u)/openssh_agent"
  if [ -S "$_systemd_ssh_sock" ]; then
    export SSH_AUTH_SOCK="$_systemd_ssh_sock"
  fi
  unset _systemd_ssh_sock
fi

# Start SSH agent only if we still can't communicate with one
ssh-add -l &>/dev/null
agent_status=$?

if [ $agent_status -eq 2 ]; then
  # Exit code 2: can't connect to any agent - start one scoped to this
  # shell (do NOT pkill other ssh-agent processes; they may belong to
  # other panes/sessions actively using them).
  eval $(ssh-agent -s)
  agent_status=1  # Set to 1 (no keys) so we add the key below
fi

# Add the key only if it's not already loaded
# Check by comparing the fingerprint or comment from ssh-add -l
if [ $agent_status -ne 0 ] || ! ssh-add -l 2>/dev/null | grep -q "$comment_in_key"; then
  ssh-add "$key_to_add"
fi
