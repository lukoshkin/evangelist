local keymap = require("lib.utils").keymap
local open = require("lib.utils")._opener
local fn = require "lib.function"
local misc = require "user.misc"
local api = vim.api

local aug_jj = api.nvim_create_augroup("EasierJJ", { clear = true })
api.nvim_create_autocmd("InsertEnter", {
  command = "set timeoutlen=200",
  group = aug_jj,
})

api.nvim_create_autocmd("InsertLeave", {
  command = "set timeoutlen=1000",
  group = aug_jj,
})

keymap("i", "jj", "<Esc>")

keymap("n", "<A-j>", "o<Esc>")
keymap("n", "<A-k>", "<S-o><Esc>")
keymap("n", "<A-h>", "i<Space><Esc>")
keymap("n", "<A-l>", "a<Space><Esc>")

--- Macos equivalents
keymap("n", "<D-j>", "o<Esc>")
keymap("n", "<D-k>", "<S-o><Esc>")
keymap("n", "<D-h>", "i<Space><Esc>")
keymap("n", "<D-l>", "a<Space><Esc>")

keymap("n", "<S-A-j>", "o<Esc>k")
keymap("n", "<S-A-k>", "<S-o><Esc>j")
keymap("n", "<S-A-h>", "i<Space><Esc>l")
keymap("n", "<S-A-l>", "a<Space><Esc>h")

keymap({ "n", "i" }, "<A-m>", fn.toggle_mouse)

keymap("n", "<C-j>", ":m+1<CR>==")
keymap("n", "<C-k>", ":m-2<CR>==")
keymap("v", "<C-j>", ":m'>+<CR>gv=gv")
keymap("v", "<C-k>", ":m-2<CR>gv=gv")

keymap("n", "<C-Left>", function() fn.resize("-2", { vertical = true }) end)
keymap("n", "<C-Right>", function() fn.resize("+2", { vertical = true }) end)
keymap("n", "<C-Down>", function() fn.resize "-2" end)
keymap("n", "<C-Up>", function() fn.resize "+2" end)

keymap("n", "<Space>z", function()
  local name = vim.fn.bufname()
  vim.fn.setreg("+", name)
  print(name)
end)

--- Fold tags (as 'at' is also occupied by Mini.nvim)
keymap("n", "zK", "zfat")

--- Copy to clipboard selected text or the whole file.
keymap("x", "<Leader>y", '"+y')
keymap("n", "<Leader>y", ":%y+<CR>")

--- Copy highlighted text with search to the clipboard.
keymap("n", "<Space>/y", function()
  vim.cmd 'let @l = ""'
  vim.cmd "g//y L"
  vim.cmd "let @+ = @L"
  vim.notify(
    " Copied the matched lines of last searched pattern to the clipboard",
    vim.log.levels.INFO,
    { title = "evn" }
  )
end)
--- Copying non-adjacent lines to a pre-defined register.
keymap("n", "<Space>yc", fn.clear_regL)
keymap("n", "<Space>yy", fn.copy_line_to_regL)
keymap("n", "<Space>y<Space>", fn.add_newline_to_regL)
keymap("x", "<Space>y", fn.copy_selection_to_regL)
keymap("n", "<Space>y8", fn.move_regL_content_to_clipboard)
keymap("n", "<Space>yp", function() fn.paste_regL_content { after = true } end)
keymap(
  "n",
  "<Space>yP",
  function() fn.paste_regL_content { after = false } end
)

--- Paste from "0 register (last yank, unaffected by deletions)
vim.keymap.set(
  { "n", "x" },
  "<A-p>",
  '"0p',
  { desc = "Paste from yank register" }
)
vim.keymap.set(
  { "n", "x" },
  "<A-P>",
  '"0P',
  { desc = "Paste before from yank register" }
)

--- Change the terminal bg's transparency from within Vim
--- (valid only for Linux systems; maybe, just Ubuntu).
keymap("", "<A-+>", ":silent !transset -a --inc .02<CR>")
keymap("", "<A-->", ":silent !transset -a --dec .02<CR>")

--- Turn off highlighting and dismiss messages below the status bar.
keymap("n", "<Space><Space>", fn.dismiss_distractive)

--- Toggle spellcheckers.
keymap("", "<Leader>en", ":setlocal spell! spelllang=en_us<CR>") -- "!" - acts as a toggle.
keymap("", "<Leader>ru", ":setlocal spell! spelllang=ru_ru<CR>") -- "!" - acts as a toggle.

--- Toggle line numbering and signcolumn.
keymap("n", "<Leader>nu", fn.toggle_all_ancillary_elements)
keymap("n", "<Leader>nU", fn.toggle_numbers_signs)

--- Put a timestamp (Russian format).
keymap("n", "<Leader>ts", "i<C-R>=strftime('%d/%m/%y %H:%M:%S')<CR><Esc>")

--- Search for visually selected text.
keymap("v", "//", [[y/\V<C-R>=escape(@",'/\')<CR><CR>]])

--- Open file with the system standard utility.
keymap("n", "<Leader>x", ":!" .. open .. ' <C-R>=expand("<cfile>")<CR><CR>')

--- Save changes to a file.
keymap("n", "<C-s>", ":update<CR>")
--- Source the current buffer.
keymap("n", "<A-s>", ":so<CR>")

--- Break a line at the next space or at the char you searched with `f<char>`.
--- In visual selection, it is applied to all spanned lines.
keymap("n", "<Space>b<Space>", "f<Space>r<CR>")
keymap("n", "<Space>bb", "i<CR><Esc>")

keymap("x", "<Space>b<Space>", ":call SplitBySep()<CR>")
keymap("x", "<Space>bb", [[:call SplitBySep(getreg('/'))<CR>]])

--- Re-split a `\`-continuation block to fit within textwidth.
keymap("n", "<Space>b\\", fn.resplit_continuation)
keymap("x", "<Space>b\\", function()
  local l1 = vim.fn.line "v"
  local l2 = vim.fn.line "."
  if l1 > l2 then
    l1, l2 = l2, l1
  end
  fn.resplit_continuation { line1 = l1, line2 = l2 }
end)

--- Paste last yanked text in place of selected one.
keymap("v", "p", '"_dP')

--- Repeat the last colon command.
keymap("n", "<A-r>", ":@:<CR>")

--- Center cursor when moving half-page or searching (@ThePrimeagen).
keymap("n", "<C-d>", "<C-d>zz")
keymap("n", "<C-u>", "<C-u>zz")
keymap("n", "<A-n>", "nzzzv")
keymap("n", "<A-N>", "Nzzzv")

keymap("n", "[c", "[czz")
keymap("n", "]c", "]czz")

--- Open the current buffer in a new tab.
--- When it is not needed anymore, one can close it with ZZ or ZQ.
keymap("n", "<Space>t", ":tabnew %<CR>")

--- Wrap Python's <symbol> with print(f"""{<symbol>=}""")
--- 1. symbol under the cursor
--- 2. the whole line
--- 3. the visually selected text
keymap(
  "n",
  "<Space>p",
  function()
    fn.left_right_paste('yiwO<Esc>p$a=}""")<Esc>', '^iprint(f"""{<Esc>')
  end
)
keymap(
  "n",
  "<Space>P",
  function() fn.left_right_paste('$a=}""")<Esc>', '^iprint(f"""{<Esc>') end
)
keymap(
  "v",
  "<Space>p",
  function() fn.left_right_paste('yO<Esc>p$a=}""")<Esc>', '^iprint(f"""{<Esc>') end
)

--- Start gutui in FloatingTerm instance of the 'bterm' plugin.
-- keymap("n", "<Leader>g", fn.gitui)  -- I prefer neogit

--- Toggle the diff mode for two aligned buffers.
keymap("n", "<Leader>cv", misc.cmp_buffs_toggle)

--- Trim trailing whitespaces.
api.nvim_create_user_command("Trim", fn.trim, { range = "%" })

--- Remove swap files of the file opened.
api.nvim_create_user_command(
  "Rmswp",
  [[silent !rm "$XDG_STATE_HOME/nvim/swap/"*'%:t'*]],
  {}
)

--- Paste cmd's output into the current buffer.
api.nvim_create_user_command(
  "Insert", -- 'In*' is easier to complete with Tab than 'Pa*'.
  fn.paste_into_buffer,
  { nargs = "+", complete = fn.complete_lua_or_vim }
)

--- Print lua table in the cmdline window.
api.nvim_create_user_command("Print", fn.print_inspect, {
  nargs = "+",
  complete = fn.complete_lua_or_vim,
})

keymap("n", "<Leader>w", function()
  local wrap = vim.o.wrap
  vim.wo.wrap = not wrap
  vim.notify(
    " `set wrap` " .. (vim.wo.wrap and "applied" or "revoked"),
    vim.log.levels.INFO,
    { title = "evn-settings" }
  )
end, { noremap = true, silent = true })

api.nvim_create_user_command(
  "MasonReinstall",
  function() require("user.mason-reinstall").reinstall_from_logfile() end,
  {
    desc = "Reinstall Mason packages that failed to install",
  }
)

api.nvim_create_user_command(
  "MasonInstallMissing",
  function() require("user.mason-reinstall").reinstall_from_evnfile() end,
  {
    desc = "Install packages from $EVANGELIST/mason-packages.txt that aren't installed yet",
  }
)

api.nvim_create_user_command(
  "MasonForcePackage",
  function(opts)
    require("user.mason-reinstall").force_reinstall_package(opts.args)
  end,
  {
    nargs = 1,
    complete = function()
      local ok, registry = pcall(require, "mason-registry")
      return ok and registry.get_all_package_names() or {}
    end,
    desc = "Force reinstall a specific Mason package regardless of its current state",
  }
)

api.nvim_create_user_command(
  "UserPluginHealth",
  function()
    local health = require "user.health"
    local state = health.list()
    if vim.tbl_isempty(state) then
      vim.notify("No plugins are currently quarantined.", vim.log.levels.INFO)
      return
    end
    local lines = {}
    for name, info in pairs(state) do
      table.insert(
        lines,
        string.format("- %s (since %s): %s", name, info.timestamp, info.error)
      )
    end
    vim.notify(
      table.concat(lines, "\n"),
      vim.log.levels.WARN,
      { title = "Quarantined plugins" }
    )
  end,
  { desc = "List plugins quarantined by user.health after a failed load" }
)

api.nvim_create_user_command(
  "UserPluginHealthReset",
  function(opts)
    if opts.args == "" then
      vim.notify(
        "Specify a plugin name or `all`, e.g. `:UserPluginHealthReset all`.",
        vim.log.levels.WARN
      )
      return
    end
    require("user.health").reset(opts.args)
    vim.notify(
      opts.args == "all" and "Cleared all quarantined plugins."
        or string.format("Cleared quarantine for %q.", opts.args),
      vim.log.levels.INFO
    )
  end,
  {
    nargs = 1,
    complete = function()
      local names = vim.tbl_keys(require("user.health").list())
      table.insert(names, "all")
      return names
    end,
    desc = "Clear a plugin's quarantine (name, or `all`) so it loads again",
  }
)

--- Remove entry from quickfix list with dd.
api.nvim_create_autocmd("FileType", {
  pattern = "qf",
  callback = function(ev)
    vim.keymap.set("n", "dd", function()
      local qflist = vim.fn.getqflist()
      local lnum = vim.fn.line "."
      table.remove(qflist, lnum)
      vim.fn.setqflist(qflist, "r")
      local new_lnum = math.min(lnum, #qflist)
      if new_lnum > 0 then
        api.nvim_win_set_cursor(0, { new_lnum, 0 })
      end
    end, { buffer = ev.buf })
  end,
})
