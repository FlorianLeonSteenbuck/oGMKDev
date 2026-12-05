-- Copyright 2012-2015 The Howl Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

{:activities, :app, :command} = howl
{:Process} = howl.io

-- Searches take their text from the text of the command, as in "buffer-search-forward foo" (Howl has no command line to
-- type it into, and the frame builds no search bar: a script or a key map gives the text). The word searches use the word at
-- the cursor without text.
word_to_search = (opts) ->
  return opts.text unless opts.text.is_empty
  word = app.editor.current_context.word.text
  word unless word.is_empty

command.register
  name: 'buffer-search-forward',
  description: 'Jump to the next match of a text, as in "buffer-search-forward foo"'
  input: (opts) -> opts.text unless opts.text.is_empty
  handler: (text) ->
    searcher = app.editor.searcher
    searcher\forward_to text
    searcher\commit!

command.register
  name: 'buffer-search-backward',
  description: 'Jump to the previous match of a text, as in "buffer-search-backward foo"'
  input: (opts) -> opts.text unless opts.text.is_empty
  handler: (text) ->
    searcher = app.editor.searcher
    searcher\backward_to text
    searcher\commit!

command.register
  name: 'buffer-search-word-forward',
  description: 'Jump to the next occurence of the word at the cursor (or of the given word)'
  input: word_to_search
  handler: (word) ->
    searcher = app.editor.searcher
    searcher\forward_to word, 'word', false
    searcher\commit!

command.register
  name: 'buffer-search-word-backward',
  description: 'Jump to the previous occurence of the word at the cursor (or of the given word)'
  input: word_to_search
  handler: (word) ->
    searcher = app.editor.searcher
    searcher\backward_to word, 'word', false
    searcher\commit!

command.register
  name: 'buffer-repeat-search',
  description: 'Repeat the last search'
  handler: -> app.editor.searcher\repeat_last!

command.register
  name: 'buffer-mode',
  description: 'Set a specified mode for the current buffer, as in "buffer-mode python"'
  input: (opts) ->
    return if opts.text.is_empty
    selected_mode = howl.mode.by_name opts.text
    log.error "No such mode: #{opts.text}" unless selected_mode
    selected_mode

  handler: (selected_mode) ->
    buffer = app.editor.buffer
    buffer.mode = selected_mode
    log.info "Forced mode '#{selected_mode.name}' for buffer '#{buffer}'"

command.register
  name: 'cursor-goto-line'
  description: 'Go to the specified line (and column), as in "cursor-goto-line 42" or "cursor-goto-line 42:7"'
  input: (opts) ->
    line, column = opts.text\match '^%s*(%d+)%s*[:,]?%s*(%d*)%s*$'
    return unless line
    tonumber(line), tonumber(column) or 1

  handler: (line_no, column = 1) ->
    editor = app.editor
    line_no = math.max 1, math.min(line_no, #editor.buffer.lines)
    editor.cursor\move_to line: line_no, column: column

command.register
  name: 'cursor-goto-brace'
  description: 'Go to the brace matching the current brace, if any'
  handler: ->
    app.editor.cursor\goto_matching_brace!

command.register
  name: 'editor-replace-exec'
  description: 'Replace selection with output of selection fed into external command, as in "editor-replace-exec sort -u"'
  input: (opts) ->
    return if opts.text.is_empty
    buffer = app.editor.buffer
    working_directory = buffer.file and buffer.file.parent or buffer.directory or howl.io.File.home_dir
    return app.editor.active_chunk, working_directory, opts.text

  handler: (chunk, working_directory, cmd) ->
    process = Process.open_pipe cmd, :working_directory, stdin: chunk.text
    out, err = activities.run_process {title: 'Running filter'}, process
    if process.successful
      chunk.text = out
      log.info "Replaced with output of '#{cmd}'"
    else
      log.error "Failed to run #{cmd}: #{err or 'Unknown'}"

command.register
  name: 'editor-move-lines-up'
  description: 'Move current or selected lines up by one line'
  handler: ->
    editor = howl.app.editor
    buffer = editor.buffer
    lines = editor.active_lines
    first = lines[1].nr
    last = lines[#lines].nr
    return unless first > 1

    nr = first - 1
    text = buffer.lines[nr].text

    buffer\as_one_undo ->
      editor\with_selection_preserved ->
        buffer.lines\delete nr, nr
        editor\with_position_restored ->
          buffer.lines\insert last, text

command.register
  name: 'editor-move-lines-down'
  description: 'Move current or selected lines down by one line'
  handler: ->
    editor = howl.app.editor
    buffer = editor.buffer
    lines = editor.active_lines
    first = lines[1].nr
    last = lines[#lines].nr
    return unless last < #buffer.lines

    nr = last + 1
    text = buffer.lines[nr].text

    buffer\as_one_undo ->
      editor\with_selection_preserved ->
        buffer.lines\delete nr, nr
        buffer.lines\insert first, text

command.register
  name: 'editor-move-text-right'
  description: 'Move selected text or current character right by one character'
  handler: ->
    editor = howl.app.editor
    buffer = editor.buffer
    start_pos, end_pos = editor.selection\range!
    unless start_pos
      start_pos = editor.cursor.pos
      end_pos = start_pos + 1

    return unless end_pos <= #buffer

    buffer\as_one_undo ->
      editor\with_selection_preserved ->
        text = buffer\chunk(end_pos, end_pos).text
        buffer\delete end_pos, end_pos
        buffer\insert text, start_pos

command.register
  name: 'editor-move-text-left'
  description: 'Move selected text or current character left by one character'
  handler: ->
    editor = howl.app.editor
    buffer = editor.buffer
    start_pos, end_pos = editor.selection\range!
    unless start_pos
      start_pos = editor.cursor.pos
      end_pos = start_pos + 1

    return unless start_pos > 1

    buffer\as_one_undo ->
      editor\with_selection_preserved ->
        text = buffer\chunk(start_pos - 1, start_pos - 1).text
        buffer\insert text, end_pos
        buffer\delete start_pos - 1, start_pos - 1

command.register
  name: 'editor-newline-above'
  description: 'Add a new line above the current line'
  handler: ->
    editor = howl.app.editor
    buffer = editor.buffer
    cursor = editor.cursor

    buffer\as_one_undo ->
      cursor\home!
      editor\newline!
      cursor\up!
      editor\indent!

command.register
  name: 'editor-newline-below'
  description: 'Add a new line below the current line'
  handler: ->
    editor = howl.app.editor
    buffer = editor.buffer
    cursor = editor.cursor

    buffer\as_one_undo ->
      cursor\line_end!
      editor\newline!
