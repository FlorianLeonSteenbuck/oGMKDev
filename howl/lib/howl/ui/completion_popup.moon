-- Copyright 2012-2015 The Howl Developers
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

{:MenuPopup, :style} = howl.ui
{:Completer} = howl
{:abs} = math

is_character = (event) ->
  event.text and event.text.ulen == 1 and event.text\umatch r'[\\pL_]'

-- the columns of a list of completions: the text of each, and when a completion says more (the description of a code
-- template) a second column that is styled as a comment
columns_for = (items, text_style) ->
  for item in *items
    if type(item) == 'table' and #item > 1
      return { { style: text_style }, { style: 'comment' } }
  { { style: text_style } }

class CompletionPopup extends MenuPopup
  -- completions are offered while typing, and shouldn't draw attention
  selection_flair: false

  new: (editor) =>
    error('Missing argument #1: editor', 3) if not editor
    @editor = editor
    @items = {}
    super {}, @\_on_completed

  @property position: get: => @completer and @completer.start_pos or nil
  @property empty: get: => #@items == 0

  complete: =>
    return if @showing
    @_init_completer!
    @_get_completions!

  close: =>
    @completer = nil
    super!

  on_insert_at_cursor: (editor, args) =>
    return unless @completer
    unless is_character args
      @close!
      return

    @_get_completions!
    @_insert_pos = editor.cursor.pos

    if #@items > 0
      @resize!
    else
      @close!

  on_delete_back: (editor, args) =>
    return unless @completer
    if args.at_pos < @completer.start_pos or editor.current_line != @completer.line
      @close!
      return

  on_pos_changed: (cursor) =>
    if abs(cursor.pos - @_insert_pos) > 1
      @close!

  _init_completer: =>
    @_insert_pos = @editor.cursor.pos
    completer = Completer @editor.buffer, @_insert_pos
    completer.on_update = -> @_on_completer_update completer
    @completer = completer
    @_text_style = style.at_pos(@editor.buffer, @completer.start_pos) or 'default'
    @list.columns = { { style: @_text_style } }

  -- invoked when an asynchronous completer has new completions
  _on_completer_update: (completer) =>
    return unless @completer == completer
    editor = @editor
    -- ignore the update if the cursor has since left the word being completed
    if completer.buffer != editor.buffer or
        editor.buffer\context_at(editor.cursor.pos).word.start_pos != completer.start_pos
      @close!
      return

    @_get_completions!
    if @showing
      if #@items > 0
        @resize!
      else
        @close!
    elseif #@items > 0
      editor\show_completion_popup!

  _get_completions: =>
    @items, @highlight_matches_for = @completer\complete @editor.cursor.pos
    @list.columns = columns_for @items, @_text_style or 'default'
    @refresh!

  _on_completed: (item) =>
    editor = @editor
    pos = @completer\accept item, editor.cursor.pos, editor
    -- a completion that puts itself in (a code template) has left the cursor, or the place that is selected, where it
    -- belongs
    editor.cursor.pos = pos unless type(item) == 'table' and item.insert
    true

return CompletionPopup
