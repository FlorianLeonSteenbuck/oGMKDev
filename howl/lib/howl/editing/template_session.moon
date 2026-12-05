-- The places of a code template that was just expanded: Tab goes from one to the next, and a place that the template
-- has more than once (the same ${name}) is edited in all of them at the same time.
--
-- A template session starts when a template was put in (howl.editing.templates). It keeps the places as ranges of
-- characters and moves them with every edit of the buffer, whoever makes it, so the ranges are right after typing, an
-- undo, or the edits of several carets. The first place is selected; typing replaces it. A place that sits in the text
-- more than once is selected in all of them: they are the carets of a multiple selection (the extra carets of the view),
-- and what is typed goes to every one.
--
-- Keys while a session is active (the editor asks the session first, see Editor._on_key_press):
--
--   Tab          the next place; after the last one the cursor goes to where $0 was and the session ends
--   Shift+Tab    the previous place
--   Escape       ends the session where the cursor is
--
-- A mouse click, another buffer in the editor, an undo or redo, or the cursor leaving the template end the session as
-- well. The places that are not the current one are outlined (the 'template_field' flair) while the session lasts.

{:bindings, :signal} = howl
{:highlight} = howl.ui
{:max, :min} = math
append = table.insert

highlight.define_default 'template_field', {
  type: highlight.ROUNDED_RECTANGLE
  foreground: '#5b9bd5'
  foreground_alpha: 0.9
  background: '#5b9bd5'
  background_alpha: 0.18
  line_width: 1
}

-- a range {start, stop} of characters (the stop is not part of it) after count characters were put in at position at.
-- The current place grows when the text goes in it or at its ends, as it does while it is typed in; another place moves
-- when the text goes before it or at its start, and grows when the text goes into it.
after_insert = (range, at, count, current) ->
  if current
    if at < range.start
      range.start += count
      range.stop += count
    elseif at <= range.stop
      range.stop += count
  else
    if at <= range.start
      range.start += count
      range.stop += count
    elseif at < range.stop
      range.stop += count

-- a range after count characters were taken out from position at: what lay behind them moves up, and a range that
-- held some of them gets shorter
after_delete = (range, at, count) ->
  range.start -= max(0, min(count, range.start - at))
  range.stop -= max(0, min(count, range.stop - at))

-- a position (a point, like the place of $0) after an insert or a delete
point_after_insert = (pos, at, count) -> at <= pos and pos + count or pos
point_after_delete = (pos, at, count) -> pos - max(0, min(count, pos - at))

class TemplateSession
  -- editor: the editor that has the text; start: the position of the first character of the text that was put in;
  -- text: that text; cursor: the offset of $0 in it, in characters; fields: the places, a list of {name, start, stop}
  -- with offsets in characters from the start of the text. Places of the same name make one stop of the session.
  new: (@editor, start, text, cursor, fields) =>
    @buffer = @editor.buffer
    @stops = {}
    by_name = {}
    for field in *fields
      stop = by_name[field.name]
      unless stop
        stop = {name: field.name, ranges: {}}
        by_name[field.name] = stop
        append @stops, stop
      append stop.ranges, {start: start + field.start, stop: start + field.stop}

    @final = start + cursor
    @region = {start: start, stop: start + text.ulen}
    @current = 0
    @active = false

  -- the first stop is selected and the session listens to the edits of the buffer
  begin: =>
    return false if #@stops == 0
    previous = @editor.template_session
    previous\finish! if previous and previous != self
    @editor.template_session = self
    @active = true
    @_connect!
    @_go 1
    true

  -- the text in the places of stop i (one string for each place)
  texts: (i = @current) =>
    stop = @stops[i]
    return {} unless stop
    [@buffer\sub(r.start, r.stop - 1) for r in *stop.ranges]

  -- the places of stop i as {start, stop} pairs, in the order of the text
  places: (i = @current) =>
    stop = @stops[i]
    return {} unless stop
    [{r.start, r.stop} for r in *stop.ranges]

  next: =>
    if @current < #@stops
      @_go @current + 1
    else
      @finish true
    true

  previous: =>
    @_go @current - 1 if @current > 1
    true

  -- ends the session: the carets of the places go (the cursor stays, or goes to where $0 was when to_final), and the
  -- outlines of the other places are removed
  finish: (to_final = false) =>
    return unless @active
    @active = false
    @_disconnect!
    editor = @editor
    editor.template_session = nil if editor.template_session == self
    highlight.remove_all 'template_field', @buffer
    editor.view\clear_extra_carets!
    editor.selection\remove! unless editor.selection.empty
    if to_final
      editor.cursor.pos = max(1, min(@final, @buffer.length + 1))

  -- the key press as the editor gives it to the session: true when the session handled it
  on_key_press: (event) =>
    return false unless @active
    unless @_inside!
      @finish!
      return false

    for name in *bindings.translate_key(event)
      return @next! if name == 'tab'
      return @previous! if name == 'shift_tab'
      if name == 'escape'
        @finish!
        return true

    false

  -- the cursor is in the text of the template
  _inside: =>
    pos = @editor.cursor.pos
    pos >= @region.start and pos <= @region.stop

  _go: (index) =>
    @current = index
    @_select @stops[index]
    @_outline!

  -- the stop is selected: the first place is the selection of the cursor, the others are extra carets with selections
  _select: (stop) =>
    editor, buffer = @editor, @buffer
    ranges = stop.ranges
    first = ranges[1]
    extras = {}
    for i = 2, #ranges
      range = ranges[i]
      extras[#extras + 1] = {pos: buffer\byte_offset(range.stop), anchor: buffer\byte_offset(range.start)}

    if first.stop > first.start
      editor.selection\set first.start, first.stop
    else
      editor.selection\remove!
      editor.cursor.pos = first.start

    editor.view\set_extra_carets extras

  -- the places that are not the current stop, outlined; zero width places cannot be seen
  _outline: =>
    buffer = @buffer
    highlight.remove_all 'template_field', buffer
    for i, stop in ipairs @stops
      continue if i == @current
      for range in *stop.ranges
        if range.stop > range.start and range.stop <= buffer.length + 1
          highlight.apply 'template_field', buffer, range.start, range.stop - range.start

  _inserted: (at, count) =>
    return if count == 0
    for i, stop in ipairs @stops
      for range in *stop.ranges
        after_insert range, at, count, i == @current
    after_insert @region, at, count, true
    @final = point_after_insert @final, at, count

  _deleted: (at, count) =>
    return if count == 0
    for stop in *@stops
      for range in *stop.ranges
        after_delete range, at, count
    after_delete @region, at, count
    @final = point_after_delete @final, at, count

  _connect: =>
    buffer = @buffer
    @_handlers = {
      ['text-inserted']: (args) ->
        return unless args.buffer == buffer
        return @finish! if args.part_of_revision
        @_inserted args.at_pos, args.text.ulen
        @_outline!
      ['text-deleted']: (args) ->
        return unless args.buffer == buffer
        return @finish! if args.part_of_revision
        @_deleted args.at_pos, args.text.ulen
        @_outline!
      -- a replacement is the removal of the old text and the insertion of the new one at the same place
      ['text-changed']: (args) ->
        return unless args.buffer == buffer
        return @finish! if args.part_of_revision
        @_deleted args.at_pos, (args.prev_text or '').ulen
        @_inserted args.at_pos, (args.text or '').ulen
        @_outline!
    }
    signal.connect name, handler for name, handler in pairs @_handlers

  _disconnect: =>
    return unless @_handlers
    signal.disconnect name, handler for name, handler in pairs @_handlers
    @_handlers = nil

return {
  :TemplateSession
  :after_insert
  :after_delete
}
