import Buffer, app, command from howl
import Editor, Window from howl.ui
import File from howl.io
import templates from howl.editing
syntax_spans = require 'howl.syntax_spans'

describe 'templates', ->
  describe 'parse', ->
    it 'reads one template per line: the trigger, a tab, and the body with its escapes', ->
      expected = {
        {trigger: 'fn', body: 'fn(${args:x}) => $0;'},
        {trigger: 'if', body: 'if (${cond:true}) {\n    $0\n}'},
      }
      assert.same expected, templates.parse('fn\tfn(${args:x}) => $0;\nif\tif (${cond:true}) {\\n    $0\\n}')

    it 'reads an escaped backslash as one backslash', ->
      assert.same {{trigger: 'x', body: 'a\\b'}}, templates.parse('x\ta\\\\b')

    it 'reads a description after a second tab, and its escapes', ->
      expected = {
        {trigger: 'fn', body: 'fn() {}', description: 'A function'},
        {trigger: 'if', body: 'if () {}', description: 'First line\nsecond\tline'},
      }
      assert.same expected, templates.parse('fn\tfn() {}\tA function\nif\tif () {}\tFirst line\\nsecond\\tline')

    it 'has no description for a template without one, or with an empty one', ->
      list = templates.parse 'a\tone\nb\ttwo\t'
      assert.is_nil list[1].description
      assert.is_nil list[2].description

  describe 'parse_sets', ->
    it 'reads the rows before any @mode row as the templates of the language of the file', ->
      sets = templates.parse_sets 'if\tif ($0) {}\nfn\tfn() {}'
      assert.same {'if', 'fn'}, [t.trigger for t in *sets.own]
      assert.same {}, sets.modes

    it 'reads the rows after a @mode row as the templates of that mode, up to the next @mode row', ->
      sets = templates.parse_sets 'if\tphp\n@sql\nsel\tSELECT $0\nins\tINSERT\n@html\ndiv\t<div>$0</div>'
      assert.same {'if'}, [t.trigger for t in *sets.own]
      assert.same {'sel', 'ins'}, [t.trigger for t in *sets.modes.sql]
      assert.same {'div'}, [t.trigger for t in *sets.modes.html]

    it 'has no templates for a file that was sent none', ->
      sets = templates.parse_sets ''
      assert.same {}, sets.own
      assert.same {}, sets.modes

    it 'reads a mode with no rows as a mode without templates', ->
      sets = templates.parse_sets 'if\tphp\n@sql'
      assert.same {}, sets.modes.sql

  describe 'for_buffer', ->
    path = '/tmp/ogmkdev-spec-templates-part.php'
    -- "x = <<<SQL\n" is 11 bytes, so the text of the part is the bytes 12 to 20
    text = 'x = <<<SQL\nSELECT 1\nSQL;\n'
    local buffer

    before_each ->
      howl.mode.register name: 'templates_test_sql', create: -> {lexer: -> {1, 'keyword', 7}}
      buffer = Buffer!
      buffer.file = File path -- a file that does not exist: the buffer is empty
      buffer.text = text
      buffer.mode = {name: 'templates_test_host', lexer: -> {}}
      buffer.syntax_spans = syntax_spans.parse_rows "12\t21\t@templates_test_sql\n"
      buffer\restyle!
      buffer\lex!

    after_each ->
      howl.mode.unregister 'templates_test_sql'

    it 'gives the templates of the language of the file outside a part', ->
      templates.set_for_path path, 'if\tphp\n@templates_test_sql\nsel\tSELECT $0'
      assert.same {'if'}, [t.trigger for t in *templates.for_buffer(buffer, 1)]
      assert.same {'if'}, [t.trigger for t in *templates.for_buffer(buffer, 4)]

    it 'gives the templates of the mode of the part inside it', ->
      templates.set_for_path path, 'if\tphp\n@templates_test_sql\nsel\tSELECT $0'
      assert.same {'sel'}, [t.trigger for t in *templates.for_buffer(buffer, 12)]
      assert.same {'sel'}, [t.trigger for t in *templates.for_buffer(buffer, 18)]

    it 'gives none inside a part whose language the frame sent no templates for', ->
      templates.set_for_path path, 'if\tphp'
      assert.same {}, templates.for_buffer(buffer, 14)

    it 'gives nothing for a file that was sent nothing', ->
      assert.is_nil templates.for_buffer(Buffer!, 1)

  describe 'expand', ->
    it 'replaces a variable by its default and puts the cursor at $0', ->
      text, cursor = templates.expand('fn(${args:x}) => $0;')
      assert.equal 'fn(x) => ;', text
      assert.equal 9, cursor

    it 'keeps a variable without a default, and counts the cursor in characters', ->
      text, cursor = templates.expand('é ${name} $0')
      assert.equal 'é ${name} ', text
      assert.equal 10, cursor

    it 'reads $$ as a dollar in front of a variable, and other dollars as text', ->
      text, cursor = templates.expand('$${variable:text} = $5 ${open')
      assert.equal '$text = $5 ${open', text
      assert.equal #text, cursor

    it 'puts the cursor at the end when there is no $0', ->
      text, cursor = templates.expand('a ${x:bc}')
      assert.equal 'a bc', text
      assert.equal 4, cursor

    it 'gives each variable as a place with its offsets in characters', ->
      _, _, fields = templates.expand('fn(${args:x}, ${more:yz}) $0')
      assert.same {
        {name: 'args', start: 3, stop: 4},
        {name: 'more', start: 6, stop: 8},
      }, fields

    it 'gives a variable without a default the place of its own name', ->
      text, _, fields = templates.expand('é ${name} $0')
      assert.same {{name: 'name', start: 2, stop: 9}}, fields
      assert.equal '${name}', text\usub(fields[1].start + 1, fields[1].stop)

    it 'gives every variable of the same name its own place', ->
      _, _, fields = templates.expand('<${tag:div}>$0</${tag:div}>')
      assert.same {
        {name: 'tag', start: 1, stop: 4},
        {name: 'tag', start: 7, stop: 10},
      }, fields

    it 'gives a variable without a default the default of another place of its name', ->
      text, _, fields = templates.expand('<${tag:div}>$0</${tag}>')
      assert.equal '<div></div>', text
      assert.same {
        {name: 'tag', start: 1, stop: 4},
        {name: 'tag', start: 7, stop: 10},
      }, fields

    it 'takes that default also when the place with it comes later', ->
      text = templates.expand('${a} and ${a:one}')
      assert.equal 'one and one', text

    it 'gives a variable with an empty default an empty place', ->
      _, _, fields = templates.expand('f(${args:})')
      assert.same {{name: 'args', start: 2, stop: 2}}, fields

    it 'gives no places to a template without variables', ->
      _, _, fields = templates.expand('plain $0 text')
      assert.same {}, fields

  describe 'trigger_in', ->
    local buffer

    before_each -> buffer = Buffer howl.mode.by_name 'default'

    -- the trigger that ends at a position of a text (the end of it when none is given)
    trigger_at = (text, pos = #text + 1) ->
      buffer.text = text
      templates.trigger_in buffer\context_at pos

    it 'is the letters, digits, - and _ before the position', ->
      assert.equal 'my-tag_2', trigger_at 'x = my-tag_2'

    it 'is nil without such a run', ->
      assert.is_nil trigger_at 'x = '

    it 'is nil when the run goes on after the position', ->
      assert.is_nil trigger_at('ifx', 3)

    it 'is nil when a letter outside ASCII is in front of the run', ->
      assert.is_nil trigger_at 'éif'

  describe 'matching', ->
    list = templates.parse('if\tone\nimport\ttwo\nimplements\tthree\nfor\tfour\nif-else\tfive')

    triggers = (found) -> [t.trigger for t in *found]

    it 'gives the templates whose trigger begins with the prefix, the shorter triggers first', ->
      assert.same {'if', 'import', 'if-else', 'implements'}, triggers(templates.matching(list, 'i'))

    it 'puts the trigger that is the prefix itself on top', ->
      assert.same {'if', 'if-else'}, triggers(templates.matching(list, 'if'))

    it 'gives the templates of a trigger in the order of the list', ->
      same = templates.parse('a\tfirst\na\tsecond')
      assert.same {'first', 'second'}, [t.body for t in *templates.matching(same, 'a')]

    it 'gives none when no trigger begins with the prefix', ->
      assert.same {}, templates.matching(list, 'x')

  describe 'inserting', ->
    local buffer, editor, list

    before_each ->
      buffer = Buffer howl.mode.by_name 'default'
      editor = Editor buffer
      list = templates.parse('if\tif (${cond:true}) {\\n    $0\\n}\nmy-tag\t<${tag:div}>$0</${tag:div}>\nlog\tlog($0)')

    after_each ->
      editor.template_session\finish! if editor.template_session

    describe 'expand_at_cursor', ->
      it 'replaces the trigger before the cursor by its expansion and selects its first place', ->
        buffer.text = 'if'
        editor.cursor.pos = 3
        assert.is_true templates.expand_at_cursor(editor, list)
        assert.equal 'if (true) {\n    \n}', buffer.text
        assert.equal 'true', editor.selection.text
        assert.is_not_nil editor.template_session

      it 'puts the cursor at $0 once the last place is left with Tab', ->
        buffer.text = 'if'
        editor.cursor.pos = 3
        templates.expand_at_cursor(editor, list)
        editor\_on_key_press editor.view, key_name: 'tab'
        assert.is_nil editor.template_session
        assert.equal 17, editor.cursor.pos

      it 'puts the cursor at $0 at once when the template has no places', ->
        buffer.text = 'log'
        editor.cursor.pos = 4
        assert.is_true templates.expand_at_cursor(editor, list)
        assert.equal 'log()', buffer.text
        assert.equal 5, editor.cursor.pos
        assert.is_nil editor.template_session

      it 'selects the places of the same name together', ->
        buffer.text = 'my-tag'
        editor.cursor.pos = 7
        assert.is_true templates.expand_at_cursor(editor, list)
        assert.equal '<div></div>', buffer.text
        assert.same {'div', 'div'}, editor.template_session\texts!
        assert.is_true editor.view\has_extra_carets!

      it 'edits the places of the same name together', ->
        buffer.text = 'my-tag'
        editor.cursor.pos = 7
        templates.expand_at_cursor(editor, list)
        editor\insert 'span'
        assert.equal '<span></span>', buffer.text

      it 'takes the trigger after other text on the line', ->
        buffer.text = 'x = if'
        editor.cursor.pos = 7
        assert.is_true templates.expand_at_cursor(editor, list)
        assert.equal 'x = if (true) {\n    \n}', buffer.text

      it 'does nothing when the word before the cursor has no template', ->
        buffer.text = 'foo'
        editor.cursor.pos = 4
        assert.is_false templates.expand_at_cursor(editor, list)
        assert.equal 'foo', buffer.text

      it 'does nothing inside a word', ->
        buffer.text = 'ifx'
        editor.cursor.pos = 3
        assert.is_false templates.expand_at_cursor(editor, list)
        assert.equal 'ifx', buffer.text

      it 'does nothing when a letter outside ASCII is in front of the trigger', ->
        buffer.text = 'éif'
        editor.cursor.pos = 4
        assert.is_false templates.expand_at_cursor(editor, list)
        assert.equal 'éif', buffer.text

      it 'does nothing while text is selected', ->
        buffer.text = 'if'
        editor.selection\set 1, 3
        assert.is_false templates.expand_at_cursor(editor, list)

      it 'does nothing in a buffer that cannot be changed', ->
        buffer.text = 'if'
        buffer.read_only = true
        editor.cursor.pos = 3
        assert.is_false templates.expand_at_cursor(editor, list)
        buffer.read_only = false

      it 'undoes the expansion in one step', ->
        buffer.text = 'if'
        editor.cursor.pos = 3
        templates.expand_at_cursor(editor, list)
        buffer\undo!
        assert.equal 'if', buffer.text

    describe 'insert', ->
      it 'puts a template in place of the characters from start to stop', ->
        buffer.text = 'a b c'
        templates.insert editor, list[3], 3, 3
        assert.equal 'a log() c', buffer.text
        assert.equal 7, editor.cursor.pos

      it 'puts a template in without taking out any text when the stop is before the start', ->
        buffer.text = 'a  c'
        templates.insert editor, list[3], 3, 2
        assert.equal 'a log() c', buffer.text

      it 'indents the lines after the first one like the line that gets the template', ->
        buffer.text = '    if'
        editor.cursor.pos = 7
        assert.is_true templates.expand_at_cursor(editor, list)
        assert.equal '    if (true) {\n        \n    }', buffer.text

      it 'selects the places and finds $0 where they are after the indentation', ->
        buffer.text = '  \tx'
        templates.insert editor, templates.parse('f\tf(${a:one},\\n${b:two})$0\\nend')[1], 4, 4
        assert.equal '  \tf(one,\n  \ttwo)\n  \tend', buffer.text
        assert.equal 'one', editor.selection.text
        editor.template_session\next!
        assert.equal 'two', editor.selection.text
        editor.template_session\next!
        assert.equal buffer.text\find(')', 1, true) + 1, editor.cursor.pos

      it 'does not indent a template of one line', ->
        buffer.text = '    log'
        editor.cursor.pos = 8
        templates.expand_at_cursor(editor, list)
        assert.equal '    log()', buffer.text

      it 'ends the session of the previous template', ->
        buffer.text = 'if\n\nlog'
        editor.cursor.pos = 3
        templates.expand_at_cursor(editor, list)
        previous = editor.template_session
        assert.is_not_nil previous
        templates.insert editor, list[3], #buffer.text - 2, #buffer.text
        assert.is_false previous.active
        assert.is_nil editor.template_session

  describe 'offer', ->
    -- popups can only be shown for an editor in a window
    local buffer, editor, window, list

    before_each ->
      buffer = Buffer howl.mode.by_name 'default'
      editor = Editor buffer
      window = test_window editor\to_gobject!
      list = templates.parse('if\tif (${cond:true}) {\\n    $0\\n}\tA condition\nimport\timport ${name} from "${path}"$0\nlog\tlog($0)')

    after_each ->
      editor.template_session\finish! if editor.template_session
      editor\remove_popup!
      window\destroy!

    it 'shows the templates that begin with the word before the cursor', ->
      buffer.text = 'i'
      editor.cursor.pos = 2
      assert.is_true templates.offer(editor, list)
      popup = editor.popup
      assert.is_not_nil popup
      assert.same {'if', 'import'}, [item[1] for item in *popup.items]

    it 'shows nothing when no trigger begins with the word', ->
      buffer.text = 'x'
      editor.cursor.pos = 2
      assert.is_false templates.offer(editor, list)
      assert.is_nil editor.popup

    it 'shows nothing when there is no word before the cursor', ->
      buffer.text = 'if '
      editor.cursor.pos = 4
      assert.is_false templates.offer(editor, list)
      assert.is_nil editor.popup

    it 'shows nothing while text is selected', ->
      buffer.text = 'if'
      editor.selection\set 1, 3
      assert.is_false templates.offer(editor, list)
      assert.is_nil editor.popup

    it 'takes the place of the completion that is offered while typing', ->
      buffer.completers = { -> complete: -> { 'if', 'import' } }
      buffer.text = 'i'
      editor.cursor.pos = 2
      editor\complete!
      assert.is_true editor.completion_popup.showing
      assert.is_true templates.offer(editor, list)
      assert.is_false editor.completion_popup.showing
      assert.equal 'TemplatePopup', typeof(editor.popup)

    it 'puts the chosen template in place of the word', ->
      buffer.text = 'x = i'
      editor.cursor.pos = 6
      templates.offer(editor, list)
      editor.popup\choose!
      assert.equal 'x = if (true) {\n    \n}', buffer.text
      assert.equal 'true', editor.selection.text
      assert.is_nil editor.popup

    it 'puts the template that is selected in the list in', ->
      buffer.text = 'i'
      editor.cursor.pos = 2
      templates.offer(editor, list)
      editor.popup\select_next!
      editor.popup\choose!
      assert.equal 'import ${name} from "${path}"', buffer.text
      assert.same {'${name}'}, editor.template_session\texts!

  describe 'for_buffer', ->
    it 'gives a buffer the templates that were sent for its file', ->
      path = '/nonexistent/ogmkdev/templates-spec.php'
      templates.set_for_path(path, 'fn\tfn(${x:a}) => $0;')
      buffer = Buffer!
      buffer.file = File(path)
      assert.same {{trigger: 'fn', body: 'fn(${x:a}) => $0;'}}, templates.for_buffer(buffer)

    it 'has none for a buffer without a file', ->
      assert.is_nil templates.for_buffer(Buffer!)

  describe 'the editor-expand-or-complete command', ->
    local previous, previous_window, window, editor, buffer

    before_each ->
      previous, previous_window = app.editor, app.window
      app.window = Window!
      buffer = Buffer howl.mode.by_name 'default'
      editor = Editor buffer
      window = test_window editor\to_gobject!
      app.editor = editor

    after_each ->
      editor.template_session\finish! if editor.template_session
      editor\remove_popup!
      window\destroy!
      app.window\destroy!
      app.window = previous_window
      app.editor = previous

    with_templates = (path, rows) ->
      templates.set_for_path(path, rows)
      buffer.file = File(path)

    it 'shows the templates that begin with the word before the cursor of the focused editor', ->
      with_templates '/nonexistent/ogmkdev/command-spec.php', 'fn\tfn(${x:a}) => $0;\tAn arrow function'
      buffer.text = 'fn'
      editor.cursor.pos = 3
      command.run 'editor-expand-or-complete'
      assert.is_not_nil editor.popup
      assert.equal 'fn', editor.popup.selected.trigger
      assert.equal 'fn', buffer.text

    it 'puts the chosen template in, with its first place selected', ->
      with_templates '/nonexistent/ogmkdev/command-spec2.php', 'fn\tfn(${x:a}) => $0;'
      buffer.text = 'fn'
      editor.cursor.pos = 3
      command.run 'editor-expand-or-complete'
      editor.popup\choose!
      assert.equal 'fn(a) => ;', buffer.text
      assert.equal 'a', editor.selection.text

    it 'starts completion when no template begins with the word', ->
      with_templates '/nonexistent/ogmkdev/command-spec3.php', 'fn\tfn(${x:a}) => $0;'
      buffer.text = 'zz'
      editor.cursor.pos = 3
      completed = false
      editor.complete = -> completed = true
      command.run 'editor-expand-or-complete'
      assert.is_true completed
      assert.is_nil editor.popup
