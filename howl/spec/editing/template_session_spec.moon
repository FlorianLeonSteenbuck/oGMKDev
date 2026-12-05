import Buffer from howl
import Editor, highlight from howl.ui
import templates from howl.editing
session_module = require 'howl.editing.template_session'
{:TemplateSession, :after_insert, :after_delete} = session_module

describe 'template_session', ->
  describe 'after_insert', ->
    range = (start, stop) -> {:start, :stop}

    it 'moves a range that lies after the text', ->
      r = range 10, 14
      after_insert r, 3, 2, false
      assert.same {start: 12, stop: 16}, r

    it 'leaves a range that lies before the text', ->
      r = range 10, 14
      after_insert r, 14, 2, false
      assert.same {start: 10, stop: 14}, r

    it 'moves another place when the text goes in at its start', ->
      r = range 10, 14
      after_insert r, 10, 2, false
      assert.same {start: 12, stop: 16}, r

    it 'grows another place when the text goes in it', ->
      r = range 10, 14
      after_insert r, 12, 2, false
      assert.same {start: 10, stop: 16}, r

    it 'grows the current place when the text goes in at its start, inside, or at its end', ->
      for at in *{10, 12, 14}
        r = range 10, 14
        after_insert r, at, 2, true
        assert.same {start: 10, stop: 16}, r

    it 'grows an empty current place, and moves an empty place that is not current', ->
      r = range 10, 10
      after_insert r, 10, 3, true
      assert.same {start: 10, stop: 13}, r
      r = range 10, 10
      after_insert r, 10, 3, false
      assert.same {start: 13, stop: 13}, r

  describe 'after_delete', ->
    range = (start, stop) -> {:start, :stop}

    it 'moves a range that lies after the text', ->
      r = range 10, 14
      after_delete r, 2, 3
      assert.same {start: 7, stop: 11}, r

    it 'leaves a range that lies before the text', ->
      r = range 10, 14
      after_delete r, 14, 3
      assert.same {start: 10, stop: 14}, r

    it 'shortens a range that held some of the text', ->
      r = range 10, 14
      after_delete r, 12, 5
      assert.same {start: 10, stop: 12}, r
      r = range 10, 14
      after_delete r, 8, 4
      assert.same {start: 8, stop: 10}, r

    it 'makes an empty range of one that held all of it', ->
      r = range 10, 14
      after_delete r, 9, 8
      assert.same {start: 9, stop: 9}, r

  describe 'a session', ->
    local buffer, editor

    -- the carets of the editor as {start, stop} pairs in characters, the cursor first
    carets = ->
      list = {}
      view = editor.view
      selection = editor.selection
      list[1] = if selection.empty
        {editor.cursor.pos, editor.cursor.pos}
      else
        first, last = selection\range!
        {first, last}
      for c in *view\extra_carets!
        first = math.min(buffer\char_offset(c.pos), buffer\char_offset(c.anchor))
        last = math.max(buffer\char_offset(c.pos), buffer\char_offset(c.anchor))
        list[#list + 1] = {first, last}
      list

    -- a template expanded at the start of the buffer, and its session begun
    expand = (body) ->
      text, cursor, fields = templates.expand body
      buffer.text = text
      session = TemplateSession editor, 1, text, cursor, fields
      assert.is_true session\begin!
      session

    key = (name, opts = {}) ->
      event = {key_name: name}
      event[k] = v for k, v in pairs opts
      editor\_on_key_press editor.view, event

    before_each ->
      buffer = Buffer howl.mode.by_name "default"
      editor = Editor buffer

    after_each ->
      editor.template_session\finish! if editor.template_session

    it 'does not begin without places', ->
      session = TemplateSession editor, 1, 'text', 4, {}
      assert.is_false session\begin!
      assert.is_nil editor.template_session

    describe 'beginning', ->
      it 'selects the first place', ->
        expand 'for ${item:item} in ${collection:items}:'
        assert.same {{5, 9}}, carets!
        assert.equal 'item', editor.selection.text

      it 'is the session of the editor', ->
        session = expand 'a ${x:b}'
        assert.equal session, editor.template_session

      it 'puts the cursor at an empty place', ->
        expand 'f(${args:})$0'
        assert.same {{3, 3}}, carets!
        assert.is_true editor.selection.empty

      it 'makes one stop of the places that have the same name', ->
        session = expand '${a:one} ${b:two} ${a:one}'
        assert.equal 2, #session.stops
        assert.same {'one', 'one'}, session\texts 1
        assert.same {'two'}, session\texts 2

      it 'selects every place of a stop, the others as extra carets', ->
        expand '${a:one} ${b:two} ${a:one}'
        assert.same {{1, 4}, {9, 12}}, carets!

      it 'ends the session that was there before', ->
        first = expand 'x ${a:b}'
        text, cursor, fields = templates.expand 'y ${c:d}'
        second = TemplateSession editor, 1, text, cursor, fields
        second\begin!
        assert.is_false first.active
        assert.equal second, editor.template_session

    describe 'typing', ->
      it 'replaces the selected place', ->
        expand 'for ${item:item} in ${collection:items}:'
        editor\insert 'x'
        assert.equal 'for x in items:', buffer.text

      it 'goes on in the place', ->
        session = expand 'for ${item:item} in ${collection:items}:'
        editor\insert 'a'
        editor\insert 'bc'
        assert.equal 'for abc in items:', buffer.text
        assert.same {'abc'}, session\texts 1

      it 'goes to every place of the stop at the same time', ->
        session = expand '<${tag:div}>$0</${tag:div}>'
        editor\insert 'span'
        assert.equal '<span></span>', buffer.text
        assert.same {'span', 'span'}, session\texts 1

      it 'goes on in all of them', ->
        session = expand '<${tag:div}>$0</${tag:div}>'
        editor\insert 's'
        editor\insert 'ub'
        assert.equal '<sub></sub>', buffer.text
        assert.same {'sub', 'sub'}, session\texts 1

      it 'deletes in all of them with backspace', ->
        session = expand '<${tag:div}>$0</${tag:div}>'
        editor\insert 'span'
        key 'backspace'
        assert.equal '<spa></spa>', buffer.text
        assert.same {'spa', 'spa'}, session\texts 1

      it 'clears all of them when the selection is deleted', ->
        session = expand '<${tag:div}>$0</${tag:div}>'
        key 'backspace'
        assert.equal '<></>', buffer.text
        assert.same {'', ''}, session\texts 1

      it 'is one undo step for all of them', ->
        expand '<${tag:div}>$0</${tag:div}>'
        editor\insert 'span'
        editor\undo!
        assert.equal '<div></div>', buffer.text

      it 'does not enclose a selected place in the bracket that is typed', ->
        buffer.mode.auto_pairs = {'(': ')'}
        expand 'f(${a:x})'
        editor.selection\set 3, 4
        key '(', character: '('
        assert.equal 'f(x)', buffer.text
        buffer.mode.auto_pairs = nil

      it 'keeps places that come later at the right place when the text is longer or shorter', ->
        session = expand '${a:one} ${b:two} ${a:one}!${c:three}'
        editor\insert 'longer'
        assert.equal 'longer two longer!three', buffer.text
        assert.same {'two'}, session\texts 2
        assert.same {'three'}, session\texts 3

    describe 'Tab', ->
      it 'goes to the next stop', ->
        session = expand 'for ${item:item} in ${collection:items}:'
        assert.is_true key('tab')
        assert.equal 2, session.current
        assert.same {{13, 18}}, carets!
        assert.equal 'items', editor.selection.text

      it 'goes to the next stop after the first was typed in', ->
        expand 'for ${item:item} in ${collection:items}:'
        editor\insert 'file'
        key 'tab'
        assert.equal 'items', editor.selection.text
        editor\insert 'files'
        assert.equal 'for file in files:', buffer.text

      it 'goes to the stop at several places and selects each one', ->
        expand '${a:x} ${b:y} ${b:y}'
        key 'tab'
        assert.same {{3, 4}, {5, 6}}, carets!
        editor\insert 'zz'
        assert.equal 'x zz zz', buffer.text

      it 'goes to where $0 was after the last stop, and ends the session', ->
        session = expand 'if (${cond:true}) {\n    $0\n}'
        assert.is_true key('tab')
        assert.is_false session.active
        assert.is_nil editor.template_session
        assert.equal 'if (true) {\n    \n}', buffer.text
        assert.equal 17, editor.cursor.pos
        assert.is_true editor.selection.empty
        assert.equal 0, #editor.view\extra_carets!

      it 'goes to where $0 was, whatever was typed before it', ->
        expand 'if (${cond:true}) {\n    $0\n}'
        editor\insert 'x == longer'
        key 'tab'
        editor\insert 'body'
        assert.equal 'if (x == longer) {\n    body\n}', buffer.text

      it 'goes to the end of the text when the template has no $0', ->
        expand 'f(${a:x})'
        key 'tab'
        assert.equal 5, editor.cursor.pos

      it 'does not insert a tab', ->
        expand 'f(${a:x}, ${b:y})'
        key 'tab'
        assert.equal 'f(x, y)', buffer.text

    describe 'Shift+Tab', ->
      it 'goes back to the previous stop', ->
        session = expand '${a:one} ${b:two}'
        key 'tab'
        assert.equal 2, session.current
        assert.is_true key('tab', shift: true)
        assert.equal 1, session.current
        assert.same {{1, 4}}, carets!

      it 'stays at the first stop', ->
        session = expand '${a:one} ${b:two}'
        assert.is_true key('tab', shift: true)
        assert.equal 1, session.current
        assert.same {{1, 4}}, carets!

      it 'is the key that GTK names iso_left_tab', ->
        session = expand '${a:one} ${b:two}'
        key 'tab'
        key 'iso_left_tab', shift: true
        assert.equal 1, session.current

    describe 'ending', ->
      it 'escape ends the session where the cursor is', ->
        session = expand '<${tag:div}>$0</${tag:div}>'
        assert.is_true key('escape')
        assert.is_false session.active
        assert.is_nil editor.template_session
        assert.equal 0, #editor.view\extra_carets!
        assert.is_true editor.selection.empty
        assert.equal '<div></div>', buffer.text

      it 'does not catch Tab any more once it ended', ->
        session = expand 'f(${a:x}, ${b:y})'
        key 'escape'
        assert.is_false session\on_key_press {key_name: 'tab'}

      it 'finish(true) puts the cursor at the place of $0', ->
        session = expand 'a ${x:b} $0 c'
        session\finish true
        assert.equal 5, editor.cursor.pos

      it 'ends when the cursor leaves the template', ->
        buffer.text = 'before'
        text, cursor, fields = templates.expand 'x ${a:b}'
        buffer\insert text, 7
        session = TemplateSession editor, 7, text, cursor, fields
        session\begin!
        editor.cursor.pos = 1
        assert.is_false session\on_key_press {key_name: 'tab'}
        assert.is_false session.active

      it 'ends when another buffer is shown in the editor', ->
        session = expand 'a ${x:b}'
        editor\_show_buffer Buffer!
        assert.is_false session.active
        assert.is_nil editor.template_session

      it 'ends when the editor is clicked', ->
        session = expand 'a ${x:b}'
        pcall editor._on_button_press, editor, editor.view, {x: 1, y: 1, button: 1, count: 1}
        assert.is_false session.active

      it 'ends with an undo of the editor, and the carets of the places go', ->
        session = expand '<${tag:div}>$0</${tag:div}>'
        assert.is_true editor.view\has_extra_carets!
        editor\undo!
        assert.is_false session.active
        assert.is_nil editor.template_session
        assert.is_false editor.view\has_extra_carets!

      it 'ends with a redo of the editor', ->
        session = expand '<${tag:div}>$0</${tag:div}>'
        editor\redo!
        assert.is_false session.active
        assert.is_false editor.view\has_extra_carets!

      it 'ends when the buffer is undone without the editor', ->
        session = expand '<${tag:div}>$0</${tag:div}>'
        editor\insert 'span'
        buffer\undo!
        assert.is_false session.active
        assert.is_false editor.view\has_extra_carets!

      it 'does not listen to the buffer any more', ->
        session = expand 'a ${x:b} ${y:c}'
        session\finish!
        before = {s.start, s.stop for s in *session.stops[2].ranges}
        buffer\insert 'zzz', 1
        assert.same before, {s.start, s.stop for s in *session.stops[2].ranges}

    describe 'the outlines of the places', ->
      flairs_at = (pos) -> highlight.at_pos buffer, pos

      it 'show the places that are not the current stop', ->
        expand '${a:one} ${b:two}'
        assert.not_includes flairs_at(1), 'template_field'
        assert.includes flairs_at(5), 'template_field'

      it 'move to the next stop with Tab', ->
        expand '${a:one} ${b:two}'
        key 'tab'
        assert.includes flairs_at(1), 'template_field'
        assert.not_includes flairs_at(5), 'template_field'

      it 'follow the places when text is typed before them', ->
        expand '${a:one} ${b:two}'
        editor\insert 'longer'
        assert.includes flairs_at(8), 'template_field'
        assert.not_includes flairs_at(5), 'template_field'

      it 'are gone when the session ends', ->
        session = expand '${a:one} ${b:two}'
        session\finish!
        assert.not_includes flairs_at(5), 'template_field'

    describe 'when text is changed by something else', ->
      it 'follows the places through an insert before them', ->
        session = expand '${a:one} ${b:two}'
        buffer\insert 'xx', 1
        assert.same {{7, 10}}, session\places 2

      it 'follows the places through a delete before them', ->
        session = expand '__${a:one} ${b:two}'
        buffer\delete 1, 2
        assert.same {{5, 8}}, session\places 2

      it 'follows the places through a replacement', ->
        session = expand '${a:one} ${b:two}'
        buffer\replace 'one', 'longer'
        assert.same {{8, 11}}, session\places 2
