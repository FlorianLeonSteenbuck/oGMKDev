-- Copyright 2012-2015 The Howl Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

{:app, :command, :mode, :Buffer} = howl
{:File} = howl.io


show_diff_buffer = (title, contents) ->
  buffer = Buffer mode.by_name 'diff'
  buffer.text = contents
  buffer.title = "* Diff: #{title} *"
  buffer.modified = false
  buffer.can_undo = false
  app\add_buffer buffer

-- a folder that is missing is made (Howl asks nothing: it has no command line)
auto_mkdir = (directory) ->
  return true if directory.exists
  directory\mkdir_p!
  directory.exists

command.register
  name: 'open',
  description: 'Open a file, as in "open ~/notes.txt" (a relative path is taken from the folder of the current buffer)'
  input: (opts) ->
    path = opts.text
    return if not path or path.is_empty
    buffer = app.editor and app.editor.buffer
    file = File path
    if not path\match('^[/~]') and not file.exists
      base = buffer and buffer.file and buffer.file.parent or buffer and buffer.directory
      file = base / path if base
    file

  handler: (file) -> app\open_file file

command.alias 'open', 'e'


save_buffer = (buffer) ->
  unless auto_mkdir buffer.file.parent
    log.error "Parent directory of #{buffer.file} cannot be made: buffer not saved"
    return

  buffer\save!
  log.info ("%s: %d lines, %d bytes written")\format buffer.file.basename,
    #buffer.lines, #buffer

command.register
  name: 'save',
  description: 'Save the current buffer to file'
  handler: ->
    buffer = app.editor.buffer
    if not buffer.file
      log.warn "The buffer has no file yet: Save As names it"
      return

    -- Howl asks nothing: a file that changed on disk is not overwritten (save-overwrite does that, the frame asks first)
    if buffer.modified_on_disk
      log.warn "'#{buffer.file.basename}' has changed on disk: not saved"
      return

    save_buffer buffer

command.alias 'save', 'w'

command.register
  name: 'save-overwrite',
  description: 'Save the current buffer to file, also when the file has changed on disk'
  handler: ->
    buffer = app.editor.buffer
    if not buffer.file
      log.warn "The buffer has no file yet: Save As names it"
      return

    save_buffer buffer

command.register
  name: 'save-as',
  description: 'Save the current buffer to the given file: the frame names it, Howl shows no prompt'
  handler: (file) ->
    unless file
      log.warn "Save As needs a file name"
      return

    unless auto_mkdir file.parent
      log.error "Parent directory of #{file} cannot be made: buffer not saved"
      return

    buffer = app.editor.buffer
    buffer\save_as file
    buffer.mode = mode.for_file file
    log.info ("%s: %d lines, %d bytes written")\format buffer.file.basename,
      #buffer.lines, #buffer

command.register
  name: 'buffer-close',
  description: 'Close the current buffer'
  handler: ->
    buffer = app.editor.buffer
    app\close_buffer buffer

command.alias 'buffer-close', 'close'



command.register
  name: 'diff-buffer-against-saved',
  description: 'Show a diff against the saved file for the current buffer'
  handler: ->
    buffer = app.editor.buffer
    unless buffer.file
      log.error "No file associated with buffer '#{buffer}'"
      return

    File.with_tmpfile (file) ->
      file.contents = buffer.text
      pipe = assert io.popen "diff -u #{buffer.file} #{file}"
      diff = assert pipe\read '*a'
      pipe\close!
      if diff and not diff.is_blank
        show_diff_buffer "Compared to disk: #{buffer.file.basename}", diff
      else
        log.info "No unsaved modifications found for #{buffer.file.basename}"
