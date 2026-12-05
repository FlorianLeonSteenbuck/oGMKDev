-- Copyright 2012-2018 The Howl Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

-- ogmkdev: Howl has no command line here (no prompt at the bottom, no list of commands to pick from), so a command is
-- never asked for. It is run by its name, followed by the text it needs, as in "cursor-goto-line 42": a command that
-- takes input has an `input` function, which turns that text into the arguments of its handler (it returns nothing to
-- refuse the text), and a command without one takes no text.

{:dispatch} = howl

append = table.insert

commands = {}
accessible_names = {}

resolve_command = (name) ->
  -- return a command definition for a command name or an alias
  def = commands[name]
  def = commands[def.alias_for] if def and def.alias_for -- alias
  def

accessible_name = (name) ->
  name\lower!\gsub '[%s%p]+', '_'

parse_cmd = (text) ->
  cmd_name, rest = text\match '^%s*([^%s]+)%s+(.*)$'
  return resolve_command(cmd_name), cmd_name, rest if cmd_name

register = (cmd_def) ->
  for field in *{'name', 'description'}
    error 'Missing field for command: "' .. field .. '"' if not cmd_def[field]

  if not cmd_def.handler
    error 'Command "handler" required for ' .. cmd_def.name

  cmd_def = moon.copy cmd_def
  commands[cmd_def.name] = cmd_def
  sane_name = accessible_name cmd_def.name
  accessible_names[sane_name] = cmd_def if sane_name != cmd_def.name

unregister = (name) ->
  cmd = commands[name]
  return if not cmd
  commands[name] = nil

  aliases = {}
  for cmd_name, def in pairs commands
    append aliases, cmd_name if def.alias_for == name

  commands[alias] = nil for alias in *aliases
  sane_name = accessible_name name
  accessible_names[sane_name] = nil if sane_name != name

alias = (target, name, opts = {}) ->
  error 'Target ' .. target .. ' does not exist' if not commands[target]
  def = moon.copy opts
  def.alias_for = target
  commands[name] = def

get = (name) -> commands[name]

names = -> [name for name in pairs commands]

ensure_command_can_run = (cmd) ->
  unless howl.app.window
    error "Cannot run command '#{cmd}', application not initialized. Try using the 'app-ready' signal.", 3

launch_cmd = (cmd, args) ->
  dispatch.launch ->
    ok, err = pcall cmd.handler, table.unpack args
    if not ok
      print "command err: #{err}"
      log.error err

run = (cmd_text=nil) ->
  -- run a command string: the name of a command, then the text it takes (if it takes any)
  ensure_command_can_run cmd_text
  cmd_text or= ''

  cmd, cmd_name, rest = parse_cmd cmd_text
  unless cmd
    cmd, cmd_name, rest = resolve_command(cmd_text), cmd_text, ''

  unless cmd
    log.error "No such command: '#{cmd_text\match('^%s*(%S*)') or ''}'"
    return

  rest or= ''

  if cmd.input
    -- the input function turns the text into the arguments of the handler; nothing means it refused the text
    inputs = table.pack cmd.input text: rest
    return if inputs[1] == nil
    cmd.handler table.unpack inputs, 1, inputs.n
  else
    unless rest.is_empty
      log.error "Command '#{cmd_name}' takes no input"
      return
    cmd.handler!

return setmetatable {:register, :unregister, :alias, :run, :names, :get}, {
  __index: (key) =>
    command = commands[key] or accessible_names[key]
    return unless command
    ensure_command_can_run command.name
    (...) -> launch_cmd command, table.pack ...
}
