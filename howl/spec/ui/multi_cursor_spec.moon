{:Buffer} = howl
{:Editor} = howl.ui

describe 'Editor with several carets', ->
  buffer = Buffer howl.mode.by_name 'default'
  editor = Editor buffer
  test_window editor\to_gobject!

  before_each ->
    editor.view\clear_extra_carets!
    editor.buffer.text = 'abcd\nabcd'
    editor.cursor.pos = 1

  describe 'typing', ->
    it 'puts the text at every caret', ->
      editor.view\set_extra_carets {{pos: 6, anchor: 6}}
      editor\insert 'x'
      assert.equal 'xabcd\nxabcd', editor.buffer.text
      assert.equal 2, editor.cursor.pos
      assert.equal 8, editor.view\extra_carets![1].pos

    it 'is one undo step', ->
      editor.view\set_extra_carets {{pos: 6, anchor: 6}}
      editor\insert 'x'
      editor\undo!
      assert.equal 'abcd\nabcd', editor.buffer.text

    it 'does not complete while carets are active', ->
      editor.view\set_extra_carets {{pos: 6, anchor: 6}}
      editor\_on_key_press editor.view, key_name: 'a', character: 'a'
      assert.equal 1, #editor.view\extra_carets!

  describe 'return', ->
    it 'breaks the line at every caret and keeps the indentation of each line', ->
      editor.buffer.text = 'abcd\n  abcd'
      editor.cursor.pos = 3
      editor.view\set_extra_carets {{pos: 10, anchor: 10}}
      editor\_on_key_press editor.view, key_name: 'return'
      assert.equal 'ab\ncd\n  ab\n  cd', editor.buffer.text
      assert.equal 4, editor.cursor.pos
      assert.equal 14, editor.view\extra_carets![1].pos

  describe 'backspace and delete', ->
    it 'removes the character before each caret', ->
      editor.buffer.text = 'abc\nabc'
      editor.cursor.pos = 4
      editor.view\set_extra_carets {{pos: 8, anchor: 8}}
      editor\_on_key_press editor.view, key_name: 'backspace'
      assert.equal 'ab\nab', editor.buffer.text
      assert.equal 3, editor.cursor.pos
      assert.equal 6, editor.view\extra_carets![1].pos

    it 'removes the character after each caret with delete', ->
      editor.buffer.text = 'abc\nabc'
      editor.cursor.pos = 1
      editor.view\set_extra_carets {{pos: 5, anchor: 5}}
      editor\_on_key_press editor.view, key_name: 'delete'
      assert.equal 'bc\nbc', editor.buffer.text
      assert.equal 1, editor.cursor.pos
      assert.equal 4, editor.view\extra_carets![1].pos

  describe 'the commands for backspace and delete', ->
    it 'delete-back removes the character before each caret', ->
      editor.buffer.text = 'abc\nabc'
      editor.cursor.pos = 4
      editor.view\set_extra_carets {{pos: 8, anchor: 8}}
      editor\delete_back!
      assert.equal 'ab\nab', editor.buffer.text

    it 'delete-forward removes the character after each caret', ->
      editor.buffer.text = 'abc\nabc'
      editor.cursor.pos = 1
      editor.view\set_extra_carets {{pos: 5, anchor: 5}}
      editor\delete_forward!
      assert.equal 'bc\nbc', editor.buffer.text
      assert.equal 1, editor.cursor.pos
      assert.equal 4, editor.view\extra_carets![1].pos

    it 'delete-forward removes every selection', ->
      editor.buffer.text = 'abc\nabc'
      editor.cursor.pos = 2
      editor.view.selection\set 1, 2
      editor.view\set_extra_carets {{pos: 6, anchor: 5}}
      editor\delete_forward!
      assert.equal 'bc\nbc', editor.buffer.text

    it 'delete-forward is the plain command with one caret', ->
      editor.buffer.text = 'abc'
      editor.cursor.pos = 2
      editor\delete_forward!
      assert.equal 'ac', editor.buffer.text

  describe 'movement', ->
    it 'moves every caret with the left and right keys', ->
      editor.cursor.pos = 3
      editor.view\set_extra_carets {{pos: 8, anchor: 8}}
      editor\_on_key_press editor.view, key_name: 'left'
      assert.equal 2, editor.cursor.pos
      assert.equal 7, editor.view\extra_carets![1].pos
      editor\_on_key_press editor.view, key_name: 'right'
      assert.equal 3, editor.cursor.pos
      assert.equal 8, editor.view\extra_carets![1].pos

    it 'extends the selections with shift', ->
      editor.cursor.pos = 3
      editor.view\set_extra_carets {{pos: 8, anchor: 8}}
      editor\_on_key_press editor.view, key_name: 'left'
      editor\_on_key_press editor.view, key_name: 'left', shift: true
      assert.equal 1, editor.cursor.pos
      assert.equal 2, editor.selection.anchor
      extras = editor.view\extra_carets!
      assert.equal 6, extras[1].pos
      assert.equal 7, extras[1].anchor

    it 'collapses a selection to its start with a plain left', ->
      editor.cursor.pos = 4
      editor.view.selection\set 2, 4
      editor.view\set_extra_carets {{pos: 8, anchor: 8}}
      editor\_on_key_press editor.view, key_name: 'left'
      assert.equal 2, editor.cursor.pos
      assert.is_true editor.view.selection.is_empty
      assert.equal 7, editor.view\extra_carets![1].pos

    it 'adds a caret on the line below at the same column', ->
      editor.cursor.pos = 3
      editor\add_caret_below!
      extras = editor.view\extra_carets!
      assert.equal 1, #extras
      assert.equal 8, extras[1].pos

  describe 'ending the carets', ->
    it 'escape leaves the cursor alone', ->
      editor.cursor.pos = 2
      editor.view\set_extra_carets {{pos: 6, anchor: 6}}
      editor\_on_key_press editor.view, key_name: 'escape'
      assert.equal 0, #editor.view\extra_carets!
      assert.equal 2, editor.cursor.pos

    it 'another command ends the carets first', ->
      editor.cursor.pos = 2
      editor.view\set_extra_carets {{pos: 6, anchor: 6}}
      editor\_on_key_press editor.view, key_name: 'f5'
      assert.equal 0, #editor.view\extra_carets!

  describe 'Alt+click', ->
    it 'toggles a caret at a position', ->
      editor.cursor.pos = 2
      editor\_toggle_extra_caret 6
      assert.equal 1, #editor.view\extra_carets!
      editor\_toggle_extra_caret 6
      assert.equal 0, #editor.view\extra_carets!

    it 'does not add a caret where the cursor is', ->
      editor.cursor.pos = 2
      editor\_toggle_extra_caret 2
      assert.equal 0, #editor.view\extra_carets!

  describe 'occurrences', ->
    before_each ->
      editor.buffer.text = 'foo bar foo baz foo'

    it 'selects the word at the cursor first', ->
      editor.cursor.pos = 2
      editor\select_next_occurrence!
      assert.equal 1, editor.selection.anchor
      assert.equal 4, editor.cursor.pos
      assert.equal 0, #editor.view\extra_carets!

    it 'adds the next occurrence and keeps the earlier selections', ->
      editor.cursor.pos = 2
      editor\select_next_occurrence!
      editor\select_next_occurrence!
      assert.equal 9, editor.selection.anchor
      assert.equal 12, editor.cursor.pos
      extras = editor.view\extra_carets!
      assert.equal 1, #extras
      assert.equal 1, extras[1].anchor
      assert.equal 4, extras[1].pos

    it 'wraps around and stops when every occurrence is selected', ->
      editor.cursor.pos = 2
      editor\select_next_occurrence!
      editor\select_next_occurrence!
      editor\select_next_occurrence!
      assert.equal 17, editor.selection.anchor
      assert.equal 2, #editor.view\extra_carets!
      editor\select_next_occurrence!
      assert.equal 17, editor.selection.anchor
      assert.equal 2, #editor.view\extra_carets!

    it 'takes the whole selection of Select All as the text to look for', ->
      editor.cursor.pos = 1
      editor.selection\select_all!
      editor\select_next_occurrence!
      assert.equal 1, editor.selection.anchor
      assert.equal 20, editor.view.selection.end_pos
      assert.equal 0, #editor.view\extra_carets!

    it 'selects all occurrences of the word at the cursor', ->
      editor.cursor.pos = 10
      editor\select_all_occurrences!
      assert.equal 9, editor.selection.anchor
      assert.equal 12, editor.cursor.pos
      assert.equal 2, #editor.view\extra_carets!

    it 'skips occurrences in folded away lines', ->
      editor.buffer.text = 'foo\n  foo\nfoo'
      editor.cursor.pos = 1
      editor\toggle_fold 1
      editor\select_all_occurrences!
      extras = editor.view\extra_carets!
      assert.equal 1, #extras
      assert.equal 11, extras[1].anchor

  describe 'text with multibyte characters', ->
    -- the positions of the carets are bytes of the buffer: ä, ö and ü take two bytes

    it 'types at every caret', ->
      editor.buffer.text = 'äb\nöb'
      editor.cursor.pos = 2
      editor.view\set_extra_carets {{pos: 7, anchor: 7}}
      editor\insert 'x'
      assert.equal 'äxb\nöxb', editor.buffer.text
      assert.equal 4, editor.view.cursor.pos
      assert.equal 9, editor.view\extra_carets![1].pos

    it 'removes the whole character with backspace', ->
      editor.buffer.text = 'aäc\nbüd'
      editor.cursor.pos = 3
      editor.view\set_extra_carets {{pos: 9, anchor: 9}}
      editor\_on_key_press editor.view, key_name: 'backspace'
      assert.equal 'ac\nbd', editor.buffer.text

    it 'moves over whole characters', ->
      editor.buffer.text = 'äb\nöb'
      editor.cursor.pos = 1
      editor.view\set_extra_carets {{pos: 5, anchor: 5}}
      editor\_on_key_press editor.view, key_name: 'right', character: nil
      assert.equal 3, editor.view.cursor.pos
      assert.equal 7, editor.view\extra_carets![1].pos
      editor\_on_key_press editor.view, key_name: 'left'
      assert.equal 1, editor.view.cursor.pos
      assert.equal 5, editor.view\extra_carets![1].pos

    it 'selects the next occurrence of a word with umlauts', ->
      editor.buffer.text = 'für bar für'
      editor.cursor.pos = 2
      editor\select_next_occurrence!
      editor\select_next_occurrence!
      assert.equal 'für', editor.selection.text
      assert.equal 1, #editor.view\extra_carets!
      editor\insert 'x'
      assert.equal 'x bar x', editor.buffer.text

  describe 'the end of the last line', ->
    it 'puts a caret below at the end of the text', ->
      editor.cursor.pos = 5
      editor\add_caret_below!
      assert.equal 10, editor.view\extra_carets![1].pos

  describe 'the clipboard', ->
    before_each ->
      howl.clipboard.clear!
      editor.buffer.text = 'one two\nthree four'

    select_both = ->
      -- "one" and "three" are selected, the cursor is in "three"
      editor.view\set_extra_carets {{pos: 4, anchor: 1}}
      editor.cursor.pos = 14
      editor.view.selection\set 9, 14

    it 'copies the selected text of every caret', ->
      select_both!
      editor\copy!
      clip = howl.clipboard.current
      assert.equal 'one\nthree', clip.text
      assert.same {'one', 'three'}, clip.parts
      assert.equal 1, #editor.view\extra_carets!

    it 'copies the lines of plain carets when nothing is selected', ->
      editor.cursor.pos = 2
      editor.view\set_extra_carets {{pos: 10, anchor: 10}}
      editor\copy!
      clip = howl.clipboard.current
      assert.is_true clip.whole_lines
      assert.equal 'one two\nthree four\n', clip.text

    it 'cuts the selected text of every caret', ->
      select_both!
      editor\cut!
      assert.equal ' two\n four', editor.buffer.text
      assert.equal 'one\nthree', howl.clipboard.current.text
      editor\undo!
      assert.equal 'one two\nthree four', editor.buffer.text

    it 'cuts the lines of plain carets', ->
      editor.buffer.text = 'a\nb\nc'
      editor.cursor.pos = 1
      editor.view\set_extra_carets {{pos: 3, anchor: 3}}
      editor\cut!
      assert.equal 'c', editor.buffer.text
      assert.equal 0, #editor.view\extra_carets!
      assert.equal 'a\nb\n', howl.clipboard.current.text

    it 'pastes one part into each caret when there are as many parts as carets', ->
      select_both!
      editor\copy!
      editor.buffer.text = 'x\ny'
      editor.view\clear_extra_carets!
      editor.view.selection\clear!
      editor.cursor.pos = 1
      editor.view\set_extra_carets {{pos: 3, anchor: 3}}
      editor\paste!
      assert.equal 'onex\nthreey', editor.buffer.text
      editor\undo!
      assert.equal 'x\ny', editor.buffer.text

    it 'pastes the whole text into every caret otherwise', ->
      howl.clipboard.push 'ab'
      editor.buffer.text = 'x\ny\nz'
      editor.cursor.pos = 1
      editor.view\set_extra_carets {{pos: 3, anchor: 3}, {pos: 5, anchor: 5}}
      editor\paste!
      assert.equal 'abx\naby\nabz', editor.buffer.text

    it 'replaces the selections when it pastes', ->
      howl.clipboard.push 'ab'
      editor.buffer.text = 'one two'
      select_both!
      editor.cursor.pos = 8
      editor.view.selection\set 5, 8
      editor.view\set_extra_carets {{pos: 4, anchor: 1}}
      editor\paste!
      assert.equal 'ab ab', editor.buffer.text

    it 'puts lines that were copied as whole lines at the start of each line', ->
      howl.clipboard.push text: 'new\n', whole_lines: true
      editor.buffer.text = 'a\nb'
      editor.cursor.pos = 2
      editor.view\set_extra_carets {{pos: 4, anchor: 4}}
      editor\paste!
      assert.equal 'new\na\nnew\nb', editor.buffer.text

    it 'keeps the carets for the copy, cut and paste keys', ->
      select_both!
      editor\_on_key_press editor.view, key_name: 'c', character: 'c', control: true
      assert.equal 1, #editor.view\extra_carets!

  describe 'splitting selections into lines', ->
    before_each ->
      editor.buffer.text = 'ab\ncd\nef'

    it 'puts a caret at the end of each selected line', ->
      editor.cursor.pos = 8
      editor.view.selection\set 2, 8
      editor\split_selection_into_lines!
      assert.is_true editor.selection.empty
      assert.equal 8, editor.view.cursor.pos
      assert.same {3, 6}, [c.pos for c in *editor.view\extra_carets!]
      editor\insert '!'
      assert.equal 'ab!\ncd!\ne!f', editor.buffer.text

    it 'leaves out a last line the selection only touches', ->
      editor.cursor.pos = 7
      editor.view.selection\set 1, 7
      editor\split_selection_into_lines!
      assert.same {3}, [c.pos for c in *editor.view\extra_carets!]
      assert.equal 6, editor.view.cursor.pos

    it 'leaves a selection inside one line alone', ->
      editor.cursor.pos = 3
      editor.view.selection\set 1, 3
      editor\split_selection_into_lines!
      assert.equal 0, #editor.view\extra_carets!
      assert.is_false editor.selection.empty

    it 'splits what Select All selected, although Select All leaves the cursor where it was', ->
      editor.cursor.pos = 1
      editor.selection\select_all!
      editor\split_selection_into_lines!
      assert.same {3, 6}, [c.pos for c in *editor.view\extra_carets!]
      assert.equal 9, editor.view.cursor.pos
      editor\insert '!'
      assert.equal 'ab!\ncd!\nef!', editor.buffer.text

    it 'splits what Select All selected in a text that ends with a line break', ->
      editor.buffer.text = 'ab\ncd\nef\n'
      editor.cursor.pos = 1
      editor.selection\select_all!
      editor\split_selection_into_lines!
      assert.same {3, 6}, [c.pos for c in *editor.view\extra_carets!]
      assert.equal 9, editor.view.cursor.pos
      editor\insert '!'
      assert.equal 'ab!\ncd!\nef!\n', editor.buffer.text

  describe 'mouse gestures', ->
    press = (fields) -> editor\_multi_gesture moon.copy({button: 1, nr_presses: 1}, fields)

    before_each ->
      editor.column_mode = false

    it 'Alt+click and Ctrl+Shift+click add a caret', ->
      assert.equal 'caret', editor\_multi_gesture button: 1, nr_presses: 1, alt: true
      assert.equal 'caret', editor\_multi_gesture button: 1, nr_presses: 1, control: true, shift: true

    it 'Alt+Shift+drag and Ctrl+middle-drag select a box', ->
      assert.equal 'column', editor\_multi_gesture button: 1, nr_presses: 1, alt: true, shift: true
      assert.equal 'column', editor\_multi_gesture button: 2, nr_presses: 1, control: true

    it 'a plain click, a Ctrl+click and a double click are no gestures', ->
      assert.is_nil editor\_multi_gesture button: 1, nr_presses: 1
      assert.is_nil editor\_multi_gesture button: 1, nr_presses: 1, control: true
      assert.is_nil editor\_multi_gesture button: 1, nr_presses: 2, alt: true
      assert.is_nil editor\_multi_gesture button: 3, nr_presses: 1, alt: true

    it 'a plain drag selects a box in column mode', ->
      editor\toggle_column_mode!
      assert.equal 'column', editor\_multi_gesture button: 1, nr_presses: 1
      assert.is_nil editor\_multi_gesture button: 1, nr_presses: 1, control: true
      editor\toggle_column_mode!
      assert.is_nil editor\_multi_gesture button: 1, nr_presses: 1

    it 'a click puts a caret and another click there takes it away', ->
      editor.cursor.pos = 2
      editor\_begin_gesture 'caret', 7
      assert.equal 1, #editor.view\extra_carets!
      editor._gesture = nil
      editor\_begin_gesture 'caret', 7
      assert.equal 0, #editor.view\extra_carets!

    it 'dragging after the click makes the caret a selection', ->
      editor.cursor.pos = 2
      editor\_begin_gesture 'caret', 7
      editor\_drag_gesture 9
      extra = editor.view\extra_carets![1]
      assert.equal 7, extra.anchor
      assert.equal 9, extra.pos
      editor\_drag_gesture 6
      extra = editor.view\extra_carets![1]
      assert.equal 7, extra.anchor
      assert.equal 6, extra.pos

    it 'selects a box of carets, short lines are cut at their end', ->
      editor.buffer.text = 'abcd\nabcd\nab\nabcd'
      editor\_begin_gesture 'column', 2
      editor\_drag_gesture 17
      assert.equal 3, #editor.view\extra_carets!
      assert.equal 15, editor.view.selection.anchor
      assert.equal 17, editor.view.cursor.pos
      editor\insert 'X'
      assert.equal 'aXd\naXd\naX\naXd', editor.buffer.text

    it 'makes a box upwards and to the left too', ->
      editor.buffer.text = 'abcd\nabcd\nabcd'
      editor\_begin_gesture 'column', 13
      editor\_drag_gesture 2
      assert.equal 2, #editor.view\extra_carets!
      assert.equal 2, editor.view.cursor.pos
      assert.equal 3, editor.view.selection.anchor
      editor\_on_key_press editor.view, key_name: 'backspace'
      assert.equal 'acd\nacd\nacd', editor.buffer.text
