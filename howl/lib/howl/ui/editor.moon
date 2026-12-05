-- Copyright 2012-2024 The Howl Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

Gtk = require 'ljglibs.gtk'
aullar = require 'aullar'
Carets = require 'aullar.carets'
-- gobject_signal = require 'ljglibs.gobject.signal'
{:signal, :bindings, :config, :command, :clipboard, :dispatch, :sys} = howl
{:Process} = howl.io
aullar_config = aullar.config
{:PropertyObject} = howl.util.moon
{highlight: highlights, :Searcher, :CompletionPopup} = howl.ui
{:auto_pair} = howl.editing

{
  :IndicatorBar,
  :Cursor,
  :Selection,
  :ContentBox,
  :buffer_icon
} = howl.ui
{:max, :min} = math
append = table.insert

_editors = setmetatable {}, __mode: 'v'
editors = -> [e for _, e in pairs _editors when e != nil]

indicators = {}
indicator_placements =
  top_left: true
  top_right: true
  bottom_left: true
  bottom_right: true

editor_config_vars = {
  indentation_guides: 'indentation_guides'
  line_wrapping: 'line_wrapping'
  line_wrapping_navigation: 'line_wrapping_navigation'
  horizontal_scrollbar: 'horizontal_scrollbar'
  vertical_scrollbar: 'vertical_scrollbar'
  cursor_line_highlighted: 'cursor_line_highlighted'
  line_numbers: 'line_numbers'
  line_padding: 'line_padding'
  edge_column: 'edge_column'
}

aullar_config_vars = {
  cursor_blink_interval: 'cursor_blink_interval'
  cursor_style: 'cursor_style'
  scroll_speed_x: 'scroll_speed_x'
  scroll_speed_y: 'scroll_speed_y'
  indent: 'view_indent'
  tab_width: 'view_tab_size'
  font_name: 'view_font_name'
  font_size: 'view_font_size'
  line_wrapping_symbol: 'view_line_wrap_symbol'
}

apply_global_variable = (name, value) ->
  name = aullar_config_vars[name] or name
  aullar_config[name] = value

apply_variable = (name, _v, is_local) ->
  -- print "apply #{name}, is_local: #{is_local}"
  for e in *editors!
    e\refresh_variable name

make_title = (buffer) ->
  if config.buffer_icons
    icon = buffer_icon.buffer_status_icon buffer
    icon .. ' ' .. buffer.title
  else
    buffer.title

refresh_title = (buffer) ->
  for e in *editors!
    if buffer == e.buffer
      e.indicator.title.label = make_title buffer

signal.connect 'buffer-saved', (args) ->
  for e in *editors!
    e\remove_popup! if e.buffer == args.buffer
  refresh_title args.buffer

signal.connect 'buffer-title-set', (args) ->
  refresh_title args.buffer

signal.connect 'buffer-modified', (args) ->
  refresh_title args.buffer
  for e in *editors!
    e\clear_pointer_marks! if e.buffer == args.buffer

signal.connect 'buffer-reloaded', (args) ->
  refresh_title args.buffer

update_processes_indicator = (e) ->
  n = #Process.long_lived!
  with e.indicator.processes
    .label = "⚙ #{n}"
    .tooltip_text = "#{n} long-lived process(es), click to list"
    .visible = n > 0

for name in *{ 'process-started', 'process-exited' }
  signal.connect name, ->
    update_processes_indicator e for e in *editors!

signal.connect 'buffer-mode-set', (args) ->
  buffer = args.buffer
  for e in *editors!
    if buffer == e.buffer
      e\_set_config_settings!

-- The underline of what can be clicked under the mouse (see Editor.set_pointer_marks); a theme styles it as flair.pointer-link
highlights.define_default 'pointer_link', {
  type: highlights.UNDERLINE
  foreground: '#4f8fe0'
  line_width: 1
}

-- The name of a mouse gesture as the things in the frame know it: click, ctrl_click, ctrl_alt_click, middle_click, double_click ...
-- (the modifiers in this order, then the kind)
click_verb = (event) ->
  held = ''
  held ..= 'ctrl_' if event.control
  held ..= 'alt_' if event.alt
  held ..= 'shift_' if event.shift
  held ..= 'super_' if event.super
  kind = if event.button == 2 then 'middle_'
  elseif event.button == 3 then 'right_'
  elseif event.nr_presses == 2 then 'double_'
  else ''
  held .. kind .. 'click'

-- the cursor moves that every caret makes, by key name; the collapse says where a selection goes
-- when the move is plain (left to its start, right to its end)
MULTI_MOVES = {
  left: {((editor) -> editor.view.cursor\backward!), 'start'}
  right: {((editor) -> editor.view.cursor\forward!), 'end'}
  up: {((editor) -> editor.view.cursor\up!)}
  down: {((editor) -> editor.view.cursor\down!)}
  home: {((editor) -> editor.view.cursor\start_of_line!)}
  ['end']: {((editor) -> editor.view.cursor\end_of_line!)}
  ctrl_home: {((editor) -> editor.view.cursor\start_of_file!)}
  ctrl_end: {((editor) -> editor.view.cursor\end_of_file!)}
  ctrl_left: {((editor) -> editor.cursor\word_left!)}
  ctrl_right: {((editor) -> editor.cursor\word_right_end!)}
}

-- keys that keep several carets when their command runs (the command handles them itself)
KEEPS_CARETS = {
  ctrl_c: true
  ctrl_insert: true
  ctrl_x: true
  shift_delete: true
  ctrl_v: true
  shift_insert: true
  ctrl_alt_up: true
  ctrl_alt_down: true
  ctrl_alt_j: true
  ctrl_shift_alt_j: true
  shift_alt_up: true
  shift_alt_down: true
  shift_alt_i: true
}

class Editor extends PropertyObject
  editors: editors

  register_indicator: (id, placement = 'bottom_right', factory) ->
    if not indicator_placements[placement]
      error('Illegal placement "' .. placement .. '"', 2)

    indicators[id] = :id, :placement, :factory

  unregister_indicator: (id) ->
    e\_remove_indicator id for e in *editors!
    indicators[id] = nil

  new: (buffer) =>
    error('Missing argument #1 (buffer)', 2) if not buffer
    super!

    @indicator = setmetatable {}, __index: self\_create_indicator
    @view = aullar.View!

    listener =
      on_key_press: self\_on_key_press
      on_button_press: self\_on_button_press
      on_button_release: self\_on_button_release
      on_motion_event: self\_on_motion_event
      on_motion_leave: self\_on_pointer_leave
      on_focus_in: self\_on_focus
      on_focus_out: self\_on_focus_lost
      on_insert_at_cursor: self\_on_insert_at_cursor
      on_delete_back: self\_on_delete_back
      on_preedit_start: -> log.info "In pre-edit mode.."
      on_preedit_change: (_, args) ->
        log.info "Pre-edit: #{args.str} (Enter to submit, escape to cancel)"
      on_preedit_end: -> log.info "Pre-edit mode finished"
      on_scroll: self\_on_scroll
      on_gutter_click: self\_on_gutter_click
      gutter_mark: self\_gutter_mark
      gutter_fold: self\_gutter_fold
      gutter_change: self\_gutter_change
      line_hidden: self\_line_hidden

    @view.listener = listener
    @view.cursor.listener = {
      on_pos_changed: self\_on_pos_changed
    }

    @selection = Selection @view
    @cursor = Cursor self, @selection, drop_crumbs: true
    @searcher = Searcher self
    @completion_popup = CompletionPopup self

    @header = IndicatorBar 'header'
    -- ogmkdev: the editor shows no title bar (the frame's tabs show the file name)
    @header.box.visible = false
    @footer = IndicatorBar 'footer'
    content_box = ContentBox 'editor', @view\to_gobject!, {
      header: @header\to_gobject!,
      footer: @footer\to_gobject!
    }
    @bin = content_box\to_gobject!
    @bin.can_focus = true

    -- right side indicators are placed in creation order, so create these
    -- first to have the process count left of the position
    update_processes_indicator self
    with @indicator.position
      -- a minimum width, so the indicators left of it don't move as the position changes
      .width_chars = 6
      .xalign = 1
    @_processes_click = Gtk.GestureClick!
    @indicator.processes\add_controller @_processes_click
    @_processes_click\connect_for @, 'pressed', ->
      dispatch.launch -> command.run 'process-list'

    @_handlers = {}
    -- XXX append @_handlers, @bin\on_focus_in_event -> @view\grab_focus!

    @buffer = buffer
    @_is_previewing = false
    @has_focus = false

    append _editors, self

  to_gobject: => @bin

  @property buffer:
    get: => @_buf
    set: (buffer) =>
      signal.emit 'before-buffer-switch', editor: self, current_buffer: @_buf, new_buffer: buffer
      prev_buffer = @_buf
      @_show_buffer buffer
      signal.emit 'after-buffer-switch', editor: self, current_buffer: buffer, old_buffer: prev_buffer

  @property current_line: get: => @buffer.lines[@cursor.line]
  @property current_context: get: => @buffer\context_at @cursor.pos

  @property indentation_guides:
    get: =>
      show = @view.config.view_show_indentation_guides
      show and 'on' or 'none'

    set: (value) =>
      val = switch value
        when 'none' then false
        when 'on' then true
        else
          error "Unknown value for indentation_guides: #{value}"

      @view.config.view_show_indentation_guides = val

  @property edge_column:
    get: => @view.config.view_edge_column
    set: (v) => @view.config.view_edge_column = v

  @property last_edit_pos:
    get: =>
      pos = @view.last_edit_pos
      return nil unless pos
      @buffer\char_offset pos

  @property line_padding:
    get: => @view.config.view_line_padding
    set: (v) => @view.config.view_line_padding = v

  @property line_wrapping:
    get: => @view.config.view_line_wrap
    set: (value) =>
      unless value\umatch r'^(?:none|word|character)$'
        error "Unknown value for line_wrapping: #{value}", 2

      @view.config.view_line_wrap = value

  @property line_wrapping_navigation:
    get: => @view.config.view_line_wrap_navigation
    set: (value) =>
      unless value\umatch r'^(?:real|visual)$'
        error "Unknown value for line_wrapping_navigation: #{value}", 2

      @view.config.view_line_wrap_navigation = value

  @property cursor_line_highlighted:
    get: => @view.config.view_highlight_current_line
    set: (flag) =>
      @view.config.view_highlight_current_line = flag

  @property horizontal_scrollbar:
    get: => @view.config.view_show_h_scrollbar
    set: (flag) => @view.config.view_show_h_scrollbar = flag

  @property vertical_scrollbar:
    get: => @view.config.view_show_v_scrollbar
    set: (flag) =>
      @view.config.view_show_v_scrollbar = flag

  @property lines_on_screen:
    get: => @view.lines_showing

  @property line_at_top:
    get: => @view.first_visible_line
    set: (nr) => @view.first_visible_line = nr

  @property line_at_bottom:
    get: => @view.last_visible_line
    set: (nr) => @view.last_visible_line = nr

  @property line_at_center:
    get: => @view.middle_visible_line
    set: (nr) => @view.middle_visible_line = nr

  @property line_numbers:
    get: => @view.config.view_show_line_numbers
    set: (flag) => @view.config.view_show_line_numbers = flag

  @property active_lines: get: =>
    return if @selection.empty
      { @current_line }
    else
      @buffer.lines\for_text_range @selection.anchor, @selection.cursor

  @property active_chunk: get: =>
    return if @selection.empty
      @buffer\chunk 1, @buffer.length
    else
      start, stop = @selection\range!
      @buffer\chunk start, stop - 1

  @property mode_at_cursor: get: => @buffer\mode_at @cursor.pos
  @property config_at_cursor: get: => @buffer\config_at @cursor.pos

  -- the popup showing in the editor, if any. A popup that closed itself stays
  -- in @pop until the next key press, but isn't showing
  @property popup: get: => @pop and @pop.popup.showing and @pop.popup or nil

  refresh_display: => @view\refresh_display from_line: 1, invalidate: true
  grab_focus: => @view\grab_focus!
  newline: =>
    @buffer\as_one_undo ->
      @view\insert @buffer.eol

  shift_right: =>
    @with_selection_preserved ->
      @transform_active_lines (lines) ->
        for line in *lines
          line\indent!

  shift_left: =>
    @with_selection_preserved ->
      @transform_active_lines (lines) ->
        for line in *lines
          if line.indentation > 0
            line\unindent!

  transform_active_lines: (f) =>
    lines = @active_lines
    return if #lines == 0
    start_pos = lines[1].start_pos
    end_pos = lines[#lines].end_pos
    @buffer\change start_pos, end_pos, -> f lines

  with_position_restored: (f) =>
    line, column, indentation, top_line = @cursor.line, @cursor.column, @current_line.indentation, @line_at_top
    status, ret = pcall f, self
    @cursor.line = line
    delta = @current_line.indentation - indentation
    @cursor.column = max 1, column + delta
    @line_at_top = top_line
    error ret unless status

  with_selection_preserved: (f) =>
    if @selection.empty
      return f self

    start_offset, end_offset = @selection.anchor, @selection.cursor
    invert = start_offset > end_offset
    start_offset, end_offset = end_offset, start_offset if invert

    @buffer.markers\add {
      {
        name: 'howl-selection'
        :start_offset
        :end_offset
        preserve: true
      }
    }

    status, ret = pcall f, self

    markers = @buffer.markers\for_range 1, @buffer.length, name: 'howl-selection'
    @buffer.markers\remove name: 'howl-selection'

    marker = markers[1]
    if marker
      start_offset, end_offset = marker.start_offset, marker.end_offset
      start_offset, end_offset = end_offset, start_offset if invert
      @selection\set start_offset, end_offset

    error ret unless status

  preview: (buffer) =>
    unless @_is_previewing
      @_pre_preview_buffer = @buffer
      @_pre_preview_line_at_top = @line_at_top

    @_show_buffer buffer, preview: true
    @view.can_focus = false

    signal.emit 'preview-opened', {
      editor: self,
      current_buffer: @_pre_preview_buffer,
      preview_buffer: buffer
    }

  cancel_preview: =>
    if @_is_previewing and @_pre_preview_buffer
      @view.can_focus = true
      preview_buffer = @buffer
      @_show_buffer @_pre_preview_buffer
      @line_at_top = @_pre_preview_line_at_top
      @_pre_preview_buffer = nil

      signal.emit 'preview-closed', {
        editor: self,
        current_buffer: @buffer,
        :preview_buffer
      }

  indent: => @_apply_to_line_modes 'indent'

  indent_all: =>
    @with_position_restored ->
      @selection\select_all!
      @indent!

  comment: => @_apply_to_line_modes 'comment'
  uncomment: => @_apply_to_line_modes 'uncomment'
  toggle_comment: => @_apply_to_line_modes 'toggle_comment'

  delete_line: => @buffer.lines[@cursor.line] = nil

  delete_to_end_of_line: (opts = {}) =>
    cur_line = @current_line
    if opts.no_copy
      cur_line.text = cur_line.text\usub 1, @cursor.column_index - 1
    else
      end_pos = cur_line.end_pos
      end_pos -= 1 if cur_line.has_eol
      @selection\select @cursor.pos, end_pos
      @selection\cut!

  copy_line: =>
    clipboard.push text: @current_line.text, whole_lines: true

  paste: (opts = {})=>
    clip = opts.clip or clipboard.current
    return unless clip
    return @_paste_carets(clip) if @view\has_extra_carets!

    @active_chunk\delete! unless @selection.empty

    if not clip.whole_lines
      if opts.where == 'after'
        if @cursor.at_end_of_line
          @insert(' ')
        else
          @cursor\right!

      @insert clip.text
    else
      line = @current_line
      text = clip.text
      trailing_eol = text\ends_with @buffer.eol

      if opts.where == 'after'
        if trailing_eol and line.next
          line = line.next
        else
          line = @buffer.lines\insert @current_line.nr + 1, ''
          if trailing_eol
            text = text\sub(1, -(#@buffer.eol + 1))

      elseif not trailing_eol
        line = @buffer.lines\insert line.nr, ''

      @cursor.pos = line.start_pos

      @with_position_restored ->
        @insert text

  insert: (text) => @view\insert text

  smart_tab: =>
    if not @selection.empty
      @shift_right!
      return

    conf = @config_at_cursor
    if conf.tab_indents and @current_context.prefix.is_blank
      cur_line = @current_line
      next_indent = cur_line.indentation + conf.indent
      next_indent -= (next_indent % conf.indent)
      cur_line.indentation = next_indent
      @cursor.column = next_indent + 1
    else if conf.use_tabs
      @view\insert '\t'
    else
      @view\insert string.rep(' ', conf.indent)

  smart_back_tab: =>
    if not @selection.empty
      @shift_left!
      return

    conf = @config_at_cursor
    if conf.tab_indents and @current_context.prefix.is_blank
      cursor_col = @cursor.column
      cur_line = @current_line
      cur_line\unindent!
      @cursor.column = min(cursor_col, cur_line.indentation + 1)
    else
      return if @cursor.column == 1
      tab_stops = math.floor (@cursor.column - 1) / conf.tab_width
      col = tab_stops * conf.tab_width + 1
      col -= conf.tab_width if col == @cursor.column
      @cursor.column = col

  delete_back: =>
    prefix = @current_context.prefix
    if @selection.empty and prefix.is_blank and not prefix.is_empty
      if @config_at_cursor.backspace_unindents
        cur_line = @current_line
        gap = cur_line.indentation - @cursor.column
        cur_line\unindent!
        @cursor.column = max(1, cur_line.indentation - gap)
        return

    @view\delete_back allow_coalescing: true

  delete_back_word: =>
    if @selection.empty
      pos = @cursor.pos
      @cursor\word_left!
      @buffer\delete @cursor.pos, pos-1
    else
      @view\delete_back!

  delete_forward: =>
    -- the command does what the Delete key does: at every caret
    if @view\has_extra_carets!
      @view\delete_at_carets false
      @_unfold_for_edit!
      return

    if @selection.empty
      unless @cursor.at_end_of_file
        @buffer\delete @cursor.pos, @cursor.pos
    else
      @active_chunk\delete!

  delete_forward_word: =>
    if @selection.empty
      pos = @cursor.pos
      @cursor\word_right!
      @buffer\delete pos, @cursor.pos-1
    else
      @active_chunk\delete!

  join_lines: =>
    @buffer\as_one_undo ->
      cur_line = @current_line
      next_line = cur_line.next
      return unless next_line
      target_column = #cur_line + 1
      content_start = next_line\ufind('%S') or 1
      cur_line.text ..= ' ' .. next_line.text\sub content_start, -1
      @cursor.column_index = target_column
      @buffer.lines[next_line.nr] = nil
      @cursor.column_index = target_column

  duplicate_current: =>
    if @selection.empty
      line = @current_line
      target_line = line.nr + 1
      @buffer.lines\insert target_line, line.text
      @line_at_bottom = target_line if @line_at_bottom < target_line
    else
      {:anchor, :cursor} = @selection
      @buffer\insert @selection.text, max(anchor, cursor)
      @selection\set anchor, cursor

  cut: =>
    return @_cut_carets! if @view\has_extra_carets!
    if @selection.empty
      clipboard.push text: @current_line.text, whole_lines: true
      @buffer.lines[@cursor.line] = nil
    else
      @selection\cut!

  copy: =>
    return @_copy_carets! if @view\has_extra_carets!
    if @selection.empty
      clipboard.push text: @current_line.text, whole_lines: true
    else
      @selection\copy!

  -- Several carets copy the text of each selection (the lines of the plain carets when nothing is selected). The
  -- clip keeps the parts: pasting into as many carets gives each caret its own part
  _caret_parts: =>
    buffer = @view.buffer
    parts = {}
    for r in *@view\caret_ranges!
      parts[#parts + 1] = buffer\sub(r.start, r.stop - 1) if r.stop > r.start
    return parts, false if #parts > 0

    seen = {}
    for r in *@view\caret_ranges!
      line = buffer\get_line_at_offset r.start
      continue if seen[line.nr]
      seen[line.nr] = true
      parts[#parts + 1] = line.text
    parts, true

  _copy_carets: =>
    parts, whole_lines = @_caret_parts!
    return if #parts == 0
    eol = @buffer.eol
    text = table.concat parts, eol
    text ..= eol if whole_lines and not text\ends_with eol
    clipboard.push text: text, :parts, :whole_lines

  _cut_carets: =>
    parts, whole_lines = @_caret_parts!
    return if #parts == 0
    @_copy_carets!
    if whole_lines
      buffer = @view.buffer
      lines = {}
      for r in *@view\caret_ranges!
        lines[buffer\get_line_at_offset(r.start).nr] = true
      nrs = [nr for nr in pairs lines]
      table.sort nrs, (a, b) -> a > b
      first = buffer\get_line(nrs[#nrs]).start_offset
      buffer\as_one_undo ->
        @buffer.lines[nr] = nil for nr in *nrs
      @view\clear_extra_carets!
      @view.selection\clear!
      @view.cursor.pos = math.min first, buffer.size + 1
    else
      @view\delete_selections!
    @_unfold_for_edit!

  -- paste into several carets: a clip of as many parts as there are carets goes part by part, any other
  -- text goes whole into every caret; lines copied as whole lines are put at the start of each caret's line
  _paste_carets: (clip) =>
    parts = clip.parts
    carets = @view\caret_ranges!
    if clip.whole_lines
      moved = {}
      for r in *carets
        line = @view.buffer\get_line_at_offset r.start
        moved[#moved + 1] = {pos: line.start_offset, anchor: line.start_offset, primary: r.primary}
      primary = nil
      extras = {}
      for m in *moved
        if m.primary
          primary = m
        else
          extras[#extras + 1] = {pos: m.pos, anchor: m.anchor}
      @view\set_extra_carets extras
      @view.selection\clear!
      @view.cursor.pos = primary.pos
      @view\insert_at_carets clip.text
    else
      n = 0
      text_for = ->
        n += 1
        if parts and #parts == #carets then parts[n] else clip.text
      @view\insert_at_carets text_for
    @_unfold_for_edit!

  cycle_case: =>
    _capitalize = (word) ->
      word\usub(1, 1).uupper .. word\usub(2).ulower

    _cycle_case = (text) ->
      is_lower = text.ulower == text
      is_upper = text.uupper == text
      if is_lower
        text.uupper
      elseif is_upper
        text\gsub '%S+', _capitalize
      else
        text.ulower

    if @selection.empty
      curword = @current_context.word
      curword.text = _cycle_case curword.text
    else
      anchor, cursor = @selection.anchor, @selection.cursor
      @selection.text = _cycle_case @selection.text
      @selection\set anchor, cursor

  forward_to_match: (str) =>
    pos = @current_line\ufind str, @cursor.column_index + 1, true
    @cursor.column_index = pos if pos

  backward_to_match: (str) =>
    rev_line = @current_line.text.ureverse
    cur_column = (rev_line.ulen - @cursor.column_index + 1)
    pos = rev_line\ufind str, cur_column + 1, true
    @cursor.column_index = (rev_line.ulen - pos) + 1 if pos

  show_popup: (popup, options = {}) =>
    error "Missing `popup` arg" unless popup
    if @completion_popup.showing
      return

    @remove_popup!
    if options.position != 'center'
      coords = @_get_popup_coordinates options.position
      popup\show @view\to_gobject!, pointing_to: coords
    else
      popup\show @view\to_gobject!, options

    @pop = :popup, :options

  remove_popup: =>
    if @pop
      if @pop.options.keep_alive
        @pop.popup\close!
      else
        @pop.popup\release!

      @pop = nil

  complete: =>
    return if @completion_popup.showing -- will handle the update itself
    @completion_popup\complete!
    @show_completion_popup!

  show_completion_popup: =>
    if not @completion_popup.empty
      @show_popup @completion_popup, {
        position: @completion_popup.position,
        persistent: true,
        keep_alive: true
      }

  -- (an undo or a redo ends the places of a code template first: its carets would not follow the text)
  undo: =>
    @template_session\finish! if @template_session
    if @buffer.can_undo
      @buffer\undo!
    else
      log.warn "Can't undo: already at oldest stored revision"

  redo: =>
    @template_session\finish! if @template_session
    @buffer\redo!

  scroll_up: =>
    @view.first_visible_line -= 1
    @view.cursor\ensure_in_view!

  scroll_down: =>
    @view.first_visible_line += 1
    @view.cursor\ensure_in_view!

  range_is_visible: (start_pos, end_pos) =>
    start_line = @buffer.lines\at_pos(start_pos).nr
    end_line = @buffer.lines\at_pos(end_pos).nr

    return start_line >= @line_at_top and end_line <= @line_at_bottom

  ensure_visible: (pos) =>
    return if @range_is_visible pos, pos

    line = @buffer.lines\at_pos(pos).nr
    if @line_at_top > line
      @line_at_top = max 1,  line - 2
    else
      @line_at_bottom = min #@buffer.lines, line + 2

  get_matching_brace: (pos, start_pos=1, end_pos=@buffer.length) =>
    byte_offset = @buffer\byte_offset
    pos = @_get_matching_brace(byte_offset(pos), byte_offset(start_pos), byte_offset(end_pos))
    return pos and @buffer\char_offset pos

  highlight: (hl, line_nr = nil) =>
    start_pos, end_pos = @buffer\resolve_span hl, line_nr
    highlight = hl.highlight or 'search'
    highlights.apply highlight, @buffer, start_pos, end_pos - start_pos

  -- private
  _show_buffer: (buffer, opts={}) =>
    @template_session\finish! if @template_session
    @clear_pointer_marks!
    @pointer_pos = nil
    @selection\remove!
    @remove_popup!

    if @_buf
      @_buf.properties.position = {
        pos: @cursor.pos,
        line_at_top: @line_at_top
      }
      @_buf\remove_view_ref @view
      unless @_is_previewing
        @_buf.last_shown = sys.time!

    @_is_previewing = opts.preview
    @_buf = buffer
    @indicator.title.label = make_title buffer

    if buffer.activity and buffer.activity.is_running!
      with @indicator.activity
        \start!
        \show!
    elseif rawget(@indicator, 'activity')
      with @indicator.activity
        \stop!
        \hide!

    @view.buffer = buffer._buffer

    @_set_config_settings!
    buffer\add_view_ref!

    old_pos = @cursor.pos
    local line_at_top
    pos = buffer.properties.position or 1

    if type(pos) == 'number'
      pos = max 1, min(pos, #buffer + 1)
      line_at_top = buffer.properties.line_at_top
      @cursor.pos = pos
    else
      line_at_top = pos.line_at_top
      @cursor\move_to pos

    if line_at_top
      @line_at_top = line_at_top
    else
      @line_at_center = @cursor.line

    if @cursor.pos != old_pos
      @_on_pos_changed!
    else
      @_update_position!

  refresh_variable: (name) =>
    value = @buffer.config[name]
    if aullar_config_vars[name]
      if @view.config[aullar_config_vars[name]] != value
        @view.config[aullar_config_vars[name]] = value
    elseif editor_config_vars[name]
      if @[editor_config_vars[name]] != value
        @[editor_config_vars[name]] = value
    else
      error "Invalid var #{name}"

  _set_config_settings: =>
    for name, _ in pairs editor_config_vars
      @refresh_variable name

    for name, _ in pairs aullar_config_vars
      @refresh_variable name

  _create_indicator: (indics, id) =>
    def = indicators[id]
    error 'Invalid indicator id "' .. id .. '"', 2 if not def
    y, x = def.placement\match('^(%w+)_(%w+)$')
    bar = y == 'top' and @header or @footer
    widget = def.factory and def.factory! or nil
    indic = bar\add x, id, widget
    indics[id] = indic
    indic

  _remove_indicator: (id) =>
    def = indicators[id]
    return unless def
    y = def.placement\match('^(%w+)_%w+$')
    bar = y == 'top' and @header or @footer
    bar\remove id
    @indicator[id] = nil

  _apply_to_line_modes: (method) =>
    lines = @active_lines

    mode = nil
    modes = [@buffer\mode_at line.start_pos for line in *lines]
    mode = modes[1]
    for other_mode in *modes
      if mode != other_mode
        mode = @buffer.mode
        break

    mode[method] mode, self if mode[method]

  _pos_from_coordinates: (x, y) =>
    byte_offset = @view\position_from_coordinates(x, y)
    if byte_offset
      @buffer\char_offset byte_offset

  _word_or_token_at: (pos) =>
    context = @buffer\context_at pos
    chunk = context.word
    chunk = context.token if chunk.empty
    chunk

  _expand_to_word_token_boundaries: (pos1, pos2) =>
    chunk1 = @_word_or_token_at pos1
    chunk2 = if pos2
      @_word_or_token_at pos2
    else
      chunk1
    if pos1 <= pos2
      chunk1.start_pos, chunk2.end_pos + 1
    else
      chunk1.end_pos + 1, chunk2.start_pos

  _expand_to_line_starts: (pos1, pos2) =>
    line1 = @buffer.lines\at_pos(pos1)
    line2 = @buffer.lines\at_pos(pos2)
    if pos1 <= pos2
      line1.start_pos, @_next_line_start(line2)
    else
      @_next_line_start(line1), line2.start_pos

  _next_line_start: (line) =>
    next_line = line.next
    if next_line
      next_line.start_pos
    else
      line.end_pos

  release: =>
    @template_session\finish! if @template_session
    @clear_pointer_marks!
    @buffer.last_shown = sys.time! unless @_is_previewing
    @buffer\remove_view_ref!
    @completion_popup\release!
    @view = nil
    @_buf = nil
    for i, e in pairs _editors
      _editors[i] = nil if e == self
    signal.emit 'editor-released', editor: self

  _on_key_press: (view, event) =>
    -- print "editor keypress"
    -- Escape that closes a popup does not also end the places of a code template
    closed_popup = event.key_name == 'escape' and @pop and @pop.popup.showing
    @remove_popup! if event.key_name == 'escape'

    if @pop
      if not @pop.popup.showing
        @remove_popup!
      else
        if @pop.popup.keymap
          return true if bindings.dispatch(event, 'popup', { @pop.popup.keymap }, @pop.popup)

        @remove_popup! if not @pop.options.persistent
    else
      @searcher\cancel!

    -- the places of a code template that was put in: Tab goes to the next, Shift+Tab to the previous, Escape ends them
    if @template_session
      return true if closed_popup
      return true if @template_session\on_key_press event

    return true if @_multi_key_press event

    -- a place of a template that is selected is replaced by what is typed: a bracket does not enclose it
    placeholder_selected = @template_session and not @selection.empty
    if not @view\has_extra_carets! and not bindings.is_capturing and not placeholder_selected and auto_pair.handle event, @
      @remove_popup!
      return true

    maps = { @buffer.keymap, @mode_at_cursor and @mode_at_cursor.keymap }
    return true if bindings.process event, 'editor', maps, self

  -- the gutter: a click reports the line, a mark per line ('breakpoint' for a breakpoint marker)
  _on_gutter_click: (view, args) =>
    if args.region == 'fold'
      @toggle_fold args.line
      return true
    signal.emit 'editor-gutter-click', editor: self, line: args.line, button: args.button
    true

  -- folds: a 'fold' marker runs from the start of the folded line to the end of the lines indented
  -- under it; while the marker exists those lines are hidden (aullar asks line_hidden)
  -- the indentation of a line, tabs counting as four columns
  _indent_of: (line) =>
    leading = line.text\match '^[ \t]*'
    #leading + #leading\gsub('[^\t]', '') * 3

  _fold_end: (line_nr) =>
    header = @buffer.lines[line_nr]
    return nil unless header and not header.is_empty
    indent = @_indent_of header
    last = nil
    nr = line_nr + 1
    while nr <= @view.buffer.nr_lines
      line = @buffer.lines[nr]
      unless line.is_empty
        break if @_indent_of(line) <= indent
        last = line
      nr += 1
    last and last.end_pos

  _fold_marker: (line_nr) =>
    line = @buffer.lines[line_nr]
    return nil unless line
    for m in *@buffer.markers\for_range(line.start_pos, line.start_pos + 1, name: 'fold')
      return m if m.start_offset == line.start_pos
    nil

  _line_hidden: (view, line_nr) =>
    line = @buffer.lines[line_nr]
    return false unless line
    for m in *@buffer.markers\for_range(line.start_pos, line.start_pos + 1, name: 'fold')
      return true if m.start_offset < line.start_pos
    false

  _gutter_fold: (view, line_nr) =>
    return 'closed' if @_fold_marker line_nr
    return 'open' if @_fold_end line_nr
    nil

  toggle_fold: (line_nr) =>
    marker = @_fold_marker line_nr
    if marker
      @buffer.markers\remove_for_range marker.start_offset, marker.start_offset + 1, name: 'fold'
    else
      end_offset = @_fold_end line_nr
      return false unless end_offset
      line = @buffer.lines[line_nr]
      @buffer.markers\add {{name: 'fold', start_offset: line.start_pos, end_offset: end_offset}}
    @_refresh_folds!
    true

  -- a cursor or selection hidden in a fold makes the fold open again when text is written there;
  -- the cursor stays where it is while the fold is closed, and the other folds stay closed
  _unfold_for_edit: =>
    view = @view
    positions = {view.cursor.pos}
    positions[#positions + 1] = view.selection.anchor unless view.selection.is_empty
    for c in *view\extra_carets!
      positions[#positions + 1] = c.pos
      positions[#positions + 1] = c.anchor
    changed = false
    for pos in *positions
      -- the positions are bytes of the view's buffer, the folds are found by characters
      changed = @_open_folds_at(view.buffer\char_offset pos) or changed
    @_refresh_folds! if changed

  -- opens the folds that hide the position, without refreshing the display; true if any opened
  _open_folds_at: (pos) =>
    line = @buffer.lines\at_pos pos
    changed = false
    for m in *@buffer.markers\for_range(line.start_pos, line.start_pos + 1, name: 'fold')
      if m.start_offset < line.start_pos
        @buffer.markers\remove_for_range m.start_offset, m.start_offset + 1, name: 'fold'
        changed = true
    changed

  -- going to a line (a search hit, a definition, the debugger stopping there) opens the folds around it
  reveal_line: (line_nr) =>
    line = @buffer.lines[line_nr]
    return unless line
    @_refresh_folds! if @_open_folds_at line.start_pos

  -- the line display is recreated, so the hidden state of every line is asked again
  _refresh_folds: =>
    d_lines = @view.display_lines
    for nr = 1, @view.buffer.nr_lines
      d_lines[nr] = nil
    @view\refresh_display from_line: 1, invalidate: true, gutter: true
    @view.gutter\refresh!

  -- the change of a line since the file was saved: 'added', 'changed', 'deleted', or nil
  _gutter_change: (view, line_nr) =>
    line = @buffer.lines[line_nr]
    return nil unless line
    for kind in *{'added', 'changed', 'deleted'}
      return kind if #@buffer.markers\for_range(line.start_pos, line.start_pos + 1, name: 'change-' .. kind) > 0
    nil

  _gutter_mark: (view, line_nr) =>
    line = @buffer.lines[line_nr]
    return nil unless line
    for _ in *@buffer.markers\for_range(line.start_pos, line.start_pos + 1, name: 'breakpoint')
      return 'breakpoint'
    nil

  -- the word at pos (the cursor moves there), nil if there is none
  _word_at: (pos) =>
    @cursor.pos = pos
    group = @current_context.word
    return nil if group.empty
    group.text

  _on_button_press: (view, event) =>
    @remove_popup!
    @template_session\finish! if @template_session
    @_gesture = nil
    gesture = @_multi_gesture event
    if gesture
      pos = @view\position_from_coordinates event.x, event.y, fuzzy: true
      @_begin_gesture gesture, pos if pos
      return true

    -- a gesture that the things under the mouse take (the frame said so with the marks of this place): they get it, not
    -- the editor. The gestures of the carets (Alt+click, Ctrl+Shift+click ...) were the editor's own, above.
    verb = click_verb event
    if verb and @_pointer_takes verb, event.x, event.y
      pos = @_char_at_coordinates event.x, event.y
      signal.emit 'editor-click', {
        editor: self, :pos, x: event.x, y: event.y, button: event.button, presses: event.nr_presses
        control: event.control, alt: event.alt, shift: event.shift, super: event.super
      }
      return true

    @view\clear_extra_carets!
    if event.button == 3
      -- a right click puts the cursor where the mouse is (unless it is in a selection)
      pos = @_pos_from_coordinates(event.x, event.y)
      @cursor.pos = pos if pos and @selection.empty
      return false

    if event.button == 1 and event.control and event.nr_presses == 1
      pos = @_pos_from_coordinates(event.x, event.y)
      word = pos and @_word_at(pos)
      if word
        line = @buffer.lines\at_pos pos
        signal.emit 'editor-ctrl-click', {editor: self, :word, line_text: line.text, column: pos - line.start_pos + 1}
        return true

    if event.button == 1
      @drag_press_nr_presses = event.nr_presses
      @drag_press_pos = @_pos_from_coordinates(event.x, event.y)

      if event.nr_presses == 2
        group = @current_context.word
        group = @current_context.token if group.empty

        unless group.empty
          @selection\set group.start_pos, group.end_pos + 1
          true

      elseif event.nr_presses == 3
        @selection\set @current_line.start_pos, @_next_line_start(@current_line)

    elseif event.button == 2
      text = clipboard.primary.text
      if text
        pos = @_pos_from_coordinates(event.x, event.y)
        @selection\remove!
        @cursor.pos = pos
        @insert text
        clipboard.primary.text = text

  _on_button_release: (view, event) =>
    @drag_press_nr_presses = nil
    if @_gesture
      @_gesture = nil
      return true

  _on_motion_event: (view, event) =>
    if @_gesture or @drag_press_nr_presses
      @clear_pointer_marks! -- a drag is no hover
    else
      @_track_pointer event.x, event.y

    if @_gesture
      pos = @view\position_from_coordinates event.x, event.y, fuzzy: true
      pos = 1 if not pos and event.y < 0
      @_drag_gesture pos if pos
      return true

    if @drag_press_nr_presses == 2 or @drag_press_nr_presses == 3
      pos = @_pos_from_coordinates(event.x, event.y)
      if pos
        sel_start, sel_end = @drag_press_pos, pos
        if @drag_press_nr_presses == 2
          sel_start, sel_end = @_expand_to_word_token_boundaries sel_start, sel_end
        elseif @drag_press_nr_presses == 3
          sel_start, sel_end = @_expand_to_line_starts sel_start, sel_end

        unless sel_start == sel_end
          @selection\set sel_start, sel_end
          true

  -- The character under the point (x, y) of the view as a position, nil when the point is not on one (the empty part of a
  -- line, below the text). The cursor goes between two characters, this is the character that the mouse is on.
  _char_at_coordinates: (x, y) =>
    byte_offset = @view\character_at_coordinates x, y
    byte_offset and @buffer\char_offset(byte_offset)

  -- Where the mouse rests: when it comes to another character, 'editor-hover' tells (pos is nil off the text). What can be
  -- clicked there is not known here, the frame finds it and answers with set_pointer_marks.
  _track_pointer: (x, y) =>
    pos = @_char_at_coordinates x, y
    return if pos == @pointer_pos
    @pointer_pos = pos
    @clear_pointer_marks! if @_pointer_marks and not @_pointer_covers pos
    signal.emit 'editor-hover', {editor: self, :pos, :x, :y}

  _on_pointer_leave: =>
    return unless @pointer_pos
    @pointer_pos = nil
    @clear_pointer_marks!
    signal.emit 'editor-hover', {editor: self, x: 0, y: 0}

  -- the marks hold (line, first column, column after the last) of the stretches the frame found clickable: whether pos is on one
  _pointer_covers: (pos) =>
    return false unless pos and @_pointer_marks
    line = @buffer.lines\at_pos pos
    return false unless line
    column = pos - line.start_pos + 1
    for mark in *@_pointer_marks
      return true if mark.line == line.nr and column >= mark.start and column < mark.stop
    false

  -- whether the things under the mouse take a gesture (a verb: ctrl_click, middle_click ...)
  _pointer_takes: (verb, x, y) =>
    return false unless @_pointer_marks and @_pointer_verbs and @_pointer_verbs[verb]
    @_pointer_covers @_char_at_coordinates(x, y)

  -- What the frame found at the mouse: marks are the stretches to underline, each {line, start, stop} (columns from 1, stop
  -- not part of it), cursor the name of the mouse cursor over them (pointer, help ...; nothing is the text cursor) and verbs
  -- a set of the gestures that the things there take (see click_verb). What was marked before is taken away.
  set_pointer_marks: (marks, cursor, verbs) =>
    @clear_pointer_marks!
    buffer = @buffer
    kept = {}
    for mark in *(marks or {})
      line = buffer.lines[mark.line]
      continue unless line and mark.stop > mark.start
      kept[#kept + 1] = mark
      highlights.apply 'pointer_link', buffer, line.start_pos + mark.start - 1, mark.stop - mark.start

    return if #kept == 0
    @_pointer_marks = kept
    @_pointer_verbs = verbs or {}
    @view\set_mouse_cursor cursor

  clear_pointer_marks: =>
    return unless @_pointer_marks
    @_pointer_marks = nil
    @_pointer_verbs = nil
    highlights.remove_all 'pointer_link', @buffer if @buffer
    @view\set_mouse_cursor 'text' if @view

  -- The mouse gestures that make several carets. The window manager of a desktop often keeps Alt for itself (to move
  -- a window), so every gesture has a second way:
  --   caret   Alt+click, or Ctrl+Shift+click: a caret where the mouse is (again to take it away); dragging
  --           makes the caret a selection
  --   column  Alt+Shift+drag, Ctrl+middle-drag, or a plain drag in column mode: a box of carets
  _multi_gesture: (event) =>
    return nil unless event.nr_presses == 1
    if event.button == 1
      return 'column' if event.alt and event.shift
      return 'caret' if event.alt or (event.control and event.shift)
      return 'column' if @column_mode and not (event.control or event.shift)
    elseif event.button == 2 and event.control
      return 'column'
    nil

  _begin_gesture: (gesture, pos) =>
    if gesture == 'column'
      @_gesture = {kind: 'column', anchor: pos}
      @_select_column pos, pos
      return

    extras = [{pos: c.pos, anchor: c.anchor} for c in *@view\extra_carets!]
    for i, c in ipairs extras
      if c.pos == pos and c.anchor == pos
        table.remove extras, i  -- a caret there is taken away
        @view\set_extra_carets extras
        return

    for c in *@_all_carets!
      return if c.pos == pos and c.anchor == pos

    extras[#extras + 1] = {pos: pos, anchor: pos}
    @view\set_extra_carets extras
    @_gesture = {kind: 'caret', anchor: pos, index: #extras}

  _drag_gesture: (pos) =>
    gesture = @_gesture
    if gesture.kind == 'column'
      @_select_column gesture.anchor, pos
    else
      extras = [{pos: c.pos, anchor: c.anchor} for c in *@view\extra_carets!]
      return unless extras[gesture.index]
      extras[gesture.index] = {:pos, anchor: gesture.anchor}
      @view\set_extra_carets extras

  -- a box of carets between two positions: on each line from the column of the first to the column of the second
  -- (a line that is shorter is cut at its end); the line of the second position holds the cursor
  _select_column: (anchor, pos) =>
    buffer = @view.buffer
    line_a, line_b = buffer\get_line_at_offset(anchor), buffer\get_line_at_offset(pos)
    return unless line_a and line_b
    column = (line, p) -> buffer\char_offset(p) - buffer\char_offset(line.start_offset)
    col_a, col_b = column(line_a, anchor), column(line_b, pos)
    left, right = min(col_a, col_b), max(col_a, col_b)

    extras, primary = {}, nil
    for nr = min(line_a.nr, line_b.nr), max(line_a.nr, line_b.nr)
      line = buffer\get_line nr
      first = buffer\char_offset line.start_offset
      length = line.text.ulen
      low = buffer\byte_offset first + min(left, length)
      high = buffer\byte_offset first + min(right, length)
      caret = if col_b >= col_a then {pos: high, anchor: low} else {pos: low, anchor: high}
      if nr == line_b.nr
        primary = caret
      else
        extras[#extras + 1] = caret

    @view\set_extra_carets extras
    @view.cursor.pos = primary.pos
    if primary.pos != primary.anchor
      @view.selection\set primary.anchor, primary.pos
    else
      @view.selection\clear!

  -- Column mode: a plain drag of the mouse makes a box of carets (for a desktop that keeps the modifier keys)
  toggle_column_mode: =>
    @column_mode = not @column_mode
    log.info(@column_mode and 'Column mode on: drag with the mouse to select a box' or 'Column mode off')

  -- Several carets: the cursor (the primary caret, listed last) and the extra carets of the view. A
  -- caret is a {pos, anchor} pair of byte positions, equal for a plain caret.
  -- The primary caret ends where its selection ends: Select All sets the selection and leaves the cursor where it was,
  -- and the commands for several carets must see the whole selection then, not an empty caret at the cursor.
  _all_carets: =>
    carets = [{pos: c.pos, anchor: c.anchor} for c in *@view\extra_carets!]
    selection = @view.selection
    pos = if selection.is_empty then @view.cursor.pos else selection.end_pos
    carets[#carets + 1] = {:pos, anchor: (selection.is_empty and pos) or selection.anchor, primary: true}
    carets

  -- the move applies to every caret; a plain move from a selection collapses it to its start or end
  _move_carets: (move, extend) =>
    move_fn, collapse = move[1], move[2]
    moved = {}
    for c in *@_all_carets!
      if not extend and collapse and c.anchor != c.pos
        pos = if collapse == 'start' then min(c.pos, c.anchor) else max(c.pos, c.anchor)
        moved[#moved + 1] = {pos: pos, anchor: pos, primary: c.primary}
      else
        @view.cursor.pos = c.pos
        move_fn @
        pos = @view.cursor.pos
        moved[#moved + 1] = {pos: pos, anchor: (extend and c.anchor) or pos, primary: c.primary}

    primary = nil
    for m in *moved
      primary = m if m.primary

    extras = {}
    for m in *moved
      continue if m.primary
      duplicate = m.pos == primary.pos and m.anchor == primary.anchor
      for e in *extras
        duplicate or= e.pos == m.pos and e.anchor == m.anchor
      extras[#extras + 1] = {pos: m.pos, anchor: m.anchor} unless duplicate

    @view\set_extra_carets extras
    @view.cursor.pos = primary.pos
    if primary.anchor != primary.pos
      @view.selection\set primary.anchor, primary.pos
    else
      @view.selection\clear!

  -- the keys while several carets are active: they move, delete and insert at every caret. Any other
  -- key ends the extra carets first, so its command works on the cursor alone
  _multi_key_press: (event) =>
    return false unless @view\has_extra_carets!

    -- text goes to the input method
    if event.character and not event.control and not event.alt
      first = event.character\byte 1
      return false if first and first >= 32 and first != 127

    key = (event.key_name or '')\lower!
    return false if key\match('^shift') or key\match('^control') or key\match('^alt') or key\match('^super') or key\match('^meta') or key\match('^hyper') or key\match('^iso_level') or key\match('^caps') or key\match('^num_lock')

    for name in *bindings.translate_key(event)
      return false if KEEPS_CARETS[name]
      if name == 'escape'
        @view\clear_extra_carets!
        return true

      extend = name\find('shift_', 1, true) != nil
      base = name\gsub 'shift_', ''
      if MULTI_MOVES[base]
        @_move_carets MULTI_MOVES[base], extend
        return true

      if base == 'backspace' or base == 'delete'
        @view\delete_at_carets base == 'backspace'
        @_unfold_for_edit!
        return true

      if base == 'return'
        @view\insert_at_carets((caret) -> @buffer.eol .. @view\indent_at(caret.start))
        @_unfold_for_edit!
        return true

      if name == 'tab'
        conf = @config_at_cursor
        @view\insert(if conf.use_tabs then '\t' else string.rep(' ', conf.indent))
        return true

    @view\clear_extra_carets!
    false

  -- Alt+click: a caret where the mouse is, or the extra caret there is taken away
  _toggle_extra_caret: (pos) =>
    extras = [{pos: c.pos, anchor: c.anchor} for c in *@view\extra_carets!]
    for i, c in ipairs extras
      if c.pos == pos and c.anchor == pos
        table.remove extras, i
        @view\set_extra_carets extras
        return

    for c in *@_all_carets!
      return if c.pos == pos and c.anchor == pos

    extras[#extras + 1] = {pos: pos, anchor: pos}
    @view\set_extra_carets extras

  -- Ctrl+Alt+Up and Down: a caret one line above the topmost or below the bottommost caret
  add_caret_above: => @_add_caret_vertically(-1)

  add_caret_below: => @_add_caret_vertically(1)

  _add_caret_vertically: (step) =>
    carets = @_all_carets!
    base = carets[1]
    for c in *carets
      base = c if (step < 0 and c.pos < base.pos) or (step > 0 and c.pos > base.pos)

    buffer = @view.buffer
    line = buffer\get_line_at_offset base.pos
    nr = @view.cursor\_visible_line(line.nr + step, step)
    return unless nr >= 1 and nr <= buffer.nr_lines

    target = buffer\get_line nr
    column = buffer\char_offset(base.pos) - buffer\char_offset(line.start_offset)
    pos = min(buffer\byte_offset(buffer\char_offset(target.start_offset) + column), target.start_offset + target.size)
    for c in *carets
      return if c.pos == pos and c.anchor == pos

    extras = [{pos: c.pos, anchor: c.anchor} for c in *@view\extra_carets!]
    extras[#extras + 1] = {pos: pos, anchor: pos}
    @view\set_extra_carets extras

  -- Alt+Shift+I: a caret at the end of each line of the selections (the selections go); a selection that ends at the
  -- start of a line does not reach that line
  split_selection_into_lines: =>
    buffer = @view.buffer
    result, changed = {}, false
    for c in *@_all_carets!
      first, last = min(c.pos, c.anchor), max(c.pos, c.anchor)
      line_a, line_b = buffer\get_line_at_offset(first), buffer\get_line_at_offset(last)
      if last > first and line_b.nr > line_a.nr
        changed = true
        at_start = last == line_b.start_offset
        last_nr = at_start and line_b.nr - 1 or line_b.nr
        for nr = line_a.nr, last_nr
          line = buffer\get_line nr
          pos = line.start_offset + line.size
          pos = last if nr == last_nr and not at_start
          result[#result + 1] = {:pos, anchor: pos, primary: c.primary and nr == last_nr}
      else
        result[#result + 1] = {pos: c.pos, anchor: c.anchor, primary: c.primary}

    return unless changed
    extras, primary = {}, nil
    for r in *result
      if r.primary
        primary = r
      else
        extras[#extras + 1] = {pos: r.pos, anchor: r.anchor}
    @view\set_extra_carets extras
    @view.cursor.pos = primary.pos
    if primary.anchor != primary.pos
      @view.selection\set primary.anchor, primary.pos
    else
      @view.selection\clear!

  -- whether the position is shown, not in a folded away line
  _visible_at: (pos) =>
    line = @view.buffer\get_line_at_offset pos
    line != nil and not @_line_hidden(nil, line.nr)

  -- Ctrl+Alt+J: the next occurrence of the selection joins the selections; with nothing selected the
  -- word at the cursor is selected first
  select_next_occurrence: =>
    text = @view.buffer.text
    carets = @_all_carets!
    primary = carets[#carets]
    if primary.pos == primary.anchor
      start, stop = Carets.word_range text, primary.pos
      if start
        @view.cursor.pos = stop
        @view.selection\set start, stop
      return

    first, last = min(primary.pos, primary.anchor), max(primary.pos, primary.anchor)
    needle = text\sub first, last - 1
    taken = (match) ->
      for c in *carets
        return true if Carets.overlaps({start: min(c.pos, c.anchor), stop: max(c.pos, c.anchor)}, match)
      false

    matches = [m for m in *Carets.occurrences(text, needle) when @_visible_at(m.start)]
    pick = nil
    for m in *matches
      if m.start >= last and not taken(m)
        pick = m
        break
    unless pick
      for m in *matches
        if not taken(m)
          pick = m
          break
    return unless pick

    extras = [{pos: c.pos, anchor: c.anchor} for c in *@view\extra_carets!]
    extras[#extras + 1] = {pos: primary.pos, anchor: primary.anchor}
    @view\set_extra_carets extras
    @view.cursor.pos = pick.stop
    @view.selection\set pick.start, pick.stop

  -- Ctrl+Alt+Shift+J: every occurrence of the selection (or of the word at the cursor) is selected, the
  -- one the cursor is on stays the primary selection
  select_all_occurrences: =>
    text = @view.buffer.text
    primary = @_all_carets![#@_all_carets!]
    if primary.pos == primary.anchor
      start, stop = Carets.word_range text, primary.pos
      return unless start
      primary = {pos: stop, anchor: start}

    first, last = min(primary.pos, primary.anchor), max(primary.pos, primary.anchor)
    needle = text\sub first, last - 1
    matches = [m for m in *Carets.occurrences(text, needle) when @_visible_at(m.start)]
    return if #matches == 0

    main = matches[1]
    for m in *matches
      main = m if m.start == first

    extras = {}
    for m in *matches
      extras[#extras + 1] = {pos: m.stop, anchor: m.start} unless m == main
    @view\set_extra_carets extras
    @view.cursor.pos = main.stop
    @view.selection\set main.start, main.stop

  _on_pos_changed: =>
    @_update_position!
    @_brace_highlight!
    if @pop and @pop.popup.on_pos_changed
      @pop.popup\on_pos_changed @cursor

    signal.emit 'cursor-changed', editor: self, cursor: @cursor
    mode = @mode_at_cursor
    if mode.on_cursor_changed
      mode\on_cursor_changed @, @cursor

  _get_matching_brace: (byte_pos, start_pos, end_pos) =>
    buffer = @view.buffer
    return if byte_pos < 1 or byte_pos > buffer.size

    auto_pairs = @buffer\mode_at(buffer\char_offset byte_pos).auto_pairs
    return unless auto_pairs

    cur_char = buffer\sub byte_pos, byte_pos
    matching_close = auto_pairs[cur_char]

    local matching_open
    for k, v in pairs auto_pairs
      if v == cur_char
        matching_open = k
        break

    matching = matching_close or matching_open
    return unless matching and matching != cur_char

    if matching_close
        return buffer\pair_match_forward(byte_pos, matching_close, end_pos)
    else
        return buffer\pair_match_backward(byte_pos, matching_open, start_pos)

  _brace_highlight: =>
    return unless @view.showing

    {:buffer, :cursor} = @view

    if @_brace_highlighted
      buffer.markers\remove name: 'brace_highlight'
      @_brace_highlighted = false

    should_highlight = @config_at_cursor.matching_braces_highlighted
    return unless should_highlight
    auto_pairs = @mode_at_cursor.auto_pairs
    return unless auto_pairs

    highlight_braces = (pos1, pos2, flair) ->
      buffer.markers\add {
        {
          name: 'brace_highlight',
          :flair,
          start_offset: pos1,
          end_offset: pos1 + 1
        },
        {
          name: 'brace_highlight',
          :flair,
          start_offset: pos2,
          end_offset: pos2 + 1
        },
      }
      @_brace_highlighted = true

    pos = cursor.pos

    match_pos = @_get_matching_brace pos - 1
    if match_pos
      highlight_braces match_pos, pos - 1, 'brace_highlight_secondary'

    match_pos = @_get_matching_brace pos
    if match_pos
      highlight_braces match_pos, pos, 'brace_highlight'

  _update_position: =>
    pos = @cursor.line .. ':' .. @cursor.column
    @indicator.position.label = pos

  _get_popup_coordinates: (pos = @cursor.pos) =>
    pos = @buffer\byte_offset pos
    coordinates = @view\coordinates_from_position pos
    unless coordinates
      pos = @buffer.lines[@line_at_top].start_pos
      coordinates = @view\coordinates_from_position pos

    coordinates

  _on_focus: (args) =>
    howl.app.editor = self
    @has_focus = true
    signal.emit 'editor-focused', editor: self
    false

  _on_focus_lost: (args) =>
    @has_focus = false
    @remove_popup!
    signal.emit 'editor-defocused', editor: self
    false

  _on_insert_at_cursor: (_, args) =>
    @_unfold_for_edit!
    return if @view\has_extra_carets!
    params = moon.copy args
    params.editor = self
    return if signal.emit('insert-at-cursor', params) == signal.abort
    return if @mode_at_cursor.on_insert_at_cursor and @mode_at_cursor\on_insert_at_cursor(params, self)

    triggers = @buffer.completion_triggers
    is_trigger = triggers and triggers[args.text]

    if @pop
      popup = @pop.popup
      popup\on_insert_at_cursor(self, params) if popup.on_insert_at_cursor
      -- a trigger character closes an open completion popup, but should
      -- also start a new completion
      return unless is_trigger and popup == @completion_popup and not popup.showing
      @remove_popup!

    if args.text.ulen == 1
      config = @config_at_cursor
      return unless config.complete != 'manual'
      unless is_trigger
        return unless #@current_context.word_prefix >= config.completion_popup_after
      skip_styles = config.completion_skip_auto_within
      if skip_styles
        cur_style = @current_context.style
        return if not cur_style
        for skip_style in *skip_styles
          return if cur_style\match skip_style

      @complete!
      true

  _on_delete_back: (_, args) =>
    @_unfold_for_edit!
    if @pop
      params = text: args.text, editor: self, at_pos: @buffer\char_offset(args.pos)
      @pop.popup\on_delete_back self, params if @pop.popup.on_delete_back

  _on_scroll: =>
    -- return unless @pop and @pop.popup.showing
    -- coords = @_get_popup_coordinates @pop.options.position
    -- @pop.popup\move_to coords.x, coords.y

-- Default indicators

with Editor
  .register_indicator 'title', 'top_left'
  .register_indicator 'position', 'bottom_right'
  .register_indicator 'processes', 'bottom_right'
  .register_indicator 'activity', 'top_right', -> Gtk.Spinner!
  .register_indicator 'inspections', 'bottom_left'

-- Config variables

with config
  .define
    name: 'tab_width'
    description: 'The width of a tab, in number of characters'
    default: 4
    type_of: 'number'

  .define
    name: 'use_tabs'
    description: 'Whether to use tabs for indentation, and not only spaces'
    default: false
    type_of: 'boolean'

  .define
    name: 'indent'
    description: 'The number of characters to use for indentation'
    default: 2
    type_of: 'number'

  .define
    name: 'tab_indents'
    description: 'Whether tab indents within whitespace'
    default: true
    type_of: 'boolean'

  .define
    name: 'backspace_unindents'
    description: 'Whether backspace unindents within whitespace'
    default: true
    type_of: 'boolean'

  .define
    name: 'completion_popup_after'
    description: 'Show completion after this many characters'
    default: 2
    type_of: 'number'

  .define
    name: 'completion_skip_auto_within'
    description: 'Do not popup auto completions when inside these styles'
    default: nil
    type_of: 'string_list'
    options: {
      { 'string', 'Do not auto-complete within strings' },
      { 'comment', 'Do not auto-complete within comments' },
      { 'comment, string', 'Do not auto-complete within strings or comments' },
    }

  .define
    name: 'indentation_guides'
    description: 'Controls whether indentation guides are shown'
    default: 'on'
    options: {
      { 'none', 'No indentation guides are shown' }
      { 'on', 'Indentation guides are shown' }
    }

  .define
    name: 'edge_column'
    description: 'Shows an edge line at the specified column, if set'
    default: nil
    type_of: 'number'

  .define
    name: 'line_wrapping'
    description: 'Controls how lines are wrapped if necessary'
    default: 'word'
    options: {
      { 'none', 'Lines are not wrapped' }
      { 'word', 'Lines are wrapped on word boundaries' }
      { 'character', 'Lines are wrapped on character boundaries' }
    }

  .define
    name: 'line_wrapping_navigation'
    description: 'Controls how wrapped lines are navigated'
    default: 'visual'
    options: {
      { 'real', 'Lines are navigated by real lines' }
      { 'visual', 'Lines are navigated by visual (wrapped) lines' }
    }

  .define
    name: 'line_wrapping_symbol'
    description: 'The symbol used for indicating a line wrap'
    type_of: 'string'
    default: '⏎'

  .define
    name: 'horizontal_scrollbar'
    description: 'Whether horizontal scrollbars are shown'
    default: true
    type_of: 'boolean'

  .define
    name: 'vertical_scrollbar'
    description: 'Whether vertical scrollbars are shown'
    default: true
    type_of: 'boolean'

  .define
    name: 'cursor_line_highlighted'
    description: 'Whether the cursor line is highlighted'
    default: true
    type_of: 'boolean'

  .define
    name: 'matching_braces_highlighted'
    description: 'Whether matching braces are highlighted'
    default: true
    type_of: 'boolean'

  .define
    name: 'line_numbers'
    description: 'Whether line numbers are shown'
    default: true
    type_of: 'boolean'

  .define
    name: 'cursor_blink_interval'
    description: 'The rate at which the cursor blinks (ms, 0 disables)'
    default: 500
    type_of: 'number'

  .define
    name: 'cursor_style'
    description: 'The shape of the cursor and of the extra carets'
    default: 'line'
    options: {
      { 'line', 'A thin vertical line before the character' }
      { 'block', 'A block over the character' }
      { 'underline', 'A line under the character' }
    }

  .define
    name: 'scroll_speed_y'
    description: 'A percentage value determining the vertical mouse scrolling speed'
    default: 250
    type_of: 'number'

  .define
    name: 'scroll_speed_x'
    description: 'A percentage value determining the horizontal mouse scrolling speed'
    default: 250
    type_of: 'number'

  .define
    name: 'line_padding'
    description: 'Extra spacing above and below each line'
    default: 0
    type_of: 'number'

  .define
    name: 'undo_limit'
    description: 'Per buffer limit of undo revisions to keep'
    default: 200
    type_of: 'number'
    scope: 'global'

  for watched_property, _ in pairs aullar_config_vars
    .watch watched_property, apply_variable

  for watched_property, _ in pairs editor_config_vars
    .watch watched_property, apply_variable

  for global_var in *{
    'undo_limit',
    'font_size'
  }
    .watch global_var, apply_global_variable

-- Commands
for cmd_spec in *{
  { 'newline', 'Add a new line at the current position', 'newline' }
  { 'comment', 'Comment the selection or current line', 'comment' }
  { 'uncomment', 'Uncomment the selection or current line', 'uncomment' }
  { 'toggle-comment', 'Comment or uncomment the selection or current line', 'toggle_comment' }
  { 'delete-line', 'Delete the current line', 'delete_line' }
  { 'cut-to-end-of-line', 'Cut to the end of line', 'delete_to_end_of_line' }
  { 'delete-to-end-of-line', 'Delete to the end of line', 'delete_to_end_of_line', no_copy: true }
  { 'copy-line', 'Copy the current line to the clipboard', 'copy_line' }
  { 'paste', 'Paste the contents of the clipboard at the current position', 'paste' }
  { 'smart-tab', 'Insert tab or shift selected text right', 'smart_tab' }
  { 'smart-back-tab', 'Move to previous tab stop or shifts text left', 'smart_back_tab' }
  { 'delete-back', 'Delete one character back', 'delete_back' }
  { 'delete-back-word', 'Delete one word back', 'delete_back_word' }
  { 'delete-forward', 'Delete one character forward', 'delete_forward' }
  { 'delete-forward-word', 'Delete one word forward', 'delete_forward_word' }
  { 'shift-right', 'Shift the selected lines, or the current line, right', 'shift_right' }
  { 'shift-left', 'Shift the selected lines, or the current line, left', 'shift_left' }
  { 'indent', 'Indent the selected lines, or the current line', 'indent' }
  { 'indent-all', 'Indent the entire buffer', 'indent_all' }
  { 'join-lines', 'Join the current line with the line below', 'join_lines' }
  { 'complete', 'Start completion at cursor', 'complete' }
  { 'undo', 'Undo last edit for the current editor', 'undo' }
  { 'redo', 'Redo last undo for the current editor', 'redo' }
  { 'scroll-up', 'Scroll one line up', 'scroll_up' }
  { 'scroll-down', 'Scroll one line down', 'scroll_down' }
  { 'duplicate-current', 'Duplicate the selection or current line', 'duplicate_current' }
  { 'cut', 'Cut the selection or current line to the clipboard', 'cut' }
  { 'copy', 'Copy the selection or current line to the clipboard', 'copy' }
  { 'cycle-case', 'Change case for current word or selection', 'cycle_case' }
  { 'select-next-occurrence', 'Select the next occurrence of the selection, or of the word at the cursor', 'select_next_occurrence' }
  { 'select-all-occurrences', 'Select all occurrences of the selection, or of the word at the cursor', 'select_all_occurrences' }
  { 'add-caret-above', 'Add a caret above the topmost caret', 'add_caret_above' }
  { 'add-caret-below', 'Add a caret below the bottommost caret', 'add_caret_below' }
  { 'split-selection-into-lines', 'Put a caret at the end of each selected line', 'split_selection_into_lines' }
  { 'toggle-column-mode', 'Column mode: a drag of the mouse selects a box', 'toggle_column_mode' }
}
  args = { select 4, table.unpack cmd_spec }
  command.register
    name: "editor-#{cmd_spec[1]}"
    description: cmd_spec[2]
    handler: -> howl.app.editor[cmd_spec[3]] howl.app.editor, table.unpack args

for sel_cmd_spec in *{
  { 'select-all', 'Selects all text' }
}
  command.register
    name: "editor-#{sel_cmd_spec[1]}"
    description: sel_cmd_spec[2]
    handler: -> howl.app.editor.selection[sel_cmd_spec[1]\gsub '-', '_'] howl.app.editor.selection

-- signals

signal.register 'before-buffer-switch',
  description: 'Signaled right before a buffer is set for an editor'
  parameters:
    editor: 'The editor for which the buffer is being set'
    current_buffer: 'The current buffer for the editor'
    new_buffer: 'The new buffer that will be set for the editor'

signal.register 'after-buffer-switch',
  description: 'Signaled right after a buffer has been set for an editor'
  parameters:
    editor: 'The editor for which the buffer was set'
    current_buffer: 'The new buffer that was set for the editor'
    old_buffer: 'The buffer that was previously set for the editor'

signal.register 'preview-opened',
  description: 'Signaled right after a preview buffer was opened in an editor'
  parameters:
    editor: 'The editor for which the preview was opened'
    current_buffer: 'The current non-preview buffer associated with the editor'
    preview_buffer: 'The new preview buffer that is open in the editor'

signal.register 'preview-closed',
  description: 'Signaled right after a preview buffer has been removed for an editor'
  parameters:
    editor: 'The editor for which the preview was opened'
    current_buffer: 'The original buffer that was restored for the editor'
    preview_buffer: 'The preview buffer that was previously open in the editor'

signal.register 'editor-focused',
  description: 'Signaled right after an editor has received focus'
  parameters:
    editor: 'The editor that received focus'

signal.register 'editor-defocused',
  description: 'Signaled right after an editor has lost focus'
  parameters:
    editor: 'The editor that lost focus'

signal.register 'editor-released',
  description: 'Signaled right after an editor was released'
  parameters:
    editor: 'The editor that is being released'

signal.register 'editor-ctrl-click',
  description: 'Signaled when the left button is clicked with Ctrl in an editor, after the cursor moved to the word'
  parameters:
    editor: 'The editor that was clicked'
    word: 'The word under the mouse'

signal.register 'editor-click',
  description: 'Signaled when a mouse gesture is taken by the things under the mouse (see Editor.set_pointer_marks)'
  parameters:
    editor: 'The editor that was clicked'
    pos: 'The position of the character under the mouse'
    x: 'The x of the mouse in the view'
    y: 'The y of the mouse in the view'
    button: 'The mouse button'
    presses: 'How many presses (2 is a double click)'
    control: 'Whether Ctrl was held'
    alt: 'Whether Alt was held'
    shift: 'Whether Shift was held'
    super: 'Whether Super was held'

signal.register 'editor-hover',
  description: 'Signaled when the mouse comes to another character of an editor, or leaves it'
  parameters:
    editor: 'The editor that the mouse is over'
    pos: 'The position of the character under the mouse, nil when it is on none'
    x: 'The x of the mouse in the view'
    y: 'The y of the mouse in the view'

signal.register 'editor-gutter-click',
  description: 'Signaled when the gutter of an editor is clicked, on the line of the click'
  parameters:
    editor: 'The editor whose gutter was clicked'
    line: 'The line number that was clicked'
    button: 'The mouse button'

signal.register 'insert-at-cursor',
  description: 'Signaled right after text has been inserted into an editor at the cursor position'
  parameters:
    editor: 'The editor for which the text was inserted'
    text: 'The inserted text'

signal.register 'cursor-changed',
  description: 'Signaled right after the cursor position has changed'
  parameters:
    editor: 'The editor for which the text was inserted'
    cursor: 'The cursor object'

return Editor
