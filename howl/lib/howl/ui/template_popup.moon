-- Copyright 2024 oGMKDev
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

-- The code templates that begin with the word before the cursor: a list of their triggers and descriptions, and beside it
-- a big box with the whole text of the selected template, as it will be put in. Its places (the ${name:default} parts) are
-- outlined, the same flair that outlines them in the editor once the template is in, and a bar stands where the cursor
-- will go ($0). Up and Down choose another template; Tab, Enter and a second Ctrl+Space put the chosen one in; any other
-- key that is not a letter closes the popup.

Gtk = require 'ljglibs.gtk'
{:highlight, :List, :ListWidget, :MenuPopup, :Popup, :TextWidget} = howl.ui
{:max} = math

-- the box shows at most this many lines of a template; a longer one ends in a line with an ellipsis
MAX_LINES = 24
-- the room of the border and the padding of the box (the rule .template-preview of the theme's css)
BOX_EXTRA = 14
-- the mark for the place of $0
CURSOR_MARK = '│'

-- the text that the box shows for a template, and where its places are: the text with the defaults in place and a bar
-- where $0 is, the places as {start, stop} offsets in characters from 0 (the stop is not part of the place), and the
-- offset of the bar, or nil when the template does not say where the cursor goes
preview_of = (template) ->
  text, cursor, fields = howl.editing.templates.expand template.body
  mark = template.body\find('$0', 1, true) and cursor or nil
  places = [{start: f.start, stop: f.stop} for f in *fields]

  if mark
    text = text\usub(1, mark) .. CURSOR_MARK .. text\usub(mark + 1)
    for place in *places
      place.start += 1 if place.start >= mark
      place.stop += 1 if place.stop > mark

  lines = [line for line in (text .. '\n')\gmatch '([^\n]*)\n']
  if #lines > MAX_LINES
    kept = table.concat [lines[i] for i = 1, MAX_LINES - 1], '\n'
    limit = kept.ulen
    text = kept .. '\n…'
    lines = [line for line in (text .. '\n')\gmatch '([^\n]*)\n']
    mark = nil if mark and mark >= limit
    places = [place for place in *places when place.start < limit]
    for place in *places
      place.stop = math.min place.stop, limit

  {:text, :places, :mark, :lines}

class TemplatePopup extends Popup
  -- the templates is a list of {trigger, body, description}; the callback is called with the chosen one, and the popup
  -- closes when it returns true
  new: (@editor, @templates, @callback) =>
    error('Missing argument #1: editor', 3) unless @editor
    error('Missing argument #2: templates', 3) unless @templates
    error('Missing argument #3: callback', 3) unless @callback

    @items = [{t.trigger, t.description or '', template: t} for t in *@templates]
    @list = List (-> @items), on_selection_change: -> @_on_selection_change!
    @list.columns = {{style: 'keyword'}, {style: 'comment'}}
    @list_widget = ListWidget @list, auto_fit_width: true
    @list_widget\show!

    @preview = TextWidget {}
    @preview.can_focus = false
    @preview\show!
    @frame = Gtk.Box Gtk.ORIENTATION_VERTICAL, 0
    @frame.css_classes = {'template-preview'}
    @frame\append @preview\to_gobject!

    @box = Gtk.Box Gtk.ORIENTATION_HORIZONTAL, 0
    @box\append @list_widget\to_gobject!
    @box\append @frame

    @_fill_preview @list.selection
    super @box, {width: @_total_width!, height: @_total_height!, css_class: 'action-popup'}

  @property empty: get: => #@items == 0

  -- the template that is selected, and its trigger
  @property selected: get: =>
    item = @list.selection
    item and item.template

  -- the lines of the box, and the places in them as {start, stop} offsets from 0 in the characters of the text
  @property preview_text: get: => @preview.text
  @property preview_places: get: => @_places

  choose: =>
    template = @selected
    return unless template
    -- (self.callback: the callback is a function, not a method)
    @close! if self.callback template

  select_next: => @list\select_next!
  select_prev: => @list\select_prev!

  resize: =>
    super @_total_width!, @_total_height!

  on_insert_at_cursor: (editor, args) =>
    @close!

  on_delete_back: (editor, args) =>
    @close!

  _total_width: => @list_widget.width + BOX_EXTRA + @preview.width
  _total_height: => max @list_widget.height, @preview.height

  -- (the selected row is marked by the list itself, with its list_selection flair)
  _on_selection_change: =>
    if @preview
      @_fill_preview @list.selection
      @resize! if @showing

  _fill_preview: (item) =>
    template = item and item.template
    return unless template
    shown = preview_of template
    buffer = @preview.buffer
    highlight.remove_all 'template_field', buffer
    buffer.text = shown.text
    @_places = shown.places
    for place in *shown.places
      if place.stop > place.start
        highlight.apply 'template_field', buffer, place.start + 1, place.stop - place.start

    if shown.mark
      buffer\style shown.mark + 1, shown.mark + 1, 'special'

    @preview.visible_rows = max 1, #shown.lines
    @preview\adjust_width_to_fit!

  keymap: do
    map = moon.copy MenuPopup.keymap
    map.tab = => @choose!
    map['return'] = => @choose!
    map.ctrl_space = => @choose!
    map

return TemplatePopup
