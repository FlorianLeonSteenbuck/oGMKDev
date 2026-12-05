-- Copyright 2024 oGMKDev
-- License: MIT (see LICENSE.md at the top-level directory of the distribution)

{:Buffer, :signal} = howl
{:Editor, :highlight} = howl.ui

-- The mouse in an editor: where it rests (editor-hover), what the frame found there (the marks, underlined), and the gestures
-- that the things under it take (editor-click). The frame's side is tested in tests/test_ui_frame_pointer.py.
describe 'The mouse in an editor', ->
  buffer = Buffer howl.mode.by_name 'default'
  editor = Editor buffer
  test_window editor\to_gobject!

  hovers, clicks, ctrl_clicks = {}, {}, {}
  on_hover = (args) -> hovers[#hovers + 1] = args
  on_click = (args) -> clicks[#clicks + 1] = args
  on_ctrl_click = (args) -> ctrl_clicks[#ctrl_clicks + 1] = args

  -- the points of 'hello world\nsecond line' in the view: x 1 is on h, 30 on the second l, 60 on the o of world, 200 is past
  -- the end of the line; y 5 is the first line
  H, L, O, OFF = 1, 30, 60, 200
  press = (fields = {}) ->
    event = {button: 1, nr_presses: 1, x: L, y: 5}
    event[name] = value for name, value in pairs fields
    editor\_on_button_press editor.view, event

  has_flair = (pos) -> highlight.at_pos(editor.buffer, pos)[1] == 'pointer_link'

  before_each ->
    editor.buffer.text = 'hello world\nsecond line'
    editor.cursor.pos = 1
    editor\clear_pointer_marks!
    editor.pointer_pos = nil
    editor.drag_press_nr_presses = nil
    editor.drag_press_pos = nil
    hovers, clicks, ctrl_clicks = {}, {}, {}
    signal.connect 'editor-hover', on_hover
    signal.connect 'editor-click', on_click
    signal.connect 'editor-ctrl-click', on_ctrl_click

  after_each ->
    signal.disconnect 'editor-hover', on_hover
    signal.disconnect 'editor-click', on_click
    signal.disconnect 'editor-ctrl-click', on_ctrl_click

  describe 'the character under the mouse', ->
    it 'is the one that the point is on, not the nearest place between two', ->
      assert.equal 1, editor\_char_at_coordinates H, 5
      assert.equal 4, editor\_char_at_coordinates L, 5
      assert.equal 8, editor\_char_at_coordinates O, 5

    it 'is on the second line for a point lower down', ->
      line_height = editor.view\coordinates_from_position(13).y
      assert.equal 13, editor\_char_at_coordinates H, line_height + 3

    it 'is none past the end of a line, below the text and left of the view', ->
      assert.is_nil editor\_char_at_coordinates OFF, 5
      assert.is_nil editor\_char_at_coordinates L, 500
      assert.is_nil editor\_char_at_coordinates -3, 5

  describe 'hover', ->
    it 'tells the position of the character that the mouse comes to', ->
      editor\_track_pointer L, 5
      assert.equal 1, #hovers
      assert.equal editor, hovers[1].editor
      assert.equal 4, hovers[1].pos

    it 'is quiet while the mouse stays on the same character', ->
      editor\_track_pointer L, 5
      editor\_track_pointer L + 1, 6
      assert.equal 1, #hovers

    it 'tells again for another character', ->
      editor\_track_pointer L, 5
      editor\_track_pointer O, 5
      assert.same {4, 8}, [h.pos for h in *hovers]

    it 'tells that the mouse is off the text, once', ->
      editor\_track_pointer L, 5
      editor\_track_pointer OFF, 5
      editor\_track_pointer OFF + 10, 5
      assert.equal 2, #hovers
      assert.is_nil hovers[2].pos

    it 'tells when the mouse leaves the editor', ->
      editor\_track_pointer L, 5
      editor\_on_pointer_leave!
      assert.equal 2, #hovers
      assert.is_nil hovers[2].pos

    it 'does not tell about a leave that is no change', ->
      editor\_on_pointer_leave!
      assert.equal 0, #hovers

    it 'is not tracked while a selection is dragged', ->
      editor.drag_press_nr_presses = 2
      editor.drag_press_pos = 1
      editor\_on_motion_event editor.view, x: L, y: 5
      assert.equal 0, #hovers

    it 'is tracked by the motion event of the view', ->
      editor\_on_motion_event editor.view, x: O, y: 5
      assert.same {8}, [h.pos for h in *hovers]

  describe 'the marks', ->
    marks = (...) -> editor\set_pointer_marks {...}, 'pointer', {ctrl_click: true}

    it 'underline the stretches the frame found', ->
      marks {line: 1, start: 1, stop: 6}
      for pos = 1, 5
        assert.is_true has_flair(pos), "position #{pos}"
      assert.is_false has_flair 6

    it 'can be on another line', ->
      marks {line: 2, start: 1, stop: 7}
      assert.is_false has_flair 1
      assert.is_true has_flair 13
      assert.is_true has_flair 18
      assert.is_false has_flair 19

    it 'replace the ones that were there', ->
      marks {line: 1, start: 1, stop: 6}
      marks {line: 1, start: 7, stop: 12}
      assert.is_false has_flair 1
      assert.is_true has_flair 7

    it 'are taken away by clear_pointer_marks', ->
      marks {line: 1, start: 1, stop: 6}
      editor\clear_pointer_marks!
      assert.is_false has_flair 1

    it 'are taken away when the buffer is changed', ->
      marks {line: 1, start: 7, stop: 12}
      editor.buffer\insert 'x', 1
      assert.is_false has_flair 8
      assert.is_false has_flair 7

    it 'are ignored when they are empty or on a line that is not there', ->
      marks {line: 1, start: 3, stop: 3}, {line: 9, start: 1, stop: 4}
      assert.is_nil editor._pointer_marks
      assert.is_false has_flair 3

    it 'set the mouse cursor, and the text cursor again when they go', ->
      cursors = {}
      real = editor.view.set_mouse_cursor
      editor.view.set_mouse_cursor = (_, name) -> cursors[#cursors + 1] = name
      marks {line: 1, start: 1, stop: 6}
      editor\clear_pointer_marks!
      editor.view.set_mouse_cursor = real
      assert.same {'pointer', 'text'}, cursors

    it 'stay while the mouse moves inside them and go when it leaves them', ->
      marks {line: 1, start: 1, stop: 6}
      editor\_track_pointer H, 5
      assert.is_true has_flair 1
      editor\_track_pointer L, 5
      assert.is_true has_flair 1
      editor\_track_pointer O, 5
      assert.is_false has_flair 1

    it 'go when the mouse leaves the editor', ->
      marks {line: 1, start: 1, stop: 6}
      editor\_track_pointer H, 5
      editor\_on_pointer_leave!
      assert.is_false has_flair 1

    it 'go when the editor shows another buffer', ->
      marks {line: 1, start: 1, stop: 6}
      editor.buffer = Buffer howl.mode.by_name 'default'
      assert.is_nil editor._pointer_marks
      editor.buffer = buffer
      assert.is_false has_flair 1

  describe 'a gesture that the things under the mouse take', ->
    taken = (verbs, line = 1, start = 1, stop = 6) ->
      editor\set_pointer_marks {{:line, :start, :stop}}, 'pointer', verbs

    it 'goes to them as editor-click, and the editor does not do its own', ->
      taken {middle_click: true}
      assert.is_true press button: 2
      assert.equal 1, #clicks
      assert.equal 4, clicks[1].pos
      assert.equal 2, clicks[1].button
      assert.equal 1, clicks[1].presses
      assert.equal editor, clicks[1].editor

    it 'tells the modifiers that were held', ->
      taken {ctrl_click: true}
      press control: true
      assert.is_true clicks[1].control
      assert.is_falsy clicks[1].alt
      assert.is_falsy clicks[1].shift

    it 'takes the plain click too, when something there says so', ->
      taken {click: true}
      editor.cursor.pos = 12
      assert.is_true press!
      assert.equal 1, #clicks
      assert.equal 12, editor.cursor.pos

    it 'takes a double click as its own gesture', ->
      taken {double_click: true}
      assert.is_true press nr_presses: 2
      assert.equal 2, clicks[1].presses

    it 'is left to the editor when the verb is not one of theirs', ->
      taken {ctrl_click: true}
      press nr_presses: 2
      assert.equal 0, #clicks
      assert.equal 'hello', editor.selection.text

    it 'is left to the editor when the mouse is not on a mark', ->
      taken {ctrl_click: true}
      press control: true, x: OFF
      press control: true, x: O
      assert.equal 0, #clicks

    it 'is left to the editor when nothing was marked', ->
      press control: true
      assert.equal 0, #clicks

    it 'does not take the gestures that make carets, whatever the things say', ->
      taken {alt_click: true, ctrl_shift_click: true}
      press alt: true, x: L
      editor._gesture = nil
      press control: true, shift: true, x: O
      editor._gesture = nil
      assert.equal 0, #clicks
      assert.equal 2, #editor.view\extra_carets!
      editor.view\clear_extra_carets!

    it 'keeps the extra carets that a plain click would have taken away', ->
      editor.view\set_extra_carets {{pos: 14, anchor: 14}}
      taken {middle_click: true}
      press button: 2
      assert.equal 1, #editor.view\extra_carets!
      editor.view\clear_extra_carets!

  describe 'Ctrl+click on a word', ->
    it 'is the editor-ctrl-click of Howl when nothing there took it', ->
      assert.is_true press control: true, x: O
      assert.equal 0, #clicks
      assert.equal 1, #ctrl_clicks
      assert.equal 'world', ctrl_clicks[1].word
      assert.equal 8, ctrl_clicks[1].column

    it 'is an editor-click when the things there take it', ->
      editor\set_pointer_marks {{line: 1, start: 7, stop: 12}}, 'pointer', {ctrl_click: true}
      assert.is_true press control: true, x: O
      assert.equal 1, #clicks
      assert.equal 0, #ctrl_clicks

    it 'is no click where there is no word', ->
      editor.buffer.text = 'hello          world'
      press control: true, x: 77
      assert.equal 0, #ctrl_clicks
