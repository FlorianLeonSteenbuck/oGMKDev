-- Copyright 2012-2024 The Howl Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

{:Window, :Editor, :theme} = howl.ui
{:Buffer, :Settings, :mode, :breadcrumbs, :bundle, :bindings, :keymap, :signal, :timer, :clipboard, :config} = howl
{:File, :Process} = howl.io
{:PropertyObject} = howl.util.moon
Gtk = require 'ljglibs.gtk'
callbacks = require 'ljglibs.callbacks'
{:get_monotonic_time} = require 'ljglibs.glib'
{:C} = require('ffi')
bit = require 'bit'

append = table.insert
coro_create, coro_status = coroutine.create, coroutine.status

non_idle_dispatches = {
  '^signal motion%-',
  '^signal key%-pressed',
  '^signal pressed',
}

is_idle_dispatch = (desc) ->
  for p in *non_idle_dispatches
    return false if desc\find(p) != nil
  true

last_activity = get_monotonic_time!

dispatcher = (f, description, ...) ->
  unless is_idle_dispatch(description)
    last_activity = get_monotonic_time!

  co = coro_create (...) -> f ...
  status, ret = coroutine.resume co, ...

  if status
    if coro_status(co) == 'dead'
      return ret
  else
    error ret, 2

  false

sort_buffers = (buffers, current_buffer=nil) ->
  table.sort buffers, (a, b) ->
    if current_buffer == a return true
    if current_buffer == b return false
    return true if a.showing and not b.showing
    return false if b.showing and not a.showing
    -- if none of the buffers are showing, we compare the last shown time
    unless a.showing
      ls_a = a.last_shown or 0
      ls_b = b.last_shown or 0
      return ls_a > ls_b if ls_a != ls_b
    a.title < b.title

parse_path_args = (paths, cwd=nil) ->
  files = {}
  hints = {}

  for path in *paths
    local file
    line, col = 1, 1

    e_path, s_line, s_col = path\match '^(.+):(%d+):(%d+)$'
    if e_path
      file = e_path
      line = tonumber s_line
      col = s_col
    else
      e_path, s_line = path\match '^(.+):(%d+)$'
      if e_path
        file = e_path
        line = tonumber s_line
      else
        file = path

    files[#files + 1] = File(file, cwd).gfile
    hints[#hints + 1] = "#{line}:#{col}"

  files, hints

class Application extends PropertyObject
  title: 'Howl'

  new: (@root_dir, @args) =>
    @windows = {}
    @_editors = {}
    @_buffers = {}
    @_recently_closed = {}
    bundle.dirs = { @root_dir / 'bundles' }
    @_load_base!
    bindings.push keymap
    @window = nil
    @editor = nil

    callbacks.configure {
      :dispatcher,
      on_error: (e) ->
        _G.log.error e
    }

    signal.connect 'log-entry-appended', (entry) ->
      level = entry.level
      message = entry.message
      return if level == 'traceback'

      if @window and @window.visible
        essentials = entry.essentials

        status = @window.status
        status[level] status, essentials
      elseif not @args.spec
        print message

    super!

  @property idle: get: =>
    tonumber(get_monotonic_time! - last_activity) / 1000 / 1000

  @property buffers: get: =>
    buffers = { table.unpack @_buffers }
    sort_buffers buffers, (@editor and @editor.buffer)
    buffers

  @property recently_closed: get: => moon.copy @_recently_closed

  @property editors: get: => @_editors

  @property next_buffer: get: =>
    return @new_buffer! if #@_buffers == 0

    sort_buffers @_buffers
    hidden_buffers = [b for b in *@_buffers when not b.showing]
    return #hidden_buffers > 0 and hidden_buffers[1] or @_buffers[1]

  -- Howl's editor as a widget of a GTK program that runs its own main loop (src/embed.c):
  -- the window Howl creates for the editor is hidden and its content moves into `container`
  embed: (container, file) =>
    @g_app = Gtk.Application 'org.ogmkdev.howl-embedded', Gtk.Application.NON_UNIQUE
    @g_app\register!
    files = if file and file != '' then {file} else {}
    @_load files, {}
    @_move_content @window, container
    -- the editor each container of the frame shows, so that the frame can close or focus it
    @_embedded = {}
    @_embedded[container] = {window: @window, editor: @editor}
    -- an editor that is released leaves the list of editors and stops being the focused one
    howl.signal.connect 'editor-released', (args) ->
      @_editors = [e for e in *@_editors when e != args.editor]
      @editor = @_editors[#@_editors] if @editor == args.editor
    -- further editors of the same process (src/embed.c calls this for every later container)
    _G.HOWL_EMBED_ADD = (more_container, more_file) -> @embed_window more_container, more_file
    -- releases the editor that a container of the frame shows (src/embed.c howl_close); the window of
    -- that editor is no longer the one that new editors go to
    _G.HOWL_EMBED_CLOSE = (box) ->
      entry = @_embedded[box]
      return unless entry
      @_embedded[box] = nil
      entry.window\remove_view entry.editor if entry.editor
      if @window == entry.window
        for _, other in pairs @_embedded
          @window = other.window
          break
    -- gives the keyboard focus to the editor that a container of the frame shows (src/embed.c howl_focus)
    -- gives the keyboard focus to the editor shown in `box` and makes it the current editor: the focus of the
    -- embedding window does not reach Howl through the hidden window the editor was created in (src/embed.c)
    _G.HOWL_EMBED_FOCUS = (box) ->
      entry = @_embedded[box]
      if entry and entry.editor
        entry.editor\grab_focus!
        @editor = entry.editor
    -- opens a file (line and column 0 for none) in the editor that has the focus (src/embed.c)
    _G.HOWL_EMBED_OPEN = (path, line, column) ->
      loc = file: File(path)
      loc.line_nr = line if line and line > 0
      loc.column = column if column and column > 0
      @open loc, (@editor)
      -- the line is shown: folds that hide it open (src/embed.c howl_open)
      editor = @editor
      if editor and line and line > 0 and editor.buffer.file == File(path)
        editor\reveal_line line
        -- the column of a definition or a search hit (1-based, clamped to the line)
        if column and column > 0
          text_line = editor.buffer.lines[line]
          editor.cursor.column = math.min column, text_line.size + 1 if text_line
    -- saves the text of the editor that has the focus to `path`, which becomes the file of that editor. No prompt is
    -- shown: the frame names the file in its Save As dialog (src/embed.c howl_save_as)
    _G.HOWL_EMBED_SAVE_AS = (path) ->
      editor = @editor
      error 'no editor has the focus' unless editor
      file = File(path)
      editor.buffer\save_as file
      editor.buffer.mode = mode.for_file file
    -- runs a Howl command, e.g. "save" (src/embed.c howl_command)
    _G.HOWL_EMBED_COMMAND = (name) -> howl.timer.asap -> howl.command.run name
    -- "path<TAB>line:column<TAB>mode<TAB>modified" of the editor that has the focus (src/embed.c howl_status)
    -- registers a Howl theme file under a name and selects it (src/embed.c howl_theme)
    _G.HOWL_EMBED_THEME = (name, path) ->
      howl.ui.theme.register name, File(path)
      howl.config.theme = name

    -- error hints of a file: wavy underlines with the message as tooltip at the line, from the
    -- frame's diagnostics (src/embed.c howl_inspect). Rows: "line<TAB>start<TAB>end<TAB>type<TAB>message"
    inspection_api = require 'howl.inspect'
    syntax_spans = require 'howl.syntax_spans'
    highlight = howl.ui.highlight
    highlight.define_default 'hint',
      type: highlight.WAVY_UNDERLINE
      foreground: '#8a8a8a'
      line_width: 1
      line_type: 'solid'

    -- the styles of the TODO words: one highlight per kind, the standard one (todo) and one for each keyword with a style
    -- of its own (todo-fixme and so on, see todos.mark_kind). The frame sends them (HOWL_EMBED_TODO_STYLES): a background
    -- and a text colour, and bold, italic, underline or strikethrough text; the message is the tooltip
    todo_style = (kind, text, background, bold, italic, underline, strike) ->
      highlight.define kind,
        type: highlight.RECTANGLE
        background: background
        foreground: background
        text_color: text
        height: 'text'
        bold: bold
        italic: italic
        underline: underline
        strike_through: strike
        line_width: 1
        line_type: 'solid'
    todo_style 'todo', '#1E1B26', '#F7D774', true, false, false, false

    _G.HOWL_EMBED_INSPECT = (path, rows) ->
      buffer = @_buffer_for_file File(path)
      return unless buffer
      items = {}
      for row in rows\gmatch '[^\n]+'
        line_nr, start_col, end_col, kind, message = row\match '^(%d+)\t(%d+)\t(%d+)\t(%a+)\t(.*)$'
        if line_nr
          items[#items + 1] = {
            line: tonumber(line_nr)
            start_col: tonumber(start_col)
            end_col: tonumber(end_col)
            type: kind
            :message
          }
      inspection_api.publish buffer, 'ogmkdev', items

    -- the TODO words of a file: a source of their own, so the error hints stay as the frame sent them (src/embed.c,
    -- howl_todos). Rows as for HOWL_EMBED_INSPECT; the type is the kind of the word (todo, todo-fixme...), the name of
    -- its highlight among the styles (HOWL_EMBED_TODO_STYLES)
    _G.HOWL_EMBED_TODOS = (path, rows) ->
      buffer = @_buffer_for_file File(path)
      return unless buffer
      items = {}
      for row in rows\gmatch '[^\n]+'
        line_nr, start_col, end_col, kind, message = row\match '^(%d+)\t(%d+)\t(%d+)\t([%w_%-]+)\t(.*)$'
        if line_nr
          items[#items + 1] = {
            line: tonumber(line_nr)
            start_col: tonumber(start_col)
            end_col: tonumber(end_col)
            type: kind
            :message
          }
      inspection_api.publish buffer, 'ogmkdev-todo', items

    -- the syntax colours of a file from the frame's Python tokenizers (src/embed.c howl_syntax): rows as in
    -- howl.syntax_spans, in the byte offsets of the buffer. They go to the buffers that show the file in the mode the
    -- frame tokenized, so a buffer that changed its mode keeps its colours until the frame sends the spans of that mode
    _G.HOWL_EMBED_SYNTAX = (path, mode_name, rows) ->
      file = File(path)
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file and buffer.mode and buffer.mode.name == mode_name
        -- a list of its own for every buffer: the spans move with the edits of that buffer
        buffer.syntax_spans = syntax_spans.parse_rows rows
        buffer\restyle!

    -- the style name at a byte offset (1-based) of the buffer that shows a file, nil when there is none; the styling is
    -- made up to that offset first (src/embed.c howl_style_at, used by the frame's tests)
    _G.HOWL_EMBED_STYLE_AT = (path, offset) ->
      file = File(path)
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        return nil unless offset >= 1 and offset <= #buffer.text
        buffer._buffer\ensure_styled_to pos: offset
        return buffer._buffer.styling\at offset
      nil

    -- functions the frame calls by name (src/embed.c howl_call): one string argument, one string result
    api = {}
    _G.HOWL_EMBED_API = api

    -- whether the file of a buffer has changed on disk since the buffer read or saved it: "1" or "0", "" when no editor
    -- shows the file. Howl does not overwrite such a file (it has no prompt to ask in): the frame asks, then saves with
    -- the command save-overwrite
    api.modified_on_disk = (path) ->
      file = File(path)
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        return buffer.modified_on_disk and '1' or '0'
      ''

    -- the frame renamed or moved a file or a folder on the disk: the buffers of that file, or of the files below that folder,
    -- belong to the new path from now on, with their text (also the part that is not saved), their undo history, their marks
    -- and their cursors as they are. Their mode is the one of the new name. The argument is "old<TAB>new", each path with the
    -- backslashes, line breaks and tabs written as \\, \n and \t (as the rows of HOWL_EMBED_TEMPLATES); the result is the number
    -- of buffers that moved, as a string ("" when the argument is not understood)
    unescaped = {n: '\n', t: '\t'}
    unescape = (text) ->
      result = text\gsub '\\(.)', (char) -> unescaped[char] or char
      result

    api.rename_file = (argument) ->
      old, new = argument\match '^([^\t]*)\t(.*)$'
      return '' unless old and new
      old_path, new_path = File(unescape old).path, File(unescape new).path
      count = 0
      for buffer in *@buffers
        path = buffer.file and buffer.file.path
        continue unless path
        target = if path == old_path
          new_path
        elseif path\sub(1, #old_path + 1) == old_path .. '/'
          new_path .. path\sub(#old_path + 1)
        continue unless target
        file = File target
        buffer\_associate_with_file file
        buffer.mode = mode.for_file file
        count += 1
      tostring count

    -- the view of the editor that shows a file, tab separated: the first and the last visible line, the last byte that
    -- is styled, the number of lines, the last byte of the last visible line (the styling is not made first), 1 when the
    -- buffer has a lexer, and the number of syntax spans of the frame (-1 before they came)
    api.view_state = (path) ->
      file = File(path)
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file and ed.view
        view = ed.view
        last = buffer._buffer\get_line view.last_visible_line
        return table.concat {
          view.first_visible_line, view.last_visible_line, buffer._buffer.styling.last_pos_styled,
          buffer._buffer.nr_lines, last and last.end_offset or 0, buffer._buffer.lexer and 1 or 0,
          buffer.syntax_spans and #buffer.syntax_spans or -1
        }, '\t'
      ''

    -- the code templates in the editor that shows a file, tab separated: the trigger of the template that is selected in the
    -- popup of the templates ('' without such a popup), the text of its preview box, the stop of the places that the cursor is
    -- at and the number of stops (0 and 0 without a session of places), and then the text of each place of that stop. Texts
    -- have a backslash, a line break and a tab written as \\, \n and \t, as in the rows of HOWL_EMBED_TEMPLATES
    api.template_state = (path) ->
      file = File(path)
      escapes = {'\\': '\\\\', '\n': '\\n', '\t': '\\t'}
      escape = (text) -> (text\gsub '[\\\n\t]', escapes)
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        popup = ed.popup
        selected = popup and typeof(popup) == 'TemplatePopup' and popup.selected
        session = ed.template_session
        fields = {
          selected and selected.trigger or '',
          selected and escape(popup.preview_text) or '',
          session and session.current or 0,
          session and #session.stops or 0,
        }
        if session
          for text in *session\texts!
            fields[#fields + 1] = escape text
        return table.concat fields, '\t'
      ''

    -- the completion popup of the editor that shows a file, tab separated: 1 when it is showing and 0 when it is not, the
    -- text of the completion that is selected, and then the text and the description (the second cell of a completion that
    -- has one, else empty) of each completion. Texts have a backslash, a line break and a tab written as \\, \n and \t
    api.completion_state = (path) ->
      file = File(path)
      escapes = {'\\': '\\\\', '\n': '\\n', '\t': '\\t'}
      escape = (text) -> (text\gsub '[\\\n\t]', escapes)
      cell = (item, index) ->
        return tostring(item[index] or '') if type(item) == 'table'
        index == 1 and tostring(item) or ''
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        popup = ed.completion_popup
        return '0\t' unless popup.showing
        selected = popup.list.selection
        fields = {'1', selected and escape(cell(selected, 1)) or ''}
        for item in *popup.items
          fields[#fields + 1] = escape cell(item, 1)
          fields[#fields + 1] = escape cell(item, 2)
        return table.concat fields, '\t'
      ''

    -- the shape of the cursor and of the extra carets, and whether it blinks, tab separated: the style (line, block or
    -- underline) and the blink interval in milliseconds (0 is steady). Given as the argument they are set first, an empty
    -- argument only asks; the answer is what holds now
    api.cursor_style = (argument) ->
      style, blink = argument\match '^(%a*)\t?(%d*)$'
      pcall -> config.cursor_style = style if style and style != ''
      pcall -> config.cursor_blink_interval = tonumber(blink) if blink and blink != ''
      "#{config.cursor_style}\t#{config.cursor_blink_interval}"

    -- the style name at a byte offset of a file's buffer as it is now (argument "path<TAB>offset"): unlike
    -- HOWL_EMBED_STYLE_AT the styling is not made first, so it tells what the view has
    api.style_now = (argument) ->
      path, offset = argument\match '^(.*)\t(%d+)$'
      return '' unless path
      file = File(path)
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        return buffer._buffer.styling\at(tonumber(offset)) or ''
      ''

    -- the name of the mode at a byte offset (1-based) of the buffer that shows a file (argument "path<TAB>offset"): the mode of
    -- the file, or the mode of the part in another language that the offset is in (see howl.syntax_spans); '' without an editor
    api.mode_at = (argument) ->
      path, offset = argument\match '^(.*)\t(%d+)$'
      return '' unless path
      file = File(path)
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        -- not `mode`: that name is the module of the modes at the top of this file, and an assignment would replace it
        mode_here = buffer\mode_at tonumber(offset)
        return mode_here and mode_here.name or ''
      ''

    -- the changes of a file since it was saved: one "line<TAB>kind" row each, kind added, changed or
    -- deleted; they are markers on the first character of the lines and the gutter shows them as stripes
    -- (src/embed.c howl_changes). The rows replace the earlier marks of the file.
    change_names = {'change-added', 'change-changed', 'change-deleted'}
    _G.HOWL_EMBED_CHANGES = (path, rows) ->
      file = File(path)
      wanted = {}
      for row in (rows or '')\gmatch '[^\n]+'
        line_nr, kind = row\match '^(%d+)\t(%a+)$'
        wanted[#wanted + 1] = {tonumber(line_nr), kind} if line_nr
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        for name in *change_names
          buffer.markers\remove_for_range 0, buffer.length, name: name
        for item in *wanted
          line = buffer.lines[item[1]]
          if line
            -- the mark covers one character of the line, but no further than the end of the buffer: the empty line
            -- after the last newline starts at that end, and a mark beyond it is an Invalid offset
            stop = line.start_pos + 1
            stop = buffer.length + 1 if stop > buffer.length + 1
            buffer.markers\add {{name: 'change-' .. item[2], start_offset: line.start_pos, end_offset: stop}}
        ed.view.gutter\refresh! if ed.view and ed.view.gutter

    -- the display options of the editors that show a file (EditorConfig's ogmkdev_syntax_highlight and
    -- ogmkdev_current_line): the syntax colours are the lexer of the buffer's mode, or none, and the current line
    -- is highlighted or not. A nil option is left as it is. The result is the state of the first editor that
    -- shows the file: 1 when it shows the syntax colours, 2 when it highlights the current line; nil when no
    -- editor shows it (src/embed.c howl_options)
    _G.HOWL_EMBED_OPTIONS = (path, syntax, current_line) ->
      file = File(path)
      state = nil
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        buffer.syntax_colours = syntax if syntax != nil and buffer.syntax_colours != syntax
        if current_line != nil
          ed.cursor_line_highlighted = current_line if ed.cursor_line_highlighted != current_line
        state or= (buffer._buffer.lexer and 1 or 0) + (ed.cursor_line_highlighted and 2 or 0)
      state

    -- the colours of the change stripes in the gutters, as #RRGGBB for added, modified and deleted lines (the
    -- project's ogmkdev_change_color_* settings; src/embed.c howl_change_colours)
    _G.HOWL_EMBED_CHANGE_COLOURS = (added, modified, deleted) ->
      kinds = {added: added, changed: modified, deleted: deleted}
      for ed in *@editors
        gutter = ed.view and ed.view.gutter
        continue unless gutter
        for kind, hex in pairs kinds
          r, g, b = hex\match '^#(%x%x)(%x%x)(%x%x)$'
          gutter\set_change_colour kind, {tonumber(r, 16) / 255, tonumber(g, 16) / 255, tonumber(b, 16) / 255} if r
        gutter\refresh!

    -- the styles of the TODO words (src/embed.c howl_todo_styles): a row is "kind<TAB>#text<TAB>#background<TAB>bold
    -- <TAB>italic<TAB>underline<TAB>strikethrough", the flags 1 or 0. The editors show them at once
    _G.HOWL_EMBED_TODO_STYLES = (rows) ->
      for row in rows\gmatch '[^\n]+'
        kind, text, background, bold, italic, underline, strike = row\match '^([^\t]+)\t(#%x%x%x%x%x%x)\t(#%x%x%x%x%x%x)\t([01])\t([01])\t([01])\t([01])$'
        if kind
          todo_style kind, text, background, bold == '1', italic == '1', underline == '1', strike == '1'
      for ed in *@editors
        ed.view\refresh_display! if ed.view

    -- the text of the buffer that shows a file, nil when no editor shows it (src/embed.c howl_text)
    _G.HOWL_EMBED_TEXT = (path) ->
      file = File(path)
      for ed in *@editors
        return ed.buffer.text if ed.buffer and ed.buffer.file == file
      nil

    -- the code templates of a file for Ctrl+Space (src/embed.c howl_templates); the rows are described in
    -- howl.editing.templates
    code_templates = require 'howl.editing.templates'
    _G.HOWL_EMBED_TEMPLATES = (path, rows) -> code_templates.set_for_path path, rows

    -- the edge line (eclipse-style margin) of the focused editor; 0 for none (src/embed.c howl_edge)
    _G.HOWL_EMBED_EDGE = (path, column) ->
      file = File(path)
      for ed in *@editors
        target = ed.buffer and ed.buffer.file == file and column or 0
        ed.edge_column = target if ed.edge_column != target

    -- The mouse in the editors, for the frame. The frame decides what is under the mouse (the index and the settings are
    -- there), so the editors only tell it: where the mouse rests, and the clicks that the things there take. Both are
    -- queued and taken by api.take_pointer; the frame answers a hover with api.pointer_marks (what to underline).
    pointer_events = {}
    pointer_editor = nil -- the editor that the mouse is over
    MAX_LINE_TEXT = 4000 -- bytes of a line that go to the frame with a place
    MAX_POINTER_ANSWER = 48000 -- bytes of the events that one api.take_pointer gives (a call answers in 64 KB)

    -- where a position of a buffer is, as the frame asks for it: path, line, column (all 1-based), the stretch of the word
    -- there as columns (first, and the one after the last; 0 and 0 for no word), the word, and the line's text with its tabs
    -- and line breaks turned into spaces (so that a column of the text is a column of the line), and the mode there: the
    -- mode of the text at the position (a part of the file in another language has its own, see howl.syntax_spans) and the
    -- mode of the file. The frame decides by the language what a click on the position means.
    place_of = (editor, pos) ->
      buffer = editor.buffer
      return nil unless buffer and buffer.file and pos
      return nil unless pos >= 1 and pos <= buffer.length + 1
      line = buffer.lines\at_pos pos
      return nil unless line
      first, last, word = 0, 0, ''
      group = buffer\context_at(pos).word
      if not group.empty and group.start_pos >= line.start_pos and group.start_pos <= pos and pos <= group.end_pos
        first = group.start_pos - line.start_pos + 1
        last = group.end_pos - line.start_pos + 2
        word = group.text
      text = line.text\gsub '[\t\n]', ' '
      text = '' if #text > MAX_LINE_TEXT -- a minified file: the line is not worth sending (the answer has a limit)
      host = buffer.mode and buffer.mode.name or ''
      mode_here = buffer\mode_at pos
      mode_name = mode_here and mode_here.name or host
      if mode_name != host
        -- Howl takes the position after the end of a part as part of it (a cursor there goes on typing in the part). The
        -- character under the pointer belongs to the part when it is styled as the part's text is
        style = buffer._buffer.styling\at buffer\byte_offset(pos)
        mode_name = host if style and not style\find('^embedded')
      {
        path: buffer.file.path, line: line.nr, column: pos - line.start_pos + 1, :first, :last, :word, :text
        mode: mode_name, :host
      }

    -- one event as a row: kind, path, line, column, first, last, x, y, button, presses, the modifiers (separated by
    -- commas), the word, the text of the line, the mode at the place and the mode of the file, tab separated
    pointer_row = (kind, place, args) ->
      held = {}
      held[#held + 1] = 'ctrl' if args.control
      held[#held + 1] = 'alt' if args.alt
      held[#held + 1] = 'shift' if args.shift
      held[#held + 1] = 'super' if args.super
      table.concat {
        kind, place.path, place.line, place.column, place.first, place.last
        math.floor(tonumber(args.x) or 0), math.floor(tonumber(args.y) or 0), tonumber(args.button) or 0
        tonumber(args.presses) or 0, table.concat(held, ','), place.word, place.text, place.mode or '', place.host or ''
      }, '\t'

    queue_pointer = (row, hover) ->
      if hover -- only the last place the mouse came to counts
        for i = #pointer_events, 1, -1
          table.remove pointer_events, i if pointer_events[i].hover
      pointer_events[#pointer_events + 1] = {:row, :hover}
      table.remove pointer_events, 1 if #pointer_events > 64

    howl.signal.connect 'editor-hover', (args) ->
      editor = args.editor
      place = place_of editor, args.pos
      if place
        pointer_editor = editor
        queue_pointer pointer_row('hover', place, args), true
      elseif pointer_editor == editor
        -- off the text, or out of the editor: the frame takes its marks away
        path = editor.buffer and editor.buffer.file and editor.buffer.file.path
        queue_pointer "leave\t#{path or ''}", true if path

    howl.signal.connect 'editor-click', (args) ->
      place = place_of args.editor, args.pos
      queue_pointer pointer_row('click', place, args) if place

    -- Ctrl+click on a word (the editor's own gesture when nothing there took it), and the same asked for by a command or by a
    -- link of an inspection: the word of the editor's cursor
    howl.signal.connect 'editor-ctrl-click', (args) ->
      editor = args.editor
      return unless editor and editor.buffer and editor.buffer.file
      place = place_of editor, editor.cursor.pos
      return unless place
      place.word = args.word if args.word and args.word != ''
      place.column = args.column if args.column and args.column > 0
      place.text = (args.line_text or place.text)\gsub('[\t\n]', ' ') if args.line_text
      queue_pointer pointer_row('click', place, {control: true, button: 1, presses: 1})

    -- the events since the last call, one row each (see pointer_row); '' for none (src/embed.c howl_call). What does not fit in
    -- the answer stays for the next call. The argument names the files (one path per line) whose events are wanted: a frame
    -- takes the mouse of its own editors only, so a second window does not take away what the first one is waiting for. Without
    -- an argument every event is taken.
    api.take_pointer = (argument) ->
      wanted = nil
      if argument and argument != ''
        wanted = {}
        wanted[path] = true for path in argument\gmatch '[^\n]+'
      rows, size, taken = {}, 0, {}
      for i, event in ipairs pointer_events
        if wanted
          path = event.row\match '^[^\t]*\t([^\t]*)'
          continue unless path and wanted[path]
        break if #rows > 0 and size + #event.row + 1 > MAX_POINTER_ANSWER
        rows[#rows + 1] = event.row
        taken[#taken + 1] = i
        size += #event.row + 1
      table.remove pointer_events, taken[i] for i = #taken, 1, -1
      table.concat rows, '\n'

    -- What the frame found under the mouse, for the editor the mouse is over: the path of its file, the name of the mouse cursor
    -- and the gestures that the things there take (separated by commas) in a first row, then one row of line, first column
    -- and column after the last for every stretch to underline. "1" when an editor took it, "" when none did.
    api.pointer_marks = (argument) ->
      head, rest = argument\match '^([^\n]*)\n?(.*)$'
      path, cursor, verbs = head\match '^([^\t]*)\t([^\t]*)\t?(.*)$'
      editor = pointer_editor
      return '' unless editor and editor.buffer and editor.buffer.file and editor.buffer.file.path == path
      marks = {}
      for line, start, stop in rest\gmatch '(%d+)\t(%d+)\t(%d+)'
        marks[#marks + 1] = {line: tonumber(line), start: tonumber(start), stop: tonumber(stop)}
      taken = {}
      taken[verb] = true for verb in verbs\gmatch '[^,]+'
      editor\set_pointer_marks marks, cursor, taken
      '1'

    -- Where a character is, for the tests of the frame: line and column (1-based) of the editor that shows a file as the
    -- argument ("path<TAB>line<TAB>column"), the answer is the middle of the character as "x<TAB>y" in the coordinates of the
    -- text area (what a motion or a click of the mouse has); '' when there is no such character
    api.char_xy = (argument) ->
      path, line_nr, column = argument\match '^([^\t]*)\t(%d+)\t(%d+)$'
      return '' unless path
      file = File path
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        line = buffer.lines[tonumber line_nr]
        continue unless line
        pos = line.start_pos + tonumber(column) - 1
        continue unless pos <= line.end_pos
        point = ed.view\coordinates_from_position buffer\byte_offset(pos)
        continue unless point
        -- coordinates_from_position has the x of the view's container (the gutter is in it), the mouse that of the text area
        offset = ed.view.d_area\translate_coordinates ed.view.bin, 0, 0
        return "#{point.x - offset + math.floor(point.width / 2)}\t#{point.y + math.floor(point.height / 2)}"
      ''

    -- What the editor that shows a file has of the frame's marks, for the tests of the frame: the name of the mouse cursor, the
    -- gestures that the things under the mouse take (separated by commas) and one "line<TAB>start<TAB>stop" row of the marks
    -- of the editor for each stretch that is underlined. '' for an editor without marks.
    api.pointer_state = (path) ->
      file = File path
      for ed in *@editors
        buffer = ed.buffer
        continue unless buffer and buffer.file == file
        marks = ed._pointer_marks
        return '' unless marks
        verbs = [verb for verb in pairs(ed._pointer_verbs or {})]
        table.sort verbs
        rows = {"#{ed.view.mouse_cursor or ''}\t#{table.concat verbs, ','}"}
        for mark in *marks
          rows[#rows + 1] = "#{mark.line}\t#{mark.start}\t#{mark.stop}"
        return table.concat rows, '\n'
      ''

    -- the word and its column of the oldest queued click, for the C function howl_take_click that came before take_pointer
    _G.HOWL_EMBED_TAKE_CLICK = ->
      for i, event in ipairs pointer_events
        fields = [field for field in (event.row .. '\t')\gmatch '([^\t]*)\t']
        if fields[1] == 'click'
          table.remove pointer_events, i
          return "#{fields[12]}\t#{fields[4]}\t#{fields[13] or ''}"
      ''

    -- breakpoints: a 'breakpoint' marker on the first character of the line; a left click in the
    -- gutter toggles it, the command does so for the current line (used by the frame's menus)
    toggle_breakpoint = (editor, line_nr) ->
      buffer = editor.buffer
      line = buffer.lines[line_nr]
      return false unless line
      set = if #buffer.markers\for_range(line.start_pos, line.start_pos + 1, name: 'breakpoint') > 0
        buffer.markers\remove_for_range line.start_pos, line.start_pos + 1, name: 'breakpoint'
        false
      else
        buffer.markers\add {{name: 'breakpoint', start_offset: line.start_pos, end_offset: line.start_pos + 1}}
        true
      editor.view.gutter\refresh!
      set

    howl.signal.connect 'editor-gutter-click', (args) ->
      toggle_breakpoint args.editor, args.line if args.button == 1

    howl.command.register
      name: 'breakpoint-toggle'
      description: 'Toggles a breakpoint on the current line'
      handler: ->
        editor = @editor
        toggle_breakpoint editor, editor.cursor.line if editor

    -- folds or opens the block of the current line (the gutter's arrows do the same)
    howl.command.register
      name: 'fold-toggle'
      description: 'Folds or unfolds the block that starts on the current line'
      handler: ->
        editor = @editor
        editor\toggle_fold editor.cursor.line if editor

    -- asks the frame for the definition of the word at the cursor (the frame takes it as a Ctrl+click)
    howl.command.register
      name: 'word-definition'
      description: 'Asks the frame for the definition of the word at the cursor'
      handler: ->
        editor = @editor
        group = editor and editor.current_context.word
        if group and not group.empty
          howl.signal.emit 'editor-ctrl-click', editor: editor, word: group.text

    -- inserts text (whole lines) in front of a line of the editor showing a file (src/embed.c howl_insert)
    _G.HOWL_EMBED_INSERT = (path, line, text) ->
      shown = nil
      for ed in *@editors
        if ed.buffer and ed.buffer.file == File(path)
          shown = ed
          break
      return false unless shown
      target = shown.buffer.lines[line]
      return false unless target
      shown.buffer\insert text, target.start_pos
      true

    -- the paths of the files shown in the Howl editors, one per line (src/embed.c howl_files)
    _G.HOWL_EMBED_FILES = ->
      paths = {}
      for ed in *@editors
        path = ed.buffer and ed.buffer.file and ed.buffer.file.path
        paths[#paths + 1] = path if path
      table.concat paths, '\n'

    -- the breakpoints of the editors, as "path<TAB>line" rows (src/embed.c howl_breakpoints)
    _G.HOWL_EMBED_BREAKPOINTS = ->
      rows = {}
      for ed in *@editors
        buffer = ed.buffer
        path = buffer and buffer.file and buffer.file.path
        continue unless path
        for marker in *buffer.markers\find name: 'breakpoint'
          line = buffer\context_at(marker.start_offset).line.nr
          rows[#rows + 1] = "#{path}\t#{line}"
      table.concat rows, '\n'

    _G.HOWL_EMBED_STATUS = ->
      editor = @editor
      buffer = editor and editor.buffer
      return '' unless buffer
      path = buffer.file and buffer.file.path or buffer.title
      mode_name = buffer.mode and buffer.mode.name or ''
      state = buffer.modified and 'modified' or 'saved'
      carets = 1 + #editor.view\extra_carets!  -- the cursor and the extra carets
      column = editor.column_mode and 'column' or ''
      -- the mode at the cursor: a part of the text in another language (see howl.syntax_spans) has its own
      here = buffer\mode_at editor.cursor.pos
      here_name = here and here.name or mode_name
      "#{path}\t#{editor.cursor.line}:#{editor.cursor.column}\t#{mode_name}\t#{state}\t#{carets}\t#{column}\t#{here_name}"
    @window

  -- one more window with its own editor, its content moved into `container`
  embed_window: (container, file) =>
    window = @new_window!
    buffer = nil
    if file and file != ''
      path = File file
      buffer = @_buffer_for_file path
      unless buffer
        buffer = @new_buffer mode.for_file path
        buffer.file = path
    -- an untitled editor gets a buffer of its own: without one the editor takes the next buffer of Howl,
    -- which is the buffer of another file
    buffer or= @new_buffer!
    editor = @new_editor window: window, buffer: buffer
    @_move_content window, container
    @_embedded[container] = {:window, :editor}

  _move_content: (window, container) =>
    ffi = require 'ffi'
    C = ffi.C
    gwindow = window\to_gobject!
    content = C.gtk_window_get_child gwindow
    C.gtk_window_set_child gwindow, nil
    C.gtk_box_append ffi.cast('GtkBox *', container), content
    C.gtk_widget_hide ffi.cast('GtkWidget *', gwindow)

  new_window: (properties = {}) =>
    props = title: @title
    props[k] = v for k, v in pairs(properties)
    window = Window props
    window\set_default_size 1024, 768
    window\connect_for @, 'close-request', self._on_window_close_request
    window\connect_for @, 'destroy', self._on_window_destroyed

    @g_app\add_window window\to_gobject!

    append @windows, window
    @window = window if #@windows == 1
    window

  new_editor: (opts = {}) =>
    editor = Editor opts.buffer or @next_buffer
    (opts.window or @window)\add_view editor, opts.placement or 'right_of'
    append @_editors, editor
    editor\grab_focus!
    editor

  editor_for_buffer: (buffer) =>
    for visible_editor in *@_editors
      if visible_editor.buffer == buffer
        return visible_editor

    nil

  new_buffer: (buffer_mode) =>
    buffer_mode or= mode.by_name 'default'
    buffer = Buffer buffer_mode
    @_append_buffer buffer
    buffer

  add_buffer: (buffer, show = true) =>
    for b in *@buffers
      return if b == buffer

    @_append_buffer buffer
    if show and @editor
      breadcrumbs.drop!
      @editor.buffer = buffer
      @editor

  -- Closes a buffer. Howl asks nothing (it has no command line): a buffer with unsaved changes or a running activity
  -- stays open and the log says why, unless `force` is given. The frame asks the user before it forces a close.
  close_buffer: (buffer, force = false) =>
    unless force
      if buffer.modified
        log.warning "Buffer '#{buffer.title}' has unsaved changes: not closed"
        return false
      elseif buffer.activity and buffer.activity\is_running!
        log.warning "Buffer '#{buffer.title}' has a running activity (#{buffer.activity.name}): not closed"
        return false

    @_buffers = [b for b in *@_buffers when b != buffer]

    if buffer.file
      @_add_recently_closed buffer

    if buffer.showing
      for editor in *@editors
        if editor.buffer == buffer
          if editor == @editor -- if showing in the current editor
            breadcrumbs.drop! -- we drop a crumb here

          editor.buffer = @next_buffer

    signal.emit 'buffer-closed', :buffer

  open_file: (file, editor = @editor) =>
    @open :file, editor

  open: (loc, editor) =>
    return unless loc
    unless loc.buffer or loc.file
      error "Malformed loc: either .buffer or .file must be set", 2

    file = loc.file
    buffer = loc.buffer or @_buffer_for_file(file)

    if buffer
      @add_buffer buffer
    else
      -- open the file specified
      buffer = @new_buffer mode.for_file file
      status, err = pcall -> buffer.file = file
      if not status
        @close_buffer buffer
        error "Failed to open #{file}: #{err}"

      @_recently_closed = [file_info for file_info in *@_recently_closed when file_info.file != buffer.file]
      signal.emit 'file-opened', :file, :buffer

    -- all right, now we got a buffer, let's get an editor if needed
    unless editor
      editor = @editor_for_buffer(loc.buffer) or @editor
      editor or= @new_editor buffer

    -- buffer and editor in place, drop a crumb and show the location
    breadcrumbs.drop {
      buffer: editor.buffer,
      pos: editor.cursor.pos,
      line_at_top: editor.line_at_top
    }

    editor.buffer = buffer

    if loc.line_nr
      editor.line_at_center = loc.line_nr
      opts = line: loc.line_nr
      if loc.column
        opts.column = loc.column
      elseif loc.column_index
        opts.column_index = loc.column_index
      elseif loc.byte_column
        line = buffer.lines[loc.line_nr]
        opts.column_index = line\char_offset(math.min(loc.byte_column, line.size + 1)) if line

      editor.cursor\move_to opts

      if loc.highlights
        for hl in *loc.highlights
          editor\highlight hl, loc.line_nr

    -- drop another breadcrumb at the new location
    breadcrumbs.drop!

    buffer, editor

  save_all: =>
    for b in *@buffers
      if b.modified
        unless b.file
          log.error "No file associated with modified buffer '#{b}'"
          return false

        b\save!

    true

  synchronize: =>
    timer.after_exactly 0.2, -> clipboard.synchronize!

    reload_count = 0
    changed_count = 0

    for b in *@_buffers
      if b.modified_on_disk
        changed_count += 1
        unless b.modified
          b\reload!
          reload_count += 1

    if changed_count > 0
      msg = "Files modified on disk: #{reload_count} buffer(s) reloaded"
      stale_count = changed_count - reload_count
      if stale_count > 0
        log.warn "#{msg}, #{stale_count} modified buffer(s) left"
      else
        log.info msg

  run: =>
    jit.off true, true
    args = @args
    app_base = 'io.howl.Editor'
    flags = bit.bor(
      Gtk.Application.HANDLES_OPEN,
      Gtk.Application.HANDLES_COMMAND_LINE
    )
    @g_app = Gtk.Application app_base, flags
    @g_app\register!

    -- by default, files are opened in the running instance (ogmkdev change: the
    -- command line hands them over to the primary instance); --new-instance starts a
    -- separate instance instead
    if @g_app.is_remote and @args.new_instance
      -- well, this it not particularly intuitive, but we "run" this instance
      -- of the app, causing it to finish off correctly without warning
      @g_app\run {}

      @g_app = Gtk.Application "#{app_base}-#{os.time!}", bit.bor(
        flags,
        Gtk.Application.NON_UNIQUE
      )
      @g_app\register!

    @g_app\connect_for @, 'activate', self._on_activate

    -- XXX GTK4 change this as well to use connect_for
    @g_app\on_open (_, files, hint) ->
      hints = [h for h in hint\gmatch '[^,]+']
      @_load files, hints

    @g_app\connect_for @, 'command_line', self._on_command_line

    signal.connect 'window-focused', self\synchronize
    signal.connect 'editor-released', (s_args) ->
      @_editors =  [e for e in *@_editors when e != s_args.editor]
      @editor = @_editors[#@_editors] if @editor == s_args.editor

    breadcrumbs.init!

    @g_app\run args

  quit: (force = false) =>
    if force or not @_should_abort_quit!
      unless #@args > 1
        @save_session!

        if config.save_config_on_exit
          unless pcall config.save_config
            print 'Error saving config'

      for _, process in pairs Process.running
        process\send_signal 'KILL'

      for win in * moon.copy @windows
        win\destroy!

  save_session: =>
    return if @args.no_profile or #@args > 1

    session = {
      version: 1
      buffers: {}
      recently_closed: {}
      window: {
        maximized: @window.maximized
        fullscreen: @window.fullscreen
      }
    }

    for b in *@buffers
      continue unless b.file and not b.file.is_directory
      append session.buffers, {
        file: b.file.path
        last_shown: b.last_shown
        properties: b.properties
      }

    for f in *@_recently_closed
      append session.recently_closed, {
        file: f.file.path
        last_shown: f.last_shown
      }

    @settings\save_system 'session', session

  pump_mainloop: (max_count = 100) =>
    jit.off true, true
    count = 0
    ctx = C.g_main_context_default!
    while count < max_count and C.g_main_context_iteration(ctx, false) != 0
      count += 1

  _append_buffer: (buffer) =>
    if config.autoclose_single_buffer and #@_buffers == 1
      present = @_buffers[1]
      if not present.file and not present.modified and present.length == 0
        @_buffers[1] = buffer
        return

    append @_buffers, buffer

  _buffer_for_file: (file) =>
    for b in *@buffers
      return b if b.file == file

    nil

  _load: (files = {}, hints = {}) =>
    local window

    -- bootstrap if we're booting up
    unless @_loaded
      @settings = Settings!
      config.load_config!
      @_load_core!
      if @settings.dir and not @args.no_profile
        append bundle.dirs, @settings.dir\join 'bundles'
        fonts_dir = @settings.dir\join('fonts')
        if fonts_dir.exists
          C.FcConfigAppFontAddDir(nil, fonts_dir.path)
      if howl.sys.info.is_flatpak
        append bundle.dirs, File '/app/bundles'

      bundle.load_all!

      unless @args.no_profile
        status, ret = pcall @settings.load_user, @settings
        unless status
          log.error "Failed to load user settings: #{ret}"

      theme.apply!
      @_load_application_icon!

      signal.connect 'mode-registered', self\_on_mode_registered
      signal.connect 'mode-unregistered', self\_on_mode_unregistered

      window = @new_window!

      howl.janitor.start!

    -- load files from command line
    loaded_buffers = {}
    for i = 1, #files
      file = File files[i]
      buffer = @_buffer_for_file file

      unless buffer
        buffer = @new_buffer mode.for_file file
        status, ret = pcall -> buffer.file = file
        if not status
          @close_buffer buffer
          buffer = nil
          log.error "Failed to open file '#{file}': #{ret}"

      if buffer
        hint = hints[i]
        if hint
          nums =  [tonumber(v) for v in hint\gmatch('%d+')]
          {line, column} = nums
          buffer.properties.position = :line, :column

        append loaded_buffers, buffer

    -- files we've loaded via a --reuse invocation should be shown
    if #loaded_buffers > 0 and @_loaded
      for i = 1, math.min(#@editors, #loaded_buffers)
        b = loaded_buffers[i]
        pos = b.properties.position
        with @editors[i]
          .buffer = b
          .cursor\move_to pos
          .line_at_center = .cursor.line

    -- all loaded files should be considered as having been viewed just now
    now = howl.sys.time!
    for b in *loaded_buffers
      b.last_shown = now

    -- restore session properties
    unless @_loaded
      unless @args.no_profile
        @_restore_session window, #files == 0

    if #@editors == 0
      @editor = @new_editor @_buffers[1] or @new_buffer!

    for b in *loaded_buffers
      signal.emit 'file-opened', file: b.file, buffer: b

    unless @_loaded
      window\show! if window
      @editor.line_at_center = @editor.cursor.line
      @_loaded = true
      howl.io.File.async = true
      config.broadcast_config!
      signal.emit 'app-ready'
      @_set_initial_status window

  _on_window_close_request: =>
    if #@windows == 1
      modified = [b for b in *@_buffers when b.modified]
      if #modified > 0
        -- postpone the quit check, since we really need to prevent
        -- the close right away by returning true
        timer.asap -> @quit!
      else
        @quit!

      return true

    false

  _on_window_destroyed: (destroy_window) =>
    @windows = [w for w in *@windows when w\to_gobject! != destroy_window]

  _on_activate: (app) =>
    @_load!

  _on_command_line: (app, command_line) =>
    paths = [v for v in *command_line.arguments[2, ] when not v\match('^-')]
    files, hints = parse_path_args paths, command_line.cwd
    if #files > 0
      app\open files, table.concat(hints, ',')
    else
      app\activate!

  -- Howl asks nothing on quit: modified buffers keep the program open (quit-without-save leaves anyway)
  _should_abort_quit: =>
    modified = [b for b in *@_buffers when b.modified]
    if #modified > 0
      log.warning "#{#modified} buffer(s) have unsaved changes: not quitting (quit-without-save discards them)"
      return true

    false

  _on_mode_registered: (args) =>
    -- check if any buffers with default_mode could use this new mode
    default_mode = mode.by_name 'default'
    for buffer in *@_buffers
      if buffer.file and buffer.mode == default_mode
        buffer_mode = mode.for_file buffer.file
        if mode != default_mode
          buffer.mode = buffer_mode

  _on_mode_unregistered: (args) =>
    -- remove the mode from any buffers that are previously using it
    mode_name = args.name
    default_mode = mode.by_name 'default'
    for buffer in *@_buffers
      if buffer.mode.name == mode_name
        if buffer.file
          buffer.mode = mode.for_file buffer.file
        else
          buffer.mode = default_mode

  _restore_session: (window, restore_buffers) =>
    status, session = pcall @settings.load_system, @settings, 'session'
    unless status
      log.error "Failed to load the session: #{session}"
      return

    if session and session.version == 1
      if restore_buffers
        for entry in *session.buffers
          file = File(entry.file)
          continue unless file.exists and not file.is_directory  -- a folder is never a buffer
          status, err = pcall ->
            buffer = @new_buffer mode.for_file file
            buffer.file = file
            buffer.last_shown = entry.last_shown
            buffer.properties = entry.properties
            signal.emit 'file-opened', :file, :buffer

          log.error "Failed to load #{file}: #{err}" unless status

        if session.recently_closed
          @_recently_closed = [{file: File(file_info.file), last_shown: file_info.last_shown} for file_info in *session.recently_closed]

      if session.window
        with session.window
          window.maximized = .maximized
          window.fullscreen = .fullscreen

  _set_initial_status: (window) =>
    if log.last_error
      startup_errors = [e for e in *log.entries when e.level == 'error']
      window.status\error "#{log.last_error.message} (#{#startup_errors} startup errors in total)"
    else
      window.status\info 'Howl ready.'

  -- Bootstraps as much of the application as makes sense without a window, for
  -- --run and --run-async. This is the non-GUI half of _load: no theme, no
  -- window, no janitor and no session, but core modules, config and bundles.
  load_headless: =>
    return if @_headless_loaded
    @_headless_loaded = true

    @settings = Settings!
    config.load_config!
    @_load_core!

    if @settings.dir and not @args.no_profile
      append bundle.dirs, @settings.dir\join 'bundles'

    if howl.sys.info.is_flatpak
      append bundle.dirs, File '/app/bundles'

    bundle.load_all!

    unless @args.no_profile
      status, ret = pcall @settings.load_user, @settings
      log.error "Failed to load user settings: #{ret}" unless status

  _load_base: =>
    require 'howl.variables.core_variables'
    require 'howl.modes'

  _load_core: =>
    require 'howl.ui.icons.nerd_fonts'
    require 'howl.completion.in_buffer_completer'
    require 'howl.completion.api_completer'
    require 'howl.completion.template_completer'
    require 'howl.commands.file_commands'
    require 'howl.commands.app_commands'
    require 'howl.commands.ui_commands'
    require 'howl.commands.edit_commands'
    require 'howl.editing'
    require 'howl.janitor'
    require 'howl.inspect'
    require 'howl.file_search'

  _load_application_icon: =>
    -- GTK4: remove?
    -- dir = @root_dir
    -- while dir
    --   icon = dir\join('share/icons/hicolor/scalable/apps/howl.svg')
    --   if icon.exists
    --     status, err = pcall Gtk.Window.set_default_icon_from_file, icon.path
    --     log.error "Failed to load application icon: #{err}" unless status
    --     return

    --   dir = dir.parent

    -- log.warn "Failed to find application icon"

  _add_recently_closed: (buffer) =>
    @_recently_closed = [file_info for file_info in *@_recently_closed when file_info.file != buffer.file]
    append @_recently_closed, {
      file: buffer.file
      last_shown: buffer.last_shown
    }
    count = #@_recently_closed
    limit = config.recently_closed_limit
    if count > limit
      overage = count - limit
      @_recently_closed = [@_recently_closed[idx] for idx = 1 + overage, limit + overage]

config.define
  name: 'recently_closed_limit'
  description: 'The number of files to remember in the recently closed list'
  default: 1000
  type_of: 'number'
  scope: 'global'

config.define
  name: 'autoclose_single_buffer'
  description: 'When only one, empty buffer is open, automatically close it when another is created'
  default: true
  type_of: 'boolean'
  scope: 'global'

signal.register 'file-opened',
  description: 'Signaled right after a file was opened in a buffer',
  parameters:
    buffer: 'The buffer that the file was opened into'
    file: 'The file that was opened'


signal.register 'buffer-closed',
  description: 'Signaled right after a buffer was closed',
  parameters:
    buffer: 'The buffer that was closed'

signal.register 'app-ready',
  description: 'Signaled right after the application has completed initialization'

return Application
