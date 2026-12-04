--- Generic plugin-quarantine mechanism.
---
--- Some plugins fail loudly and repeatedly when an external dependency is
--- missing (e.g. mcphub.nvim's "mcp-hub executable not found", shown on
--- every single startup instead of once). Rather than hand-rolling an
--- executable check for every such plugin, wrap its `config` function with
--- `M.guard(name, fn)`: if `fn` throws once, the plugin is quarantined
--- (persisted across restarts) and won't be attempted again until the
--- user clears it with `:UserPluginHealthReset`.
---
--- Combine `M.enabled(name)` into a plugin's `cond` so the quarantine
--- actually skips loading it (and re-running its noisy build/setup) on
--- the next start, instead of merely swallowing one error and reloading
--- it (and failing again) every time regardless.
---
--- NOTE: the state file is a plain read-modify-write with no locking, so
--- two concurrent Neovim instances hitting it around the same time can
--- clobber each other's update. Worst case is a lost quarantine (one more
--- nag before it "sticks"), never corruption -- not worth the complexity
--- of a lockfile for this use case.
local M = {}

local state_file = vim.fn.stdpath "state" .. "/user-plugin-health.json"

local function load_state()
  local ok, lines = pcall(vim.fn.readfile, state_file)
  if not ok then
    return {}
  end
  local decode_ok, decoded = pcall(vim.json.decode, table.concat(lines, "\n"))
  if not decode_ok or type(decoded) ~= "table" then
    return {}
  end
  --- Drop any entry that isn't a well-formed `{error, timestamp}` table
  --- (e.g. from hand-editing the state file) so callers can safely index
  --- `info.timestamp`/`info.error` without extra nil-checks everywhere.
  for name, info in pairs(decoded) do
    if type(info) ~= "table" then
      decoded[name] = nil
    end
  end
  return decoded
end

local function save_state(state)
  --- `vim.json.encode({})` serializes an empty Lua table as a JSON array
  --- (`[]`); force the object form (`{}`) so the file's schema is
  --- consistent regardless of whether anything is quarantined.
  local to_encode = vim.tbl_isempty(state) and vim.empty_dict() or state
  local ok, encoded = pcall(vim.json.encode, to_encode)
  if ok then
    pcall(vim.fn.writefile, { encoded }, state_file)
  end
end

--- @param name string
--- @return boolean
function M.is_quarantined(name) return load_state()[name] ~= nil end

--- @param name string
--- @return boolean true if the plugin should be loaded (i.e. NOT quarantined)
function M.enabled(name) return not M.is_quarantined(name) end

--- @param name string
--- @param err any
function M.quarantine(name, err)
  local state = load_state()
  if state[name] then
    return -- already quarantined; don't re-notify on every failed retry
  end
  state[name] = { error = tostring(err), timestamp = os.date "%Y-%m-%d %H:%M:%S" }
  save_state(state)
  vim.schedule(function()
    vim.notify(
      string.format(
        "Plugin %q failed to load and has been quarantined -- it will"
          .. " be skipped on future startups.\n%s\nRun `:UserPluginHealthReset"
          .. " %s` after fixing the issue to retry it.",
        name,
        tostring(err),
        name
      ),
      vim.log.levels.ERROR,
      { title = "user.health" }
    )
  end)
end

--- @param name string|"all"
function M.reset(name)
  if name == "all" then
    save_state {}
    return
  end
  local state = load_state()
  state[name] = nil
  save_state(state)
end

--- @return table<string, {error: string, timestamp: string}>
function M.list() return load_state() end

--- Wrap a plugin's `config` function so a synchronous error quarantines
--- the plugin (once) instead of erroring out on every single startup.
--- Does not catch asynchronous failures (e.g. a job spawned in a
--- callback) -- gate those with an executable/`cond` check instead.
--- @param name string
--- @param fn function
--- @return function
function M.guard(name, fn)
  return function(...)
    local ok, err = pcall(fn, ...)
    if not ok then
      M.quarantine(name, err)
    end
  end
end

--- :checkhealth user
function M.check()
  local health = vim.health
  health.start "Plugin quarantine (user.health)"
  local state = M.list()
  if vim.tbl_isempty(state) then
    health.ok "No plugins are currently quarantined."
    return
  end
  for name, info in pairs(state) do
    health.warn(
      string.format("%s -- quarantined at %s", name, info.timestamp),
      { string.format("Run `:UserPluginHealthReset %s` to retry.", name) }
    )
    health.info(info.error)
  end
end

return M
