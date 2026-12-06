{:Buffer, :completion} = howl
import Editor, CompletionPopup from howl.ui
import File from howl.io
import templates from howl.editing
require 'howl.modes.default_mode'
require 'howl.completion.in_buffer_completer'
require 'howl.completion.template_completer'
require 'howl.variables.core_variables'

describe 'TemplateCompleter', ->
  path = '/nonexistent/ogmkdev/template-completer-spec.php'
  rows = table.concat {
    'fn\tfn(${args:x}) => $0;\tarrow function'
    'for\tfor ($0) {}\tfor loop'
    'if\tif (${cond:true}) {}'
    'if-else\tif ($0) {} else {}\tif with an else'
    'log\tlog($0)'
  }, '\n'
  local buffer

  -- the completions at a position of a text (the end of it when none is given), or nil when there are none
  complete_at = (text, pos = #text + 1) ->
    buffer.text = text
    context = buffer\context_at pos
    completer = completion.templates.factory buffer, context
    completer and completer\complete context

  triggers = (items) -> [item[1] for item in *items]

  before_each ->
    templates.set_for_path path, rows
    buffer = Buffer howl.mode.by_name 'default'
    buffer.file = File path

  it 'is registered as the completion "templates"', ->
    assert.is_not_nil completion.templates
    assert.is_function completion.templates.factory

  describe 'complete()', ->
    it 'offers the templates whose trigger begins with the word before the cursor', ->
      assert.same {'fn', 'for'}, triggers(complete_at 'f')

    it 'puts the template that is the word itself first', ->
      assert.same {'if', 'if-else'}, triggers(complete_at 'if')

    it 'gives each completion as a trigger and a description, the columns of the list', ->
      item = complete_at('fn')[1]
      assert.equal 'fn', item[1]
      assert.equal 'arrow function', item[2]
      assert.equal 'fn', item.completion

    it 'gives an empty description for a template that has none', ->
      assert.equal '', complete_at('if')[1][2]

    it 'gives the template with each completion', ->
      assert.equal 'log($0)', complete_at('log')[1].template.body

    it 'offers the templates after other text on the line', ->
      assert.same {'fn', 'for'}, triggers(complete_at 'x = f')

    it 'offers none when no trigger begins with the word', ->
      assert.is_nil complete_at 'zz'

    it 'offers none inside a word', ->
      assert.is_nil complete_at('fnx', 3)

    it 'offers none for a word that is more than a trigger', ->
      assert.is_nil complete_at 'my-fn'

    context 'after a member access, a $ or a backslash', ->
      for text in *{'$a->f', 'A::f', 'a.f', '$f', 'App\\f'}
        it "offers none for '#{text}'", ->
          assert.is_nil complete_at text

    context 'where the buffer has no templates', ->
      it 'has no completer for a file that was sent none', ->
        buffer.file = File '/nonexistent/ogmkdev/template-completer-other.php'
        buffer.text = 'fn'
        assert.is_nil completion.templates.factory(buffer, buffer\context_at(3))

      it 'has no completer for a buffer without a file', ->
        other = Buffer howl.mode.by_name 'default'
        other.text = 'fn'
        assert.is_nil completion.templates.factory(other, other\context_at(3))

      it 'has no completer for a file that was sent an empty list', ->
        templates.set_for_path path, ''
        buffer.text = 'fn'
        assert.is_nil completion.templates.factory(buffer, buffer\context_at(3))

      it 'has no completer in a buffer that cannot be changed', ->
        buffer.text = 'fn'
        buffer.read_only = true
        assert.is_nil completion.templates.factory(buffer, buffer\context_at(3))
        buffer.read_only = false

  describe 'in the completion of a buffer', ->
    local editor, popup

    before_each ->
      editor = Editor buffer
      popup = CompletionPopup editor

    after_each ->
      editor.template_session\finish! if editor.template_session
      popup\release!

    -- the completions that the popup offers for a text, with the cursor at the end of it
    offered = (text) ->
      buffer.text = text
      editor.cursor.pos = #text + 1
      popup\complete!
      popup.items

    texts = (items) -> [type(item) == 'table' and item[1] or item for item in *items]

    it 'puts the templates ahead of the words of the buffer that the letters are in', ->
      -- "DEFINE" has an f and an n in it: the word of the buffer that the completion of "fn" used to start with
      items = texts offered 'DEFINE\nfn'
      assert.equal 'fn', items[1]
      assert.includes items, 'DEFINE'

    it 'lists a word of the buffer that is a trigger once', ->
      items = offered 'fn\nfn'
      assert.equal 1, #[item for item in *texts(items) when item == 'fn']
      assert.is_not_nil items[1].template

    it 'puts the whole template in place of the word, with its first place selected', ->
      items = offered 'x = fn'
      popup\_on_completed items[1]
      assert.equal 'x = fn(x) => ;', buffer.text
      assert.equal 'x', editor.selection.text
      assert.is_not_nil editor.template_session

    it 'leaves the cursor at $0 for a template without places', ->
      popup\_on_completed offered('log')[1]
      assert.equal 'log()', buffer.text
      assert.equal 5, editor.cursor.pos
      assert.is_nil editor.template_session

    it 'puts in the template that is selected in the list', ->
      items = offered 'f'
      assert.same {'fn', 'for'}, texts([item for item in *items when type(item) == 'table'])
      popup\_on_completed items[2]
      assert.equal 'for () {}', buffer.text

    it 'puts a word of the buffer in as it always did', ->
      items = offered 'DEFINE\nDEF'
      assert.equal 'DEFINE', items[1]
      popup\_on_completed items[1]
      assert.equal 'DEFINE\nDEFINE', buffer.text
