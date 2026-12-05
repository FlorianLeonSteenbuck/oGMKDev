-- Copyright 2012-2015 The Howl Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

{:app, :breadcrumbs, :Buffer, :command, :config, :bindings, :bundle, :signal, :mode} = howl
{:ActionBuffer, :JournalBuffer, :ProcessBuffer, :ProcessListBuffer, :BufferPopup, :StyledText} = howl.ui
{:Process} = howl.io

serpent = require 'serpent'

get_buffer_dir = (buffer) ->
  return unless buffer
  buffer.file and buffer.file.parent or buffer.directory

command.register
  name: 'quit',
  description: 'Quit the application'
  handler: -> howl.app\quit!

command.alias 'quit', 'q'

command.register
  name: 'save-and-quit',
  description: 'Save modified buffers and quit the application'
  handler: ->
    with howl.app
      \quit! if \save_all!

command.alias 'save-and-quit', 'wq'

command.register
  name: 'quit-without-save',
  description: 'Quit the application, disregarding any modified buffers'
  handler: -> howl.app\quit true

command.alias 'quit-without-save', 'q!'

command.register
  name: 'new-buffer',
  description: 'Opens a new buffer'
  handler: ->
    breadcrumbs.drop!
    app.editor.buffer = howl.app\new_buffer!

command.register
  name: 'buffer-reload',
  description: 'Reload the current buffer from file, discarding its unsaved changes'
  handler: ->
    buffer = app.editor.buffer
    buffer\reload true
    log.info "Buffer reloaded from file"

command.register
  name: 'switch-to-last-hidden-buffer',
  description: 'Switch to the last active hidden buffer'
  handler: ->
    for buffer in *howl.app.buffers
      if not buffer.showing
        breadcrumbs.drop!
        app.editor.buffer = buffer
        return

    _G.log.error 'No hidden buffer found'

command.register
  name: 'describe-key',
  description: 'Show information for a key'
  handler: ->
    buffer = ActionBuffer!
    buffer.title = 'Key watcher'
    buffer\append 'Press any key to show information for it (press escape to quit)..\n\n', 'string'
    editor = howl.app\add_buffer buffer
    editor.cursor\eof!

    bindings.capture (event, source, translations) ->
      buffer.lines\delete 3, #buffer.lines
      buffer\append 'Key translations (usable from bindings):\n', 'comment'
      buffer\append serpent.block translations, comment: false
      buffer\append '\n\nKey event:\n', 'comment'
      buffer\append serpent.block event, comment: false
      bound_commands = {}
      for t in *translations
        cmd = bindings.action_for t
        cmd = '<function>' if typeof(cmd) == 'function'
        bound_commands[t] = cmd
      buffer\append '\n\nBound command:\n', 'comment'
      buffer\append serpent.block bound_commands, comment: false

      if event.key_name == 'escape'
        buffer.lines[1] = '(Snooping done, close this buffer at your leisure)'
        buffer\style 1, #buffer, 'comment'
      else
        return false

command.register
  name: 'describe-signal',
  description: 'Describe a given signal, as in "describe-signal buffer-saved"'
  input: (opts) -> opts.text unless opts.text.is_empty
  handler: (signal_name) ->
    def = signal.all[signal_name]
    error "Unknown signal '#{signal_name}'" unless def
    buffer = with ActionBuffer!
      .title = "Signal: #{signal_name}"
      \append "#{def.description}\n\n"
      \append "Parameters:"

    params = def.parameters
    if not params
      buffer\append "None"
    else
      buffer\append '\n\n'
      buffer\append StyledText.for_table [ { name, desc } for name, desc in pairs params ], {
        { header: 'Name', style: 'string'},
        { header: 'Description', style: 'comment' }
      }

    buffer.read_only = true
    howl.app\add_buffer buffer

command.register
  name: 'bundle-unload'
  description: 'Unload a specified bundle, as in "bundle-unload git"'
  input: (opts) -> opts.text unless opts.text.is_empty
  handler: (name) ->
    log.info "Unloading bundle '#{name}'.."
    bundle.unload name
    log.info "Unloaded bundle '#{name}'"

command.register
  name: 'bundle-load'
  description: 'Load a specified, currently unloaded, bundle, as in "bundle-load git"'
  input: (opts) -> opts.text unless opts.text.is_empty
  handler: (name) ->
    log.info "Loading bundle '#{name}'.."
    bundle.load_by_name name
    log.info "Loaded bundle '#{name}'"

command.register
  name: 'bundle-reload'
  description: 'Reload a specified bundle, as in "bundle-reload git"'
  input: (opts) -> opts.text unless opts.text.is_empty
  handler: (name) ->
    log.info "Reloading bundle '#{name}'.."
    bundle.unload name if _G.bundles[name]
    bundle.load_by_name name
    log.info "Reloaded bundle '#{name}'"

command.register
  name: 'bundle-reload-current'
  description: 'Reload the last active bundle (with files open)'
  handler: ->
    for buffer in *app.buffers
      bundle_name = buffer.file and bundle.from_file(buffer.file) or nil
      if bundle_name
        command.bundle_reload bundle_name
        return

    log.warn 'Could not find any currently active bundle to reload'

command.register
  name: 'navigate-back'
  description: 'Goes back to the last location recorded'
  handler: ->
    if breadcrumbs.previous
      breadcrumbs.go_back!
      log.info "navigate: now at #{breadcrumbs.location} of #{#breadcrumbs.trail}"
    else
      log.info "No previous location recorded"

command.register
  name: 'navigate-forward'
  description: 'Goes to the next location recorced'
  handler: ->
    if breadcrumbs.next
      breadcrumbs.go_forward!
      log.info "navigate: now at #{breadcrumbs.location} of #{#breadcrumbs.trail}"
    else
      log.info "No next location recorded"

command.register
  name: 'open-journal'
  description: 'Opens the Howl log journal'
  handler: ->
    app\add_buffer JournalBuffer!
    app.editor.cursor\eof!

command.register
  name: 'process-list'
  description: 'Shows the running long-lived processes, such as language servers'
  handler: ->
    if #Process.long_lived! == 0
      log.info 'No long-lived processes running'
      return

    for buffer in *app.buffers
      if typeof(buffer) == 'ProcessListBuffer'
        buffer\refresh!
        app.editor.buffer = buffer
        return

    buffer = ProcessListBuffer!
    app\add_buffer buffer
    app.editor.cursor.line = 2

-----------------------------------------------------------------------
-- Howl eval commands
-----------------------------------------------------------------------

do_howl_eval = (load_f, mode_name, transform_f) ->
  editor = app.editor
  text = editor.selection.empty and editor.current_line.text or editor.selection.text
  text = transform_f and transform_f(text) or text

  f = assert load_f text
  ret = { pcall f }
  if ret[1]
    out = ''
    for i = 2, #ret
      out ..= "\n#{serpent.block ret[i], comment: false}"

    if editor.popup
      log.info "(Eval) => #{ret[2]}"
    else
      buf = Buffer mode.by_name mode_name
      buf.text = "-- Howl eval (#{mode_name}) =>#{out}"
      editor\show_popup BufferPopup buf, scrollable: true
    howl.clipboard.push out
  else
    log.error "(ERROR) => #{ret[2]}"

command.register
  name: 'howl-lua-eval'
  description: 'Eval the current line or selection as Lua and copy result to clipboard'
  handler: ->
    do_howl_eval load, 'lua', (text) ->
      unless text\match 'return%s'
        text = if text\find '\n'
          text\gsub "\n([^\n]+)$", "\n  return %1"
        else
          "return #{text}"
      text

command.register
  name: 'howl-moon-eval'
  description: 'Eval the current line or selection as Moonscript and copy result to clipboard'
  handler: ->
    moonscript = require('moonscript')
    transform = (text) ->
      initial_indent = text\match '^([ \t]*)%S'
      if initial_indent -- remove the initial indent from all lines if any
        lines = [l\gsub("^#{initial_indent}", '') for l in text\gmatch('[^\n]+')]
        text = table.concat lines, '\n'

      moonscript.loadstring text

    do_howl_eval transform, 'moonscript'

command.register
  name: 'howl-moon-print'
  description: 'Compile and show the Lua for the current buffer or selection'
  handler: ->
    moonscript = require('moonscript.base')
    editor = app.editor
    buffer = editor.buffer
    title = "#{buffer.title} (compiled to Lua)"
    text = buffer.text

    unless editor.selection.empty
      title = "#{buffer.title} (Lua - from selection)"
      text = editor.selection.text

    lua, err = moonscript.to_lua text
    local buf
    if not lua
      buf = ActionBuffer!
      buf\append howl.ui.markup.howl "<error>#{err}</error>"
    else
      buf = Buffer mode.by_name 'lua'
      buf.text = lua

    buf.title = title
    buf.modified = false

    if #buf.lines > 20
      breadcrumbs.drop!
      editor.buffer = buf
    else
      buf\insert "-- #{title}\n", 1
      popup = BufferPopup buf, scrollable: true
      editor\show_popup popup, position: 'center'

-----------------------------------------------------------------------
-- Launch commands
-----------------------------------------------------------------------

launch_cmd = (working_directory, cmd, env) ->
  shell = howl.sys.env.SHELL or '/bin/sh'
  p = Process {
    :cmd,
    :shell,
    :env,
    read_stdout: true,
    read_stderr: true,
    working_directory: working_directory,
    long_lived: true
  }

  breadcrumbs.drop!
  buffer = ProcessBuffer p
  editor = app\add_buffer buffer
  editor.cursor\eof!
  buffer\pump!

command.register
  name: 'exec',
  description: 'Run an external command, as in "exec ls -l", in the folder of the current buffer'
  input: (opts) ->
    return if opts.text.is_empty
    dir = get_buffer_dir(howl.app.editor.buffer) or howl.io.File.home_dir
    {cmd: opts.text, working_directory: dir}
  handler: (args) -> launch_cmd args.working_directory, args.cmd

command.register
  name: 'save-config'
  description: 'Save the current configuration'
  handler: ->
    config.save_config!
    log.info 'Configuration saved'
